"""Mockable live chain: bounded fixture, receipts, and archive."""
import hashlib
from .openrouter import ALLOWED_MODELS, SYNTHETIC_TASK, infer
from .portable import canonical, pack, unpack
from .preflight import preflight
from .budget import enforce_budget

def run_chain(destination, *, execute=False, transport=None, models=ALLOWED_MODELS):
    if not models or any(model not in ALLOWED_MODELS for model in models):
        raise ValueError("unsupported model chain")
    if execute and transport is None:
        raise RuntimeError("use journal_cli real-step: a durable checkpoint is required")
    readiness = preflight(models, execute=execute)
    if execute and not readiness["ready"]:
        raise RuntimeError("live chain blocked: " + readiness["reason"])
    messages = [{"role": "user", "content": SYNTHETIC_TASK}]
    steps = []
    for model in models:
        request = list(messages)
        result = infer(model, request, execute=execute, transport=transport)
        if not result["executed"]:
            steps.append({"model": model, "status": "dry_run", "request_sha256": hashlib.sha256(canonical(result["request"])).hexdigest()})
            continue
        response = {"role": "assistant", "content": result["content"]}
        steps.append({"model": model, "status": "inferred", "request_sha256": hashlib.sha256(canonical(request)).hexdigest(), "response_sha256": hashlib.sha256(canonical(response)).hexdigest(), "usage": result["usage"]})
        messages.append(response)
        enforce_budget(steps)
    record = {"schema": "owl-openrouter-chain-1", "fixture": SYNTHETIC_TASK, "executed": execute, "steps": steps, "messages": messages}
    pack(record, destination)
    return record

def verify_chain(path):
    record, manifest = unpack(path)
    if record.get("schema") != "owl-openrouter-chain-1" or record.get("fixture") != SYNTHETIC_TASK:
        raise ValueError("unknown chain")
    messages = [{"role": "user", "content": SYNTHETIC_TASK}]
    if not record.get("steps"):
        raise ValueError("empty chain")
    for step in record["steps"]:
        if step["model"] not in ALLOWED_MODELS:
            raise ValueError("unknown model")
        if step["status"] == "dry_run" and record["executed"] is False:
            expected = hashlib.sha256(canonical(infer(step["model"], messages)["request"])).hexdigest()
        elif step["status"] == "inferred" and record["executed"] is True:
            expected = hashlib.sha256(canonical(messages)).hexdigest()
            index = len(messages)
            if index >= len(record["messages"]):
                raise ValueError("missing response")
            response = record["messages"][index]
            if step["response_sha256"] != hashlib.sha256(canonical(response)).hexdigest():
                raise ValueError("response mismatch")
            messages.append(response)
        else:
            raise ValueError("inconsistent execution status")
        if step["request_sha256"] != expected:
            raise ValueError("request mismatch")
    if record["executed"]:
        enforce_budget(record["steps"])
    if messages != record["messages"]:
        raise ValueError("transcript mismatch")
    return {"verified": True, "executed": record["executed"], "steps": len(record["steps"]), "archive_sha256": manifest["sha256"]}
