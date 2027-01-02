#!/usr/bin/env python3
"""Offline fixtures for fable_callers.py. Run: python3 -m unittest scripts/token-usage/test_fable_callers.py"""
import contextlib
import io
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fable_callers as fable  # noqa: E402


def simple_map(_name, paths, parse, jobs=8):
    return [parse(path) for path in paths]


def write_bus(path):
    con = sqlite3.connect(path)
    con.execute("create table coordination_messages(sender text, recipient text, created_at text, summary text)")
    con.execute("create table usage_events(created_at text, tool text, event_type text)")
    con.executemany("insert into coordination_messages values(?,?,?,?)", [
        ("kepler-bot", "claude-session", "2026-12-01", "hello"),
        ("chatgpt", "claude-fable", "2026-12-01", "hello"),
        ("claude-fable", "chatgpt", "2026-12-02", "--model fable"),
    ])
    con.commit()
    con.close()


class FableFixtures(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.tr = self.base / "transcripts"
        self.cx = self.base / "codex"
        self.tr.mkdir()
        self.cx.mkdir()
        self.db = self.base / "bus.sqlite"
        write_bus(self.db)

    def env(self):
        return patch.multiple(fable, TR=str(self.tr), CX=str(self.cx), DB=str(self.db), map_files=simple_map)

    def run_main(self, *args):
        with self.env(), patch.object(sys, "argv", ["fable_callers.py", *args]), \
                contextlib.redirect_stdout(io.StringIO()):
            fable.main()

    def mcp_data(self, path):
        path.write_text(json.dumps({"keep": True, "mcp": {"summary": {
            "calls_completed": 10, "tools": 1, "first": "2026-12-01", "last": "2026-12-02",
            "request_failed": 0, "transport_failed": 0}}}))

    def test_same_transcript_matched_by_two_bus_names_is_counted_once(self):
        project = self.tr / "claude-demo-fable"
        project.mkdir()
        path = project / "session.jsonl"
        path.touch()
        with patch.object(fable, "TR", str(self.tr)):
            counts = fable.named_fable_models(["claude-demo-fable", "claude-fable"], {str(path): {"sonnet-5-5": 3}})
        self.assertEqual(counts, {"sonnet-5-5": 3})

    def test_bare_fable_name_does_not_claim_unrelated_projects(self):
        project = self.tr / "-home-agents-workspace-ghibli-fable-work"
        project.mkdir()
        path = project / "session.jsonl"
        path.touch()
        with patch.object(fable, "TR", str(self.tr)):
            counts = fable.named_fable_models(["fable"], {str(path): {"opus-5-5": 4}})
        self.assertEqual(counts, {})

    def test_merge_reuse_keeps_newer_existing_traffic(self):
        out, data = self.base / "out.json", self.base / "data.json"
        old = {"built": "2026-12-19", "invocations_by_model": {}}
        newer = {"built": "2026-12-21", "invocations_by_model": {"fable": {"runs": 9}}}
        out.write_text(json.dumps(old))
        data.write_text(json.dumps({"keep": 1, "traffic": newer}))
        self.run_main(str(out), "--reuse", "--merge", str(data))
        saved = json.loads(data.read_text())
        self.assertEqual(saved["traffic"], newer)
        self.assertEqual(saved["keep"], 1)

    def test_merge_reuse_accepts_newer_out_over_older_traffic(self):
        out, data = self.base / "out.json", self.base / "data.json"
        newer = {"built": "2026-12-21", "invocations_by_model": {"fable": {"runs": 9}}}
        older = {"built": "2026-12-19", "invocations_by_model": {"fable": {"runs": 1}}}
        out.write_text(json.dumps(newer))
        data.write_text(json.dumps({"traffic": older}))
        self.run_main(str(out), "--reuse", "--merge", str(data))
        self.assertEqual(json.loads(data.read_text())["traffic"], newer)

    def test_masked_name_leaves_no_trace_in_data_or_snippet(self):
        out, data, snippet = self.base / "out.json", self.base / "data.json", self.base / "snippet.html"
        self.mcp_data(data)
        self.run_main(str(out), "--merge", str(data), "--snippet", str(snippet))
        saved_text = data.read_text()
        snip_text = snippet.read_text()
        self.assertNotIn("kepler", saved_text.lower())
        self.assertNotIn("kepler", snip_text.lower())
        self.assertNotIn("kepler", json.loads(saved_text)["traffic"])
        self.assertIn("Another consumer", saved_text)
        self.assertIn("ChatGPT or Codex", snip_text)

    def test_reused_old_block_is_masked_before_merge_and_snippet(self):
        out, data, snippet = self.base / "out.json", self.base / "data.json", self.base / "snippet.html"
        self.mcp_data(data)
        old = {
            "built": "2026-12-01",
            "coverage": {"transcripts": {"first": "2026-12-01", "last": "2026-12-01", "fable_first": "2026-12-01", "fable_last": "2026-12-01"},
                         "bus": {"first": "2026-12-01", "last": "2026-12-01", "messages": 2},
                         "mcp": {"first": "2026-12-01", "last": "2026-12-01"}},
            "invocations_by_model": {"fable": {"runs": 1, "messages": 2, "subagent_runs": 0, "main_sessions": 1}},
            "fable_invokers": [["Claude CLI session started on Fable", 1]],
            "fable_paths": [["CLI session", 1]],
            "bus": {"sent": [["Kepler", 1]], "received": [["ChatGPT", 1]]},
            "bus_to_fable_named": {"messages": 1, "recipients": 1, "by_sender": [["Kepler", 1]], "first": "2026-12-01", "last": "2026-12-01",
                                    "real_model_of_those_sessions_messages": []},
            "kepler": {"sent_to": []},
            "other_paths": {"launch_commands_naming_fable": {}},
        }
        out.write_text(json.dumps(old))
        self.run_main(str(out), "--reuse", "--merge", str(data), "--snippet", str(snippet))
        saved = json.loads(data.read_text())["traffic"]
        self.assertNotIn("kepler", json.dumps(saved).lower())
        self.assertIn("Another consumer", json.dumps(saved))
        self.assertNotIn("kepler", snippet.read_text().lower())

    def test_truncated_and_malformed_transcript_lines_do_not_crash(self):
        project = self.tr / "demo"
        project.mkdir()
        path = project / "session.jsonl"
        path.write_text("\n".join([
            json.dumps({"type": "assistant", "entrypoint": "cli", "timestamp": "2026-12-01T00:00:00Z",
                        "message": {"model": "claude-fable"}}),
            '{"type":"assistant","message":{"model":"claude-fable"',
            '"fable"',
            json.dumps({"type": "assistant", "message": "truncated fable"}),
            json.dumps({"type": "assistant", "entrypoint": "cli", "message": {"model": "claude-fable"}}),
        ]) + "\n")
        (project / "session.meta.json").write_text("[]")
        with self.env():
            runs, main_model, nfiles, launches = fable.transcripts()
            by_model, inv, paths, sub_type, weekly = fable.summarize(runs, main_model)
            self.assertEqual(nfiles, 1)
            self.assertEqual(by_model["fable"]["runs"], 1)
            self.assertEqual(by_model["fable"]["messages"], 2)
            self.assertEqual(inv["Claude CLI session started on Fable"], 1)
            self.assertEqual(fable.window(runs, "fable"), ("2026-12-01", "2026-12-01"))

    def test_truncated_and_malformed_codex_lines_do_not_crash(self):
        codex = self.cx / "sessions"
        codex.mkdir()
        (codex / "rollout.jsonl").write_text("\n".join([
            '{"payload":{"type":"function_call","arguments":"fable',
            '["fable"]',
            json.dumps({"payload": {"type": "function_call", "arguments": "null"}}),
            json.dumps({"payload": {"type": "function_call", "arguments": json.dumps({"cmd": ["claude", "--model", "fable"]})}}),
        ]) + "\n")
        with self.env():
            self.assertEqual(fable.launch_commands(0), {"codex": 1})

    def test_malformed_timestamps_and_list_commands_do_not_crash(self):
        project = self.tr / "demo"
        project.mkdir()
        (project / "session.jsonl").write_text("\n".join([
            json.dumps({"type": "assistant", "entrypoint": "cli", "timestamp": "not-a-date",
                        "message": {"model": "claude-fable"}}),
            json.dumps({"type": "assistant", "entrypoint": "cli", "timestamp": 123,
                        "message": {"model": "claude-fable"}}),
            json.dumps({"type": "assistant", "message": {"model": "claude-fable"}}),
        ]) + "\n")
        (project / "session.meta.json").write_text("null")
        codex = self.cx / "sessions"
        codex.mkdir()
        (codex / "rollout.jsonl").write_text(json.dumps({
            "payload": {"type": "function_call", "arguments": json.dumps({"cmd": ["claude", 7, "--model", "fable"]})}
        }) + "\n")
        with self.env():
            runs, main_model, nfiles, launches = fable.transcripts()
            by_model, inv, paths, sub_type, weekly = fable.summarize(runs, main_model)
            self.assertEqual(by_model["fable"]["messages"], 3)
            self.assertEqual(fable.window(runs, "fable"), (None, None))
            self.assertEqual(fable.launch_commands(0), {"codex": 1})

    def test_bus_handles_null_names_and_empty_dates(self):
        con = sqlite3.connect(self.db)
        con.execute("delete from coordination_messages")
        con.executemany("insert into coordination_messages values(?,?,?,?)", [
            (None, "claude-fable", "", "--model fable"),
            ("chatgpt", "claude-fable", "", "hello"),
            ("kepler", "claude-fable", None, "--model fable"),
        ])
        con.commit()
        con.close()
        with self.env():
            out, names = fable.bus()
        self.assertEqual(out["messages"], 3)
        self.assertEqual(out["to_fable_named"], 3)
        self.assertEqual(out["to_fable_named_range"], [None, None])

    def test_mcp_summary_and_existing_data_are_masked(self):
        out, data, snippet = self.base / "out.json", self.base / "data.json", self.base / "snippet.html"
        self.mcp_data(data)
        saved = json.loads(data.read_text())
        saved["mcp"]["summary"]["tools"] = "Kepler tools"
        saved["note"] = "Kepler memo"
        data.write_text(json.dumps(saved))
        self.run_main(str(out), "--merge", str(data), "--snippet", str(snippet))
        saved_text = data.read_text()
        snip_text = snippet.read_text()
        self.assertNotIn("kepler", saved_text.lower())
        self.assertNotIn("kepler", snip_text.lower())
        self.assertIn("Another consumer tools", snip_text)
        self.assertEqual(json.loads(saved_text)["note"], "Another consumer memo")

    def test_hardlinked_merge_is_refused_cleanly(self):
        victim = self.base / "victim.json"
        victim.write_text('{"keep": 1}')
        hard = self.base / "hard.json"
        os.link(victim, hard)
        with self.assertRaises(SystemExit) as cm:
            self.run_main(str(self.base / "out.json"), "--merge", str(hard))
        self.assertIn("refusing hardlinked input", str(cm.exception))

    def test_nonregular_merge_is_refused_cleanly(self):
        fifo = self.base / "fifo.json"
        os.mkfifo(fifo)
        with self.assertRaises(SystemExit) as cm:
            self.run_main(str(self.base / "out.json"), "--merge", str(fifo))
        self.assertIn("refusing non-regular input", str(cm.exception))

    def test_subagent_parent_is_the_session_file_next_to_the_subagents_dir(self):
        project = self.tr / "proj"
        (project / "subagents").mkdir(parents=True)
        (project / "session.jsonl").write_text(json.dumps(
            {"type": "assistant", "entrypoint": "cli", "timestamp": "2026-12-01T00:00:00Z",
             "message": {"model": "claude-opus-5-5"}}) + "\n")
        (project / "subagents" / "sub.jsonl").write_text(json.dumps(
            {"type": "assistant", "entrypoint": "sdk-cli", "timestamp": "2026-12-02T00:00:00Z",
             "message": {"model": "claude-fable"}}) + "\n")
        with self.env():
            runs, main_model, nfiles, launches = fable.transcripts()
            by_model, inv, paths, sub_type, weekly = fable.summarize(runs, main_model)
        self.assertEqual(inv["Claude opus-5-5 session, via Agent tool"], 1)
        self.assertNotIn("Claude parent not mirrored session, via Agent tool", inv)

    def test_masked_removes_nested_keys_naming_paused_consumer(self):
        out = fable.masked({"kepler_sent_to": [["x", 1]], "ok": {"Kepler": "x", "keep": "Kepler text"}})
        self.assertNotIn("kepler", json.dumps(out).lower())
        self.assertEqual(out, {"ok": {"keep": "Another consumer text"}})


if __name__ == "__main__":
    unittest.main()
