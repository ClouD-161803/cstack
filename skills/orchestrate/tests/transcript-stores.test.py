#!/usr/bin/env python3
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
FIX = HERE / "fixtures"
sys.path.insert(0, str(HERE.parent / "scripts"))

import transcripts  # noqa: E402

KEYS = {"role", "kind", "text", "name", "input", "call_id", "timestamp", "session", "model", "meta", "sidechain",
        "usage"}


def build(tmp, sql):
    db = Path(tmp) / (Path(sql).stem + ".db")
    con = sqlite3.connect(str(db))
    con.executescript(Path(sql).read_text())
    con.commit()
    con.close()
    return db


def brief(recs):
    return [(record["session"], record["role"], record["kind"], record["text"] or record["name"], record["meta"], record["sidechain"]) for record in recs]


class StoreReaderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def check_keys(self, recs):
        self.assertTrue(recs)
        for record in recs:
            self.assertEqual(set(record), KEYS)

    def test_opencode(self):
        from transcripts import opencode
        db = build(self.tmp, FIX / "opencode.sql")
        recs = list(opencode.records(db))
        self.check_keys(recs)
        self.assertEqual(brief(recs), [
            ("ses_root", "user", "text", "Count the files.", False, False),
            ("ses_root", "user", "text", "Called the Read tool on AGENTS.md", True, False),
            ("ses_root", "assistant", "tool_use", "bash", False, False),
            ("ses_root", "user", "tool_result", "a.txt\nb.txt", False, False),
            ("ses_root", "assistant", "text", "Two files.", False, False),
            ("ses_child", "user", "text", "Child prompt.", False, True),
            ("ses_child", "assistant", "tool_use", "read", False, True),
            ("ses_child", "user", "tool_result", "File not found", False, True),
            ("ses_child", "assistant", "text", "Child answer.", False, True),
            ("ses_both", "user", "text", "Loaded AGENTS.md", True, False),
            ("ses_both", "user", "text", "What does a.txt say?", False, False),
            ("ses_both", "assistant", "tool_use", "read", False, False),
            ("ses_both", "user", "tool_result", "alpha", False, False),
            ("ses_both", "assistant", "text", "It says alpha.", False, False),
            ("ses_both", "assistant", "usage", None, False, False)])
        self.assertEqual((recs[2]["input"], recs[2]["call_id"], recs[3]["call_id"]), ({"command": "ls"}, "call_1", "call_1"))
        self.assertEqual((recs[11]["call_id"], recs[12]["call_id"]), ("call_2", "call_2"))
        self.assertEqual([recs[4]["model"], recs[13]["model"], recs[0]["model"]], ["model-v1", "model-v2", None])
        self.assertEqual([recs[0]["timestamp"], recs[3]["timestamp"], recs[12]["timestamp"]],
                         ["2026-10-20T14:00:01.000Z", "2026-10-20T14:00:04.000Z", "2026-10-20T14:00:24.000Z"])
        self.assertEqual([entry["id"] for entry in opencode.sessions(db)], ["ses_root", "ses_child", "ses_both"])
        self.assertEqual(brief(opencode.records(db, session="ses_child")), brief(recs[5:9]))
        root = {"in": 100, "out": 12, "cr": 50, "cw": 5, "cw1h": 0, "response": "msg_02"}
        both = {"in": 200, "out": 36, "cr": 150, "cw": 0, "cw1h": 0, "response": "ses_both#4"}
        self.assertEqual([record["usage"] for record in recs[2:5]], [root, None, root])
        self.assertEqual([record["usage"] for record in recs[11:15]],
                         [both, None, both, {"in": 210, "out": 0, "cr": 0, "cw": 0, "cw1h": 0, "response": "ses_both#5"}])
        self.assertEqual(recs[6]["usage"]["response"], "msg_04")
        self.assertTrue(all(record["usage"] is None for record in recs if record["role"] == "user"))

    def test_antigravity(self):
        from transcripts import antigravity
        root = Path(self.tmp) / "antigravity"
        shutil.copytree(str(FIX / "antigravity"), str(root))
        (root / "conversations").mkdir()
        con = sqlite3.connect(str(root / "conversations" / "conv-1.db"))
        con.execute("CREATE TABLE executor_metadata (idx integer, data blob, PRIMARY KEY (idx))")
        con.execute("INSERT INTO executor_metadata VALUES (0, ?)", (b"\x0a\x12gemini-fixture-high\x10\x01",))
        con.commit()
        con.close()
        recs = list(antigravity.records(root))
        self.check_keys(recs)
        self.assertEqual(brief(recs), [
            ("conv-1", "user", "text", "Count the files.", False, False),
            ("conv-1", "assistant", "tool_use", "run_command", False, False),
            ("conv-1", "user", "tool_result", "a.txt\nb.txt", False, False),
            ("conv-1", "user", "text", "Background task finished.", True, False),
            ("conv-1", "assistant", "tool_use", "search_web", False, False),
            ("conv-1", "assistant", "tool_use", "view_file", False, False),
            ("conv-1", "user", "tool_result", "alpha", False, False),
            ("conv-1", "assistant", "text", "Two files.", False, False)])
        self.assertEqual(recs[1]["input"]["CommandLine"], "ls")
        self.assertTrue(recs[1]["call_id"])
        self.assertEqual(recs[1]["call_id"], recs[2]["call_id"])
        self.assertEqual(recs[5]["call_id"], recs[6]["call_id"])
        self.assertNotEqual(recs[4]["call_id"], recs[6]["call_id"])
        self.assertEqual((recs[7]["model"], recs[7]["timestamp"]), ("gemini-fixture-high", "2026-10-20T14:00:07.000Z"))
        self.assertNotIn("thinking", " ".join(record["text"] for record in recs))
        self.assertEqual([entry["id"] for entry in antigravity.sessions(root)], ["conv-1"])
        (root / "conversations" / "conv-1.db").unlink()
        alone = list(antigravity.records(root / "brain" / "conv-1"))
        self.assertEqual(brief(alone), brief(recs))
        self.assertIsNone(alone[7]["model"])

    def test_antigravity_model_on_step(self):
        from transcripts import antigravity
        root = Path(self.tmp) / "antigravity-step-model"
        chunks = root / "brain" / "conv-2" / ".system_generated" / "logs" / "chunks" / "transcript_full"
        chunks.mkdir(parents=True)
        (chunks / "00000000.jsonl").write_text(
            '{"step_index":0,"source":"USER_EXPLICIT","type":"USER_INPUT","created_at":"2026-11-20T20:41:50Z",'
            '"content":"Say hi."}\n'
            '{"step_index":1,"source":"MODEL","type":"PLANNER_RESPONSE","created_at":"2026-11-20T20:41:51Z",'
            '"model":"gemini-3.8-flash-low","content":"Hi."}\n')
        recs = list(antigravity.records(root))
        self.assertEqual([(record["kind"], record["model"]) for record in recs], [("text", None), ("text", "gemini-3.8-flash-low")])

    def test_antigravity_unopenable_conversation_db(self):
        from transcripts import antigravity
        root = Path(self.tmp) / "antigravity-locked"
        shutil.copytree(str(FIX / "antigravity"), str(root))
        db = root / "conversations" / "conv-1.db"
        db.parent.mkdir(exist_ok=True)
        db.write_bytes(b"")
        os.chmod(str(db), 0)
        try:
            recs = list(antigravity.records(root))
        finally:
            os.chmod(str(db), 0o600)
        self.assertTrue(recs)
        self.assertTrue(all(record["model"] is None for record in recs))

    def test_t3(self):
        from transcripts import t3
        db = build(self.tmp, FIX / "t3.sql")
        recs = list(t3.records(db, provider="antigravity"))
        self.check_keys(recs)
        self.assertEqual(brief(recs), [
            ("thr_main", "user", "text", "Count the files.", False, False),
            ("thr_main", "assistant", "tool_use", "command_execution", False, False),
            ("thr_main", "user", "tool_result", "a.txt\nb.txt", False, False),
            ("thr_main", "assistant", "tool_use", "Read", False, False),
            ("thr_main", "user", "tool_result", "alpha", False, False),
            ("thr_main", "assistant", "text", "Two files.", False, False),
            ("thr_child", "user", "text", "Child brief.", False, True),
            ("thr_child", "assistant", "text", "Child answer.", False, True)])
        self.assertEqual((recs[1]["call_id"], recs[2]["call_id"], recs[1]["input"]), ("it_2", "it_2", "ls"))
        self.assertEqual((recs[5]["model"], recs[5]["timestamp"]), ("gemini-fixture", "2026-10-20T14:00:06.000Z"))
        self.assertEqual(recs[2]["timestamp"], "2026-10-20T14:00:03.000Z")

    def test_stores(self):
        found = transcripts.stores()
        self.assertEqual(set(found), {"claude", "codex", "opencode", "antigravity"})
        for paths in found.values():
            self.assertIsInstance(paths, list)
            self.assertEqual(len({str(Path(candidate).resolve()) for candidate in paths}), len(paths))
        self.assertEqual(set(transcripts.READERS) & set(found), set(found))

    def test_stores_finds_any_wrapper_home(self):
        projects = Path(self.tmp) / ".config" / "work" / "claude-home" / "projects"
        projects.mkdir(parents=True)
        self.assertEqual(transcripts.stores(self.tmp)["claude"], [str(projects)])

    def test_records_for(self):
        db = build(self.tmp, FIX / "opencode.sql")
        self.assertEqual(brief(transcripts.records_for("opencode", db)),
                         brief(transcripts.READERS["opencode"].records(db)))
        folder = Path(self.tmp) / "codex"
        folder.mkdir()
        shutil.copy(str(FIX / "codex-rollout.jsonl"), str(folder))
        self.assertEqual(brief(transcripts.records_for("codex", folder)),
                         brief(transcripts.records(FIX / "codex-rollout.jsonl")))


if __name__ == "__main__":
    unittest.main()
