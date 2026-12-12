import json

RECORD_TYPES = {"session_meta", "turn_context", "response_item", "event_msg", "token_usage_record", "world_state",
                "compacted"}
INJECTED = ("# AGENTS.md instructions", "<environment_context>", "<user_instructions>", "<recommended_plugins>",
            "<skills_instructions>", "<skill>")
TOOL_CALLS = {"function_call": "arguments", "custom_tool_call": "input", "local_shell_call": "action"}
TOOL_OUTPUTS = ("function_call_output", "custom_tool_call_output", "local_shell_call_output")


def flatten(output):
    if isinstance(output, list):
        return " ".join(block.get("text", "") for block in output if isinstance(block, dict))
    return output if isinstance(output, str) else json.dumps(output)


def parsed(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def usage(payload):
    raw_usage = payload.get("usage") or {}
    cached = raw_usage.get("cached_input_tokens") or 0
    return {"in": (raw_usage.get("input_tokens") or 0) - cached, "out": raw_usage.get("output_tokens") or 0, "cr": cached,
            "cw": raw_usage.get("cache_write_input_tokens") or 0, "cw1h": 0, "response": payload.get("response_id")}


def records(path):
    session, model, sidechain = None, None, False
    held = []
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if not isinstance(rec, dict):
                continue
            kind, body, event_time = rec.get("type"), rec.get("payload") or {}, rec.get("timestamp")
            if kind == "session_meta":
                session = session or body.get("id")
                source = body.get("source")
                sidechain = sidechain or (isinstance(source, dict) and "subagent" in source)
                continue
            if kind == "turn_context":
                model = body.get("model") or model
                continue

            def record(role, what, **fields):
                out = {"role": role, "kind": what, "text": "", "name": None, "input": None, "call_id": None,
                       "timestamp": event_time, "session": session, "model": model if role == "assistant" else None,
                       "meta": False, "sidechain": sidechain, "usage": None}
                out.update(fields)
                return out

            if kind == "token_usage_record":
                token_usage = usage(body)
                for entry in held or [record("assistant", "usage")]:
                    entry["usage"] = token_usage
                    yield entry
                held = []
                continue
            if kind != "response_item":
                continue
            item = body.get("type")
            if item == "message" and body.get("role") in ("user", "assistant"):
                for block in body.get("content") or []:
                    text = block.get("text", "") if isinstance(block, dict) and block.get("type") in ("input_text", "output_text") else ""
                    if text.strip():
                        entry = record(body["role"], "text", text=text,
                                   meta=body["role"] == "user" and text.lstrip().startswith(INJECTED))
                        if body["role"] == "assistant":
                            held.append(entry)
                        else:
                            yield from held
                            held = []
                            yield entry
            elif item in TOOL_CALLS:
                name = body.get("name") or ("shell" if item == "local_shell_call" else None)
                if body.get("namespace"):
                    name = body["namespace"] + "__" + name
                held.append(record("assistant", "tool_use", name=name, input=parsed(body.get(TOOL_CALLS[item])),
                                   call_id=body.get("call_id")))
            elif item in TOOL_OUTPUTS:
                yield from held
                held = []
                yield record("user", "tool_result", text=flatten(body.get("output")), call_id=body.get("call_id"))
    yield from held
