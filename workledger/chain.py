"""Offline model-chain execution with explicit mock transport and host receipts."""
import hashlib
import json
from .adapters import export_handoff, import_handoff
from .portable import canonical, pack, unpack

def receipt(context, output):
    return hashlib.sha256(canonical({"input": context, "output": output})).hexdigest()

def run_mock_chain(task, models, destination):
    if not models or not all(isinstance(model, str) and model for model in models):
        raise ValueError("models required")
    messages = [{"role": "user", "content": task}]
    history = []
    for index, model in enumerate(models):
        target = "anthropic" if model.startswith("anthropic/") else "google" if model.startswith("google/") else "openrouter"
        source = "openrouter"
        handoff = export_handoff(messages, task, source, target)
        request = import_handoff(handoff, target)
        output = {"role": "assistant", "content": f"[MOCK {index + 1}] {model}: checkpoint accepted"}
        history.append({"model": model, "transport": "mock", "request_sha256": hashlib.sha256(canonical(request)).hexdigest(), "receipt": receipt(handoff, output)})
        messages.append(output)
    result = {"schema": "owl-mock-chain-1", "task": task, "models": models, "messages": messages, "history": history, "real_inference": False}
    pack(result, destination)
    return result

def verify_mock_chain(archive):
    result, manifest = unpack(archive)
    if result.get("schema") != "owl-mock-chain-1" or result.get("real_inference") is not False:
        raise ValueError("not a mock chain")
    if len(result["models"]) != len(result["history"]) or len(result["messages"]) != len(result["models"]) + 1:
        raise ValueError("chain length mismatch")
    for index, (model, step) in enumerate(zip(result["models"], result["history"])):
        if step["model"] != model or step["transport"] != "mock":
            raise ValueError("model mismatch")
        target = "anthropic" if model.startswith("anthropic/") else "google" if model.startswith("google/") else "openrouter"
        handoff = export_handoff(result["messages"][:index+1], result["task"], "openrouter", target)
        request = import_handoff(handoff, target)
        if step["request_sha256"] != hashlib.sha256(canonical(request)).hexdigest():
            raise ValueError("request mismatch")
        if step["receipt"] != receipt(handoff, result["messages"][index+1]):
            raise ValueError("receipt mismatch")
    return {"verified": True, "steps": len(result["history"]), "real_inference": False, "archive_sha256": manifest["sha256"]}
