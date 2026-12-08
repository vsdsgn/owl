"""Read-only public model pricing preflight. Estimates, not guaranteed charges."""
import json
import urllib.request
from decimal import Decimal, InvalidOperation
from .budget import MAX_TOTAL_USD, enforce_budget
from .openrouter import ALLOWED_MODELS
from .portable import canonical

CATALOG_URL = "https://openrouter.ai/api/v1/models"
MAX_RESPONSE_BYTES = 5 * 1024 * 1024
MAX_RESPONSE_TOKENS = 96
BUFFER_TOKENS = 512

def fetch_catalogue():
    request = urllib.request.Request(CATALOG_URL, headers={"User-Agent": "OWL-vps-bootstrap/0.1"})
    with urllib.request.urlopen(request, timeout=15) as response:
        raw = response.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ValueError("model catalogue too large")
    payload = json.loads(raw)
    rows = payload.get("data")
    if not isinstance(rows, list):
        raise ValueError("invalid model catalogue")
    return {entry["id"]: entry for entry in rows if isinstance(entry, dict) and isinstance(entry.get("id"), str)}

def _rate(raw):
    try:
        rate = Decimal(str(raw))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError("missing model pricing")
    if not rate.is_finite() or rate < 0:
        raise ValueError("invalid model pricing")
    return rate

def estimate_upper(model, messages, catalogue):
    if model not in ALLOWED_MODELS or model not in catalogue:
        raise ValueError("model unavailable")
    entry = catalogue[model]
    pricing = entry.get("pricing")
    if not isinstance(pricing, dict):
        raise ValueError("pricing unavailable")
    # Deliberately pessimistic: a full byte is treated as at least one token
    # with additional overhead. Not a formal provider cost guarantee.
    prompt_bound = len(canonical(messages)) + BUFFER_TOKENS
    if prompt_bound > 20000:
        raise ValueError("prompt too large for safety budget")
    prompt_rate = _rate(pricing.get("prompt"))
    completion_rate = _rate(pricing.get("completion"))
    estimate = prompt_rate * prompt_bound + completion_rate * MAX_RESPONSE_TOKENS
    return estimate * Decimal("2")

def check_pre_request(model, messages, completed_steps, *, catalogue=None):
    catalogue = fetch_catalogue() if catalogue is None else catalogue
    completed = Decimal(enforce_budget(completed_steps))
    estimate = estimate_upper(model, messages, catalogue)
    if completed + estimate > MAX_TOTAL_USD:
        raise ValueError("estimated chain spending exceeds allowance")
    return {"model": model, "estimated_upper_usd": str(estimate), "already_spent_usd": str(completed), "budget_usd": str(MAX_TOTAL_USD)}
