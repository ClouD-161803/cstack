import json


def flatten(content):
    if isinstance(content, str):
        return content
    return " ".join(block.get("text", "") for block in content or [] if isinstance(block, dict))


def usage(rec):
    body = rec.get("message") or {}
    raw_usage = body.get("usage")
    if not raw_usage or rec.get("isApiErrorMessage"):
        return None
    return {"in": raw_usage.get("input_tokens") or 0, "out": raw_usage.get("output_tokens") or 0,
            "cr": raw_usage.get("cache_read_input_tokens") or 0, "cw": raw_usage.get("cache_creation_input_tokens") or 0,
            "cw1h": (raw_usage.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0,
            "response": body.get("id") or rec.get("uuid")}


def record(role, kind, rec, **fields):
    out = {"role": role, "kind": kind, "text": "", "name": None, "input": None, "call_id": None,
           "timestamp": rec.get("timestamp"), "session": rec.get("sessionId"),
           "model": (rec.get("message") or {}).get("model") if role == "assistant" else None,
           "meta": bool(rec.get("isMeta")), "sidechain": bool(rec.get("isSidechain")),
           "usage": usage(rec) if role == "assistant" else None}
    out.update(fields)
    return out


def records(path):
    pending = None
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            role = rec.get("type") if isinstance(rec, dict) else None
            if role not in ("user", "assistant"):
                continue
            if pending is not None:
                token_usage = usage(rec) if role == "assistant" else None
                if not (token_usage and token_usage["response"] == pending["usage"]["response"]):
                    yield pending
                pending = None
            content = (rec.get("message") or {}).get("content")
            if isinstance(content, str):
                yield record(role, "text", rec, text=content)
                continue
            produced = False
            for block in content or []:
                kind = block.get("type") if isinstance(block, dict) else None
                if kind == "text" and block.get("text", "").strip():
                    yield record(role, "text", rec, text=block["text"])
                elif kind == "tool_use":
                    yield record(role, "tool_use", rec, name=block.get("name"), input=block.get("input"), call_id=block.get("id"))
                elif kind == "tool_result":
                    yield record(role, "tool_result", rec, text=flatten(block.get("content")), call_id=block.get("tool_use_id"))
                else:
                    continue
                produced = True
            if role == "assistant" and not produced and usage(rec):
                pending = record(role, "usage", rec)
    if pending is not None:
        yield pending
