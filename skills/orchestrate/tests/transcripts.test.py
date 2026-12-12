#!/usr/bin/env python3
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "scripts"
FIX = HERE / "fixtures"
sys.path.insert(0, str(SCRIPTS))

import transcripts  # noqa: E402
from transcripts import claude, codex  # noqa: E402

FIELDS = ("role", "kind", "text", "name", "input", "call_id", "timestamp", "meta", "sidechain", "usage")


def usage(tokens_in, tokens_out, response):
    return {"in": tokens_in, "out": tokens_out, "cr": 0, "cw": 0, "cw1h": 0, "response": response}


USAGE = [usage(10, 2, "r0"), usage(10, 5, "r1"), usage(10, 7, "r2"), usage(10, 3, "r3"), usage(10, 5, "r4")]


def comparable(records):
    return [{field: record[field] for field in FIELDS} for record in records]


class ReaderTests(unittest.TestCase):
    def test_codex_matches_claude(self):
        self.assertEqual(comparable(codex.records(FIX / "codex-rollout.jsonl")),
                         comparable(claude.records(FIX / "claude-transcript.jsonl")))

    def test_codex_records(self):
        recs = list(codex.records(FIX / "codex-rollout.jsonl"))
        self.assertEqual([(record["role"], record["kind"], record["meta"]) for record in recs], [
            ("user", "text", True), ("user", "text", True), ("user", "text", False),
            ("assistant", "usage", False),
            ("assistant", "tool_use", False), ("user", "tool_result", False),
            ("assistant", "tool_use", False), ("user", "tool_result", False),
            ("assistant", "tool_use", False), ("user", "tool_result", False),
            ("assistant", "text", False)])
        self.assertEqual(recs[4]["input"], {"cmd": "ls"})
        self.assertEqual(recs[8]["name"], "mcp__fixture__echo")
        self.assertEqual({record["session"] for record in recs}, {"fixture-thread"})
        self.assertEqual(recs[-1]["model"], "gpt-fixture")
        self.assertNotIn("sandboxed", " ".join(record["text"] for record in recs))

    def test_usage_per_response(self):
        for reader in (claude, codex):
            recs = list(reader.records(FIX / ("claude-transcript.jsonl" if reader is claude else "codex-rollout.jsonl")))
            self.assertEqual([record["usage"] for record in recs if record["role"] == "assistant"], USAGE, reader.__name__)
            self.assertTrue(all(record["usage"] is None for record in recs if record["role"] == "user"), reader.__name__)
            only = [record for record in recs if record["kind"] == "usage"]
            self.assertEqual([(record["role"], record["text"], record["model"]) for record in only], [("assistant", "", "gpt-fixture")])
            self.assertEqual(only[0]["timestamp"], "2026-10-19T10:00:02.050Z")

    def test_claude_streamed_rows_share_a_response(self):
        recs = list(claude.records(FIX / "claude-transcript.jsonl"))
        self.assertEqual([record["usage"]["response"] for record in recs if record["usage"]], ["r0", "r1", "r2", "r3", "r4"])

    def test_codex_subagent_is_sidechain(self):
        recs = list(codex.records(FIX / "codex-subagent.jsonl"))
        self.assertTrue(recs and all(record["sidechain"] for record in recs))

    def test_format_detection(self):
        self.assertEqual(transcripts.harness(FIX / "codex-rollout.jsonl"), "codex")
        self.assertEqual(transcripts.harness(FIX / "claude-transcript.jsonl"), "claude")
        self.assertEqual(comparable(transcripts.records(FIX / "codex-rollout.jsonl")),
                         comparable(codex.records(FIX / "codex-rollout.jsonl")))

    def test_condensed_output_is_the_same(self):
        def condense(name):
            completed = subprocess.run([sys.executable, str(SCRIPTS / "condense_transcript.py"), str(FIX / name)],
                               capture_output=True, text=True)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            return completed.stdout
        out = condense("codex-rollout.jsonl")
        self.assertEqual(out, condense("claude-transcript.jsonl"))
        self.assertIn("USER: List the files, then add a line.", out)
        self.assertIn('  [call] exec_command {"cmd": "ls"}', out)
        self.assertIn("  [result] a.txt\nb.txt", out)
        self.assertIn("ASSISTANT: Done: two files listed and c.txt added.", out)
        self.assertNotIn("thinking about files", out)
        self.assertNotIn("usage", out)
        self.assertNotIn("AGENTS.md instructions", out)
        self.assertNotIn("<environment_context>", out)


if __name__ == "__main__":
    unittest.main()
