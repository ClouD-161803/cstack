import glob
import json
import os
import sqlite3
import re
from collections import Counter, deque

from .common import connect, has_table, iso, record

STORE = "~/.gemini/antigravity"
MODEL = re.compile(rb"\b((?:gemini|claude|gpt)-[0-9A-Za-z][0-9A-Za-z.\-]*)")


def conversation_dirs(path):
    path = os.path.expanduser(str(path))
    if os.path.isdir(os.path.join(path, ".system_generated")):
        return [path]
    found = [conversation for conversation in glob.glob(os.path.join(path, "brain", "*")) if os.path.isdir(os.path.join(conversation, ".system_generated"))]
    return sorted(found, key=lambda conversation: (os.path.getmtime(conversation), conversation))


def sessions(path):
    return [{"id": os.path.basename(conversation), "path": conversation} for conversation in conversation_dirs(path)]


def steps(folder):
    chunks = os.path.join(folder, ".system_generated", "logs", "chunks")
    files = sorted(glob.glob(os.path.join(chunks, "transcript_full", "*.jsonl"))) or \
        sorted(glob.glob(os.path.join(chunks, "transcript", "*.jsonl")))
    text = ""
    for filename in files:
        with open(filename, encoding="utf-8", errors="replace") as handle:
            text += handle.read()
    for line in text.splitlines():
        try:
            step = json.loads(line)
        except ValueError:
            continue
        if isinstance(step, dict):
            yield step


def model(folder):
    db = os.path.join(os.path.dirname(os.path.dirname(folder)), "conversations", os.path.basename(folder) + ".db")
    if not os.path.isfile(db):
        return None
    try:
        con = connect(db)
        try:
            if not has_table(con, "executor_metadata"):
                return None
            names = Counter(model_name.decode() for (blob,) in con.execute("SELECT data FROM executor_metadata")
                            if isinstance(blob, bytes) for model_name in MODEL.findall(blob))
            return names.most_common(1)[0][0] if names else None
        finally:
            con.close()
    except sqlite3.Error:
        return None


def records(path):
    for folder in conversation_dirs(path):
        yield from conversation_records(folder)


def conversation_records(folder):
    session, name = os.path.basename(folder), model(folder)
    pending = deque()
    for step in steps(folder):
        kind, timestamp, text = step.get("type"), iso(step.get("created_at")), step.get("content") or ""
        if kind == "USER_INPUT" and text.strip():
            yield record("user", "text", session, timestamp, text=text, meta=step.get("source") != "USER_EXPLICIT")
        elif kind == "SYSTEM_MESSAGE" and text.strip():
            yield record("user", "text", session, timestamp, text=text, meta=True)
        elif kind == "PLANNER_RESPONSE":
            pending.clear()
            if text.strip():
                yield record("assistant", "text", session, timestamp, text=text, model=step.get("model") or name)
            for index, call in enumerate(step.get("tool_calls") or []):
                call_id = "%s:%s:%d" % (session, step.get("step_index"), index)
                pending.append(call_id)
                yield record("assistant", "tool_use", session, timestamp, name=call.get("name"), input=call.get("args"),
                             call_id=call_id, model=step.get("model") or name)
        elif pending:
            yield record("user", "tool_result", session, timestamp, text=text, call_id=pending.popleft())
