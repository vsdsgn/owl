"""OpenRouter transport with explicit consent and synthetic-data guardrails."""
import json
import os
import urllib.request
from .portable import canonical

URL = "https://openrouter.ai/api/v1/chat/completions"
ALLOWED_MODELS = ("qwen/qwen3.5-9b", "deepseek/deepseek-v3.2", "anthropic/claude-haiku-5.5")
SYNTHETIC_TASK = "synthetic handoff"

def build_request(model, messages):
    if model not in ALLOWED_MODELS:
        raise ValueError("model not allowlisted")
    if not isinstance(messages, list) or not messages:
        raise ValueError("messages required")
    for item in messages:
        if item.get("role") not in ("user", "assistant") or not isinstance(item.get("content"), str):
            raise ValueError("unsupported message")
        if len(item["content"]) > 2000:
            raise ValueError("message too long")
    return {"model": model, "messages": messages, "max_tokens": 96, "temperature": 0}

def infer(model, messages, *, execute=False, transport=None):
    body = build_request(model, messages)
    if not execute:
        return {"executed": False, "request": body}
    if messages[0] != {"role": "user", "content": SYNTHETIC_TASK}:
        raise ValueError("only synthetic fixture allowed")
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise RuntimeError("OPENROUTER_API_KEY must be supplied in process environment")
    if transport is None:
        def transport(body, key):
            request = urllib.request.Request(URL, data=canonical(body), headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(request, timeout=25) as response:
                return json.load(response)
    response = transport(body, key)
    if not isinstance(response, dict) or not response.get("choices"):
        raise ValueError("malformed response")
    content = response["choices"][0]["message"].get("content")
    if not isinstance(content, str):
        raise ValueError("missing text")
    return {"executed": True, "model": response.get("model", model), "content": content, "usage": response.get("usage", {})}
