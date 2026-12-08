"""Read-only Task OS / Asya row mapping; no DB, API or service access."""
from .recovery import checkpoint

ACTIVE = {"running", "active", "in_progress", "working"}
BLOCKED = {"error", "blocked", "attention", "needs_input"}

def taskos_to_steps(rows):
    if not isinstance(rows, list) or len(rows) > 1000:
        raise ValueError("Task OS rows must be a bounded list")
    steps = []
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("invalid Task OS row")
        rid = row.get("id")
        title = row.get("title")
        if type(rid) is not int or rid < 0 or not isinstance(title, str) or not title.strip() or len(title) > 1000:
            raise ValueError("invalid Task OS id/title")
        ref = "task-os:" + str(rid)
        if ref in seen:
            raise ValueError("duplicate Task OS task id")
        seen.add(ref)
        asya = row.get("asya") or {}
        if not isinstance(asya, dict):
            raise ValueError("invalid Asya status")
        ui = asya.get("ui_state", "off")
        if not isinstance(ui, str):
            raise ValueError("invalid Asya ui_state")
        if row.get("done") in (1, True):
            status = "done"
        elif ui in BLOCKED:
            status = "blocked"
        elif ui in ACTIVE:
            status = "in_progress"
        else:
            status = "pending"
        steps.append({"id": ref, "title": title, "status": status})
    return steps

def export_taskos_snapshot(rows, destination, *, goal="Review synthetic Task OS tasks"):
    return checkpoint(goal, taskos_to_steps(rows), destination)
