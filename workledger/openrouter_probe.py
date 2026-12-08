"""One paid OpenRouter synthetic request, with a provider-enforced key cap.

This is *not* a general provider transport. It has a fixed synthetic prompt,
one bounded non-streaming POST, no retry, no tool permissions, no BYOK bypass,
and a preflight verification of OpenRouter's lifetime per-key credit limit.
The caller must explicitly opt in and provide an isolated key via environment.

The HTTPS provider returns usage/cost; those fields are provider-reported, not
an independent bank/payment audit. Any uncertain POST outcome remains marked
and must be reconciled manually instead of retried.
"""
import json
import math
import os
import ssl
import urllib.error
import urllib.request
from pathlib import Path

from .assets import pack_bundle
from .portable import _decode, canonical, digest
from .provider_shape import describe_provider_response
from .vendor_requests import append_supplied_response, build_request

HOST = "https://openrouter.ai"
KEY_ENDPOINT = HOST + "/api/v1/key"
INFERENCE_ENDPOINT = HOST + "/api/v1/chat/completions"
HARD_LIFETIME_USD = 0.25
MAX_TOKENS = 48
MAX_RESPONSE_BYTES = 65536
ALLOWED_MODEL = "google/gemini-3.1-flash-lite"
SYNTHETIC_ENVELOPE = {
    "schema": "owl-context-envelope-1",
    "goal": "Reply with exactly OWL_REAL_PROVIDER_HANDOFF_OK",
    "source": "synthetic-openrouter-single-probe",
    "messages": [
        {"role": "system", "content": "This is a synthetic interoperability test. Use plain text only."},
        {"role": "user", "content": "Complete this harmless OWL test."},
    ],
    "tool_events": [],
    "attachments": [],
}


def _number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def validate_provider_cap(key_response, *, before_paid_call=True):
    """Fail closed: prove an explicit, non-resetting <=$0.25 key cap exists."""
    if not isinstance(key_response, dict) or not isinstance(key_response.get("data"), dict):
        raise ValueError("OpenRouter key verification response missing data")
    data = key_response["data"]
    limit, remaining = data.get("limit"), data.get("limit_remaining")
    if (not _number(limit) or not 0 < limit <= HARD_LIFETIME_USD or
            not _number(remaining) or not (0.01 if before_paid_call else 0) <= remaining <= limit or
            data.get("limit_reset", "missing") is not None or
            data.get("is_management_key") is not False or
            data.get("is_provisioning_key") is not False or
            data.get("include_byok_in_limit") is not True):
        raise ValueError(
            "refusing paid call: dedicated non-management lifetime capped key "
            "(limit <= $0.25, >= $0.01 remaining, BYOK included) is required"
        )
    return {"cap_usd": limit, "remaining_usd_before": remaining}


class _BlockRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        raise ValueError("redirects forbidden for provider key security")


def https_json(method, url, key, payload=None):
    """Fixed allowlist, TLS verification, no redirects/proxies, bounded response."""
    if method not in ("GET", "POST") or url not in (KEY_ENDPOINT, INFERENCE_ENDPOINT):
        raise ValueError("unapproved provider URL or method")
    if (method == "GET") != (url == KEY_ENDPOINT):
        raise ValueError("endpoint/method mismatch")
    headers = {"Authorization": "Bearer " + key, "Accept": "application/json"}
    data = None
    if payload is not None:
        if method != "POST":
            raise ValueError("unexpected GET body")
        data = canonical(payload)
        if len(data) > 16 * 1024:
            raise ValueError("request body too large")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        urllib.request.HTTPSHandler(context=ssl.create_default_context()),
        _BlockRedirect(),
    )
    try:
        with opener.open(req, timeout=20 if method == "POST" else 10) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise ValueError("provider JSON exceeded size bound")
            if response.status != 200:
                raise ValueError("provider rejected request (HTTP non-200)")
    except urllib.error.HTTPError as exc:
        raise RuntimeError("provider HTTP status " + str(exc.code)) from None
    except urllib.error.URLError:
        raise RuntimeError("provider transport failure; request outcome may be unknown") from None
    value = _decode(raw)
    if not isinstance(value, dict):
        raise ValueError("provider response must be JSON object")
    return value


def _write_new(path, payload):
    data = canonical(payload)
    if len(data) > 64 * 1024:
        raise ValueError("receipt too large")
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def _paid_body(model):
    """The only reviewed paid request, shared by preflight hash and POST."""
    if model != ALLOWED_MODEL:
        raise ValueError("only one reviewed low-cost synthetic model is allowed")
    request = build_request(SYNTHETIC_ENVELOPE, "openrouter", model,
                            max_output_tokens=MAX_TOKENS)
    if request["endpoint"] != "/api/v1/chat/completions":
        raise ValueError("unexpected API path")
    body = dict(
        request["body"], stream=False,
        reasoning={"enabled": False}, usage={"include": True},
    )
    if body["model"] != ALLOWED_MODEL or body["max_tokens"] != MAX_TOKENS:
        raise ValueError("paid request exceeds reviewed model or output limit")
    return body


def dry_run(model=ALLOWED_MODEL):
    body = _paid_body(model)
    return {
        "state": "DRY_RUN_NO_NETWORK",
        "model": model,
        "max_output_tokens": MAX_TOKENS,
        "request_sha256": digest(canonical(body)),
        "usage_accounting_requested": True,
        "synthetic_only": True,
        "hard_provider_key_cap_usd": HARD_LIFETIME_USD,
        "external_calls": 0,
    }




def check_live_key_only(*, key, transport=https_json):
    """Read-only HTTPS key-cap preflight. Never calls a completion endpoint."""
    if not isinstance(key, str) or not key.startswith("sk-or-") or len(key) < 20:
        raise ValueError("isolated OpenRouter API key required")
    result = validate_provider_cap(transport("GET", KEY_ENDPOINT, key))
    return {
        "state": "LIFETIME_KEY_CAP_VERIFIED_NO_PAID_CALL",
        "cap_usd": result["cap_usd"],
        "remaining_usd": result["remaining_usd_before"],
        "paid_requests": 0,
        "ready_for_explicit_one_shot": True,
    }


def run_one_paid_probe(*, key, output_dir, transport=https_json, model=ALLOWED_MODEL):
    """Exactly one non-streaming POST, only after lifetime cap verification.

    The output directory must not exist. An attempt marker is fsynced *before*
    the POST. Re-running with the same dir always fails, including on timeout.
    """
    if not isinstance(key, str) or not key.startswith("sk-or-") or len(key) < 20:
        raise ValueError("isolated OpenRouter API key required, never paste keys in logs")
    review = dry_run(model)
    before = validate_provider_cap(transport("GET", KEY_ENDPOINT, key))
    destination = Path(output_dir)
    if not destination.is_absolute() or not destination.parent.is_dir():
        raise ValueError("output must be absolute path under existing directory")
    destination.mkdir(mode=0o700, exist_ok=False)
    attempt = {
        "state": "POST_OUTCOME_UNKNOWN_UNTIL_RECEIPT",
        "model": model,
        "attempts_allowed": 1,
        "request_sha256": review["request_sha256"],
        "preflight": before,
        "no_retry": True,
    }
    _write_new(destination / "attempt.json", attempt)

    body = _paid_body(model)
    if digest(canonical(body)) != review["request_sha256"]:
        raise RuntimeError("paid body diverged from durable preflight request digest")

    # This is the only paid POST in the entire routine. NEVER retry.
    response = transport("POST", INFERENCE_ENDPOINT, key, body)
    # Persist nonsecret response structure before strict validation can fail.
    _write_new(destination / "provider-shape.json", describe_provider_response(response))
    if not isinstance(response, dict) or response.get("model") != ALLOWED_MODEL:
        raise ValueError("unexpected provider model identity; fallback not accepted")
    usage = response.get("usage")
    if not isinstance(usage, dict) or not _number(usage.get("cost")) or (
        usage["cost"] > HARD_LIFETIME_USD
    ):
        raise ValueError("provider did not report bounded cost")
    if not all(type(usage.get(field)) is int and usage[field] >= 0
               for field in ("prompt_tokens", "completion_tokens")):
        raise ValueError("provider usage token counts missing")
    appended = append_supplied_response(SYNTHETIC_ENVELOPE, "openrouter", response)
    if appended["envelope"]["messages"][-1]["content"].strip() != "OWL_REAL_PROVIDER_HANDOFF_OK":
        raise ValueError("unexpected model response; do not mark semantic E2E as passed")

    # Postflight is useful for reconciliation, but can lag settlement. No
    # assertion of exact subtraction: parallel credit usage can also occur.
    after = validate_provider_cap(transport("GET", KEY_ENDPOINT, key), before_paid_call=False)
    receipt = {
        "state": "PROVIDER_REPLY_AND_KEY_CAP_VERIFIED",
        "source": "openrouter-https-api-reported",
        "model_requested": model,
        "model_reported": response["model"],
        "request_sha256": review["request_sha256"],
        "response_sha256": digest(canonical(response)),
        "text_sha256": digest(appended["receipt"]["text"].encode("utf-8")),
        "reported_usage_cost_credits": usage["cost"],
        "reported_prompt_tokens": usage["prompt_tokens"],
        "reported_completion_tokens": usage["completion_tokens"],
        "key_cap_usd": before["cap_usd"],
        "key_remaining_before": before["remaining_usd_before"],
        "key_remaining_after": after["remaining_usd_before"],
        "no_retry": True,
        "provider_calls_attempted": 1,
        "proof_scope": "one real provider HTTPS reply; no Hermes/Asya live runtime",
    }
    # Return a self-contained v2 archive; do not write secrets or raw HTTP logs.
    pack_bundle(appended["envelope"], {}, destination / "returned.owlpack")
    _write_new(destination / "receipt.json", receipt)
    return {
        "status": receipt["state"],
        "archive_sha256": digest((destination / "returned.owlpack").read_bytes()),
        "model": model, "cost_credits": usage["cost"],
        "receipt_sha256": digest(canonical(receipt)), "external_provider_calls": 1,
    }
