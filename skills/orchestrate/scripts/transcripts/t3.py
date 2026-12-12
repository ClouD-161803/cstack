from .common import connect, iso, loads, record

STORE = "~/.t3/userdata/statev2.sqlite"
TOOLS = {"command_execution": ("input", "output"), "dynamic_tool": ("input", "output"),
         "file_search": ("pattern", "results"), "web_search": ("patterns", "results"),
         "file_change": ("fileName", "diffStr"), "subagent": ("prompt", "result")}


def flatten(value):
    if isinstance(value, list):
        return "\n".join(flatten(element) for element in value)
    if isinstance(value, dict):
        return "\n".join(str(value[key]) for key in ("fileName", "url", "preview", "snippet") if value.get(key))
    return value if isinstance(value, str) else ""


def sessions(path, provider="antigravity"):
    con = connect(path)
    try:
        out = []
        for thread, created, payload in con.execute(
                "SELECT thread_id, created_at, payload_json FROM orchestration_v2_projection_threads "
                "WHERE default_provider=? AND deleted_at IS NULL ORDER BY created_at, thread_id", (provider,)):
            details = loads(payload)
            out.append({"id": thread, "created": iso(created), "model": (details.get("modelSelection") or {}).get("model"),
                        "parent": (details.get("lineage") or {}).get("parentThreadId")})
        return out
    finally:
        con.close()


def records(path, provider="antigravity"):
    con = connect(path)
    try:
        for session in sessions(path, provider):
            yield from thread_records(con, session)
    finally:
        con.close()


def thread_records(con, session):
    sid, model, sidechain = session["id"], session["model"], session["parent"] is not None
    for item_id, kind, payload in con.execute(
            "SELECT turn_item_id, type, payload_json FROM orchestration_v2_projection_turn_items "
            "WHERE thread_id=? ORDER BY ordinal", (sid,)):
        details = loads(payload)
        start, end = iso(details.get("startedAt")), iso(details.get("completedAt"))
        if kind in ("user_message", "assistant_message") and (details.get("text") or "").strip():
            role = kind.split("_")[0]
            yield record(role, "text", sid, start, text=details["text"], model=model if role == "assistant" else None,
                         sidechain=sidechain)
        elif kind in TOOLS:
            input_key, out = TOOLS[kind]
            yield record("assistant", "tool_use", sid, start, name=details.get("toolName") or kind, input=details.get(input_key),
                         call_id=item_id, model=model, sidechain=sidechain)
            if details.get(out) is not None:
                yield record("user", "tool_result", sid, end or start, text=flatten(details[out]), call_id=item_id,
                             sidechain=sidechain)
