"""Vendor-neutral OWL handoff adapters, offline only."""
from copy import deepcopy

SUPPORTED = ("openai", "anthropic", "google", "openrouter", "qwen", "deepseek", "hermes", "opencode")

def normalize(messages):
    if not isinstance(messages, list):
        raise ValueError("messages must be a list")
    result = []
    for item in messages:
        if not isinstance(item, dict) or set(item) != {"role", "content"} or item.get("role") not in ("system", "developer", "user", "assistant", "tool"):
            raise ValueError("invalid role")
        if not isinstance(item.get("content"), str):
            raise ValueError("text content required")
        result.append({"role": item["role"], "content": item["content"]})
    return result

def export_handoff(messages, task, source, target):
    if source not in SUPPORTED or target not in SUPPORTED:
        raise ValueError("unsupported adapter")
    if not isinstance(task, str) or not task.strip():
        raise ValueError("task required")
    return {"schema": "owl-handoff-1", "source": source, "target": target, "task": task, "messages": normalize(messages)}

def import_handoff(context, target):
    if context.get("schema") != "owl-handoff-1" or context.get("target") != target or target not in SUPPORTED:
        raise ValueError("handoff mismatch")
    messages = normalize(context.get("messages"))
    if target in ("anthropic", "google") and any(message["role"] in ("tool", "developer") for message in messages):
        raise ValueError("tool messages require an explicit vendor adapter; refusing lossy conversion")
    if target == "anthropic":
        systems = [m["content"] for m in messages if m["role"] == "system"]
        if len(systems) > 1:
            raise ValueError("multiple system messages need explicit policy")
        system = systems[0] if systems else ""
        turns = [m for m in messages if m["role"] in ("user", "assistant")]
        return {"system": system, "messages": turns}
    if target == "google":
        if sum(m["role"] == "system" for m in messages) > 1:
            raise ValueError("multiple system messages need explicit policy")
        turns = [m for m in messages if m["role"] in ("user", "assistant")]
        if any(turns[i]["role"] == turns[i - 1]["role"] for i in range(1, len(turns))):
            raise ValueError("consecutive same-role turns need explicit grouping")
        return {"contents": [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]} for m in messages if m["role"] in ("user", "assistant")], "system_instruction": "\n".join(m["content"] for m in messages if m["role"] in ("system", "developer"))}
    return {"messages": deepcopy(messages)}
