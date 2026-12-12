from .common import connect, has_table, iso_ms, loads, record

STORE = "~/.local/share/opencode/opencode.db"


def usage(msg, response):
    token_counts = msg.get("tokens") or {}
    cache = token_counts.get("cache") or {}
    return {"in": token_counts.get("input") or 0, "out": (token_counts.get("output") or 0) + (token_counts.get("reasoning") or 0),
            "cr": cache.get("read") or 0, "cw": cache.get("write") or 0, "cw1h": 0, "response": response}


def sessions(path):
    con = connect(path)
    try:
        found = {}
        for table, layout in (("session", "v1"), ("session_v2", "v2")):
            if not has_table(con, table):
                continue
            for sid, parent, directory, title, created in con.execute(
                    "SELECT id, parent_id, directory, title, time_created FROM %s" % table):
                found[sid] = {"id": sid, "parent": parent, "directory": directory, "title": title,
                              "created": iso_ms(created), "layout": layout, "_ms": created or 0}
        out = sorted(found.values(), key=lambda entry: (entry["_ms"], entry["id"]))
        for entry in out:
            del entry["_ms"]
        return out
    finally:
        con.close()


def records(path, session=None):
    con = connect(path)
    try:
        for session_info in sessions(path):
            if session is None or session_info["id"] == session:
                read = v2_records if session_info["layout"] == "v2" else v1_records
                yield from read(con, session_info["id"], session_info["parent"] is not None)
    finally:
        con.close()


def v1_records(con, sid, sidechain):
    messages = con.execute("SELECT id, time_created, data FROM message WHERE session_id=? ORDER BY time_created, id",
                           (sid,)).fetchall()
    for message_row, created, data in messages:
        msg = loads(data)
        role = msg.get("role")
        if role not in ("user", "assistant"):
            continue
        model = msg.get("modelID") if role == "assistant" else None
        token_usage = usage(msg, message_row) if role == "assistant" else None
        produced = False
        for part_created, part_data in con.execute("SELECT time_created, data FROM part WHERE message_id=? ORDER BY id", (message_row,)):
            part = loads(part_data)
            kind = part.get("type")
            if kind == "text" and part.get("text", "").strip() and not part.get("ignored"):
                timestamp = iso_ms((part.get("time") or {}).get("start")) or iso_ms(part_created) or iso_ms(created)
                yield record(role, "text", sid, timestamp, text=part["text"], model=model,
                             meta=bool(part.get("synthetic")), sidechain=sidechain, usage=token_usage)
                produced = True
            elif kind == "tool":
                state = part.get("state") or {}
                times = state.get("time") or {}
                yield record("assistant", "tool_use", sid, iso_ms(times.get("start")) or iso_ms(created),
                             name=part.get("tool"), input=state.get("input"), call_id=part.get("callID"),
                             model=model, sidechain=sidechain, usage=token_usage)
                produced = True
                if state.get("status") in ("completed", "error"):
                    text = state.get("output") if state.get("status") == "completed" else state.get("error")
                    yield record("user", "tool_result", sid, iso_ms(times.get("end")) or iso_ms(created),
                                 text=text if isinstance(text, str) else "", call_id=part.get("callID"),
                                 sidechain=sidechain)
        if role == "assistant" and not produced:
            yield record(role, "usage", sid, iso_ms(created), model=model, sidechain=sidechain, usage=token_usage)


def v2_records(con, sid, sidechain):
    for kind, seq, created, data in con.execute(
            "SELECT type, seq, time_created, data FROM session_message WHERE session_id=? ORDER BY seq", (sid,)):
        msg = loads(data)
        if kind in ("user", "synthetic"):
            if (msg.get("text") or "").strip():
                yield record("user", "text", sid, iso_ms(created), text=msg["text"], meta=kind == "synthetic",
                             sidechain=sidechain)
            continue
        if kind != "assistant":
            continue
        model = (msg.get("model") or {}).get("id")
        token_usage = usage(msg, "%s#%s" % (sid, seq))
        produced = False
        for block in msg.get("content") or []:
            times = block.get("time") or {}
            if block.get("type") == "text" and (block.get("text") or "").strip():
                yield record("assistant", "text", sid, iso_ms(times.get("created")) or iso_ms(created),
                             text=block["text"], model=model, sidechain=sidechain, usage=token_usage)
                produced = True
            elif block.get("type") == "tool":
                state = block.get("state") or {}
                yield record("assistant", "tool_use", sid, iso_ms(times.get("created")) or iso_ms(created),
                             name=block.get("name"), input=state.get("input"), call_id=block.get("id"), model=model,
                             sidechain=sidechain, usage=token_usage)
                produced = True
                if state.get("status") in ("completed", "error"):
                    if state.get("status") == "error":
                        text = (state.get("error") or {}).get("message") or ""
                    else:
                        text = " ".join(item.get("text", "") for item in state.get("content") or [] if isinstance(item, dict))
                    yield record("user", "tool_result", sid, iso_ms(times.get("completed")) or iso_ms(created),
                                 text=text, call_id=block.get("id"), sidechain=sidechain)
        if not produced:
            yield record("assistant", "usage", sid, iso_ms((msg.get("time") or {}).get("created")) or iso_ms(created),
                         model=model, sidechain=sidechain, usage=token_usage)
