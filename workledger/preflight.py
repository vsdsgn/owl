"""Preflight checks for a bounded, explicitly opted-in live chain."""
import os
from .openrouter import ALLOWED_MODELS

MAX_STEPS = 3
MAX_TOKENS_PER_STEP = 96

def preflight(models=ALLOWED_MODELS, *, execute=False):
    if not models or len(models) > MAX_STEPS or any(model not in ALLOWED_MODELS for model in models):
        raise ValueError("chain exceeds allowlist or step cap")
    if not execute:
        return {"ready": False, "reason": "dry_run_only", "steps": len(models)}
    if os.environ.get("OWL_ALLOW_LIVE_SYNTHETIC") != "YES":
        return {"ready": False, "reason": "live_opt_in_missing", "steps": len(models)}
    if not os.environ.get("OPENROUTER_API_KEY"):
        return {"ready": False, "reason": "key_not_in_environment", "steps": len(models)}
    return {"ready": True, "reason": "synthetic_only", "steps": len(models), "max_output_tokens": len(models) * MAX_TOKENS_PER_STEP}
