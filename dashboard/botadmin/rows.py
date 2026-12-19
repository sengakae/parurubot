MAX_TASKS = 25
MAX_TASK_TEXT = 200


def tasks_to_rows(tasks):
    return [{"text": t["text"], "done": bool(t.get("done"))} for t in tasks or []]


def rows_to_tasks(rows):
    kept = [r for r in rows if not r.get("DELETE") and (r.get("text") or "").strip()]
    # unordered rows sort last; sorted() is stable
    kept.sort(key=lambda r: float("inf") if r.get("ORDER") is None else r["ORDER"])
    if not kept:
        raise ValueError("A checklist needs at least one item.")
    if len(kept) > MAX_TASKS:
        raise ValueError(f"A checklist can have at most {MAX_TASKS} items.")
    tasks = [{"text": r["text"].strip(), "done": bool(r.get("done"))} for r in kept]
    for t in tasks:
        if len(t["text"]) > MAX_TASK_TEXT:
            raise ValueError(f"Item text must be {MAX_TASK_TEXT} characters or fewer.")
    return tasks


def signups_to_rows(signups):
    return [{"user_id": int(uid), "display_name": v["display_name"], "plus_ones": v.get("plus_ones", 0)}
            for uid, v in (signups or {}).items()]


def rows_to_signups(rows):
    out = {}
    for r in rows:
        if r.get("DELETE"):
            continue
        key = str(r["user_id"])
        if key in out:
            raise ValueError(f"User {key} appears more than once.")
        if r["plus_ones"] < 0:
            raise ValueError("Plus ones cannot be negative.")
        out[key] = {"display_name": r["display_name"], "plus_ones": r["plus_ones"]}
    return out
