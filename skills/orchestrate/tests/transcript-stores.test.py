#!/usr/bin/env python3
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
        self.assertEqual(set(found), {"claude", "codex"})
        for paths in found.values():
            self.assertIsInstance(paths, list)
            self.assertEqual(len({str(Path(candidate).resolve()) for candidate in paths}), len(paths))
        self.assertEqual(set(transcripts.READERS) & set(found), set(found))

    def test_stores_finds_any_wrapper_home(self):
        projects = Path(self.tmp) / ".config" / "work" / "claude-home" / "projects"
        projects.mkdir(parents=True)
        self.assertEqual(transcripts.stores(self.tmp)["claude"], [str(projects)])

    def test_records_for(self):
        folder = Path(self.tmp) / "codex"
        folder.mkdir()
        shutil.copy(str(FIX / "codex-rollout.jsonl"), str(folder))
        self.assertEqual(brief(transcripts.records_for("codex", folder)),
                         brief(transcripts.records(FIX / "codex-rollout.jsonl")))


if __name__ == "__main__":
    unittest.main()
