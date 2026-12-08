"""Bounded budget accounting for OpenRouter chain responses."""
from decimal import Decimal, InvalidOperation

MAX_TOTAL_USD = Decimal("0.05")

def cost_usd(usage):
    if not isinstance(usage, dict):
        raise ValueError("usage missing")
    raw = usage.get("cost")
    if raw is None:
        raise ValueError("provider did not return USD cost")
    try:
        value = Decimal(str(raw))
    except (InvalidOperation, ValueError):
        raise ValueError("invalid cost")
    if not value.is_finite() or value < 0:
        raise ValueError("invalid cost")
    return value

def enforce_budget(steps, max_usd=MAX_TOTAL_USD):
    total = Decimal("0")
    for step in steps:
        if step.get("status") == "inferred":
            total += cost_usd(step.get("usage"))
            if total > max_usd:
                raise ValueError("USD budget exceeded")
    return str(total)
