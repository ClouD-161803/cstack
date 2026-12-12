import glob
import json
import os

from . import claude, codex
from . import antigravity, opencode, t3  # noqa: F401

READERS = {"claude": claude, "codex": codex}
READERS.update({"opencode": opencode, "antigravity": antigravity})


def harness(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if isinstance(rec, dict) and "payload" in rec and rec.get("type") in codex.RECORD_TYPES:
                return "codex"
            return "claude"
    return "claude"


def records(path):
    return READERS[harness(path)].records(path)


def stores(home=None):
    home = os.path.expanduser(home or "~")

    def at(*parts):
        return os.path.join(home, *parts)

    codex_homes = [at(".codex")] + ([os.environ["CODEX_HOME"]] if os.environ.get("CODEX_HOME") else []) + \
        sorted(glob.glob(at(".config", "*", "codex-home")))
    found = {
        "claude": [at(".claude", "projects")] + sorted(glob.glob(at(".config", "*", "claude-home", "projects"))),
        "codex": [os.path.join(codex_home, subdir) for codex_home in codex_homes for subdir in ("sessions", "archived_sessions")],
        "opencode": [at(".local", "share", "opencode", "opencode.db")],
        "antigravity": [at(".gemini", "antigravity"), at(".gemini", "antigravity-cli")] +
        sorted(glob.glob(at(".t3", "userdata", "providers", "antigravity", "*", "antigravity-acp"))),
    }
    for name, paths in found.items():
        seen, kept = set(), []
        for candidate in paths:
            real = os.path.realpath(candidate)
            if os.path.exists(candidate) and real not in seen:
                seen.add(real)
                kept.append(candidate)
        found[name] = kept
    return found


def records_for(name, path):
    path = os.path.expanduser(str(path))
    if name in ("claude", "codex") and os.path.isdir(path):
        files = sorted(glob.glob(os.path.join(path, "**", "*.jsonl"), recursive=True),
                       key=lambda filename: (os.path.getmtime(filename), filename))
        return (rec for filename in files for rec in READERS[name].records(filename))
    return READERS[name].records(path)
