"""Portable recoverable work state: explicit schema, deterministic continuation."""
import hashlib
from .portable import canonical, pack, unpack

FORMAT = "owl-work-state-1"
STATUSES = {"pending", "in_progress", "blocked", "done"}

def checkpoint(task, steps, destination):
    if not isinstance(task, str) or not task.strip() or len(task) > 10000:
        raise ValueError("invalid task")
    if not isinstance(steps, list) or len(steps) > 1000:
        raise ValueError("invalid steps")
    clean = []
    seen = set()
    for step in steps:
        if not isinstance(step, dict):
            raise ValueError("invalid step")
        sid, title, status = step.get("id"), step.get("title"), step.get("status")
        if not isinstance(sid, str) or not sid or len(sid) > 128 or sid in seen:
            raise ValueError("invalid step id")
        if not isinstance(title, str) or not title or len(title) > 1000 or status not in STATUSES:
            raise ValueError("invalid step fields")
        seen.add(sid)
        clean.append({"id": sid, "title": title, "status": status})
    record = {"schema": FORMAT, "task": task, "steps": clean}
    pack(record, destination)
    return record

def recover(source):
    record, manifest = unpack(source)
    if record.get("schema") != FORMAT:
        raise ValueError("wrong work state schema")
    task, steps = record.get("task"), record.get("steps")
    if not isinstance(task, str) or not task.strip() or not isinstance(steps, list):
        raise ValueError("corrupt work state")
    ids = set()
    for step in steps:
        if not isinstance(step, dict) or set(step) != {"id", "title", "status"} or not isinstance(step["id"], str) or not step["id"] or step["id"] in ids or not isinstance(step["title"], str) or not step["title"] or step["status"] not in STATUSES:
            raise ValueError("invalid recovered step")
        ids.add(step["id"])
    remaining = [step for step in steps if step["status"] != "done"]
    return {"task": task, "remaining": remaining, "completed": len(steps) - len(remaining), "sha256": manifest["sha256"]}
