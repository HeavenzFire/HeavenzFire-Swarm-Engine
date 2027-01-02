import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import handoff_cli


class HandoffCliTests(unittest.TestCase):
    def test_reads_jsonl_and_rejects_non_object(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.jsonl"
            path.write_text(
                '{"task_id":"a","lane":"swarm","decision":"dispatch"}\n\n'
                '{"task_id":"b","lane":"gpt","decision":"defer"}\n',
                encoding="utf-8",
            )
            self.assertEqual(len(handoff_cli.read_ledger(path)), 2)
            path.write_text('[]\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "must be an object"):
                handoff_cli.read_ledger(path)

    def test_invalid_json_reports_line_number(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken.jsonl"
            path.write_text('{"ok":true}\n{bad}\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, r"broken.jsonl:2"):
                handoff_cli.read_ledger(path)

    def test_missing_ledger_is_empty_not_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(handoff_cli.read_ledger(Path(tmp) / "missing.jsonl"), [])

    def test_ledger_summary_counts_decisions_and_last_balance(self):
        entries = [
            {"lane": "swarm", "decision": "dispatch", "quota_remaining_after": 99},
            {"lane": "swarm", "decision": "reroute", "quota_remaining_after": 98},
            {"lane": None, "decision": "defer"},
        ]
        summary = handoff_cli.summarize_ledger(entries, tail_size=2)
        self.assertEqual(summary["entry_count"], 3)
        self.assertEqual(summary["decision_counts"], {"defer": 1, "dispatch": 1, "reroute": 1})
        self.assertEqual(summary["lanes"]["swarm"]["last_remaining"], 98)
        self.assertEqual(len(summary["tail"]), 2)
        self.assertEqual(handoff_cli.summarize_ledger(entries, tail_size=0)["tail"], [])

    def test_packet_contains_git_state_constraints_and_ledger(self):
        git_state = {
            "repo": "HeavenzFire/HeavenzFire-Swarm-Engine",
            "branch": "feat/handoff-cli-20270102",
            "head_sha": "abc123",
            "dirty_files": ["notes.txt"],
        }
        packet = handoff_cli.build_packet(
            git_state, [{"lane": "swarm", "decision": "dispatch"}],
            "resume lane", ["implemented CLI"], ["run CI"], ["branch-only", "no merge"],
        )
        self.assertEqual(packet["schema_version"], 1)
        self.assertEqual(packet["head_sha"], "abc123")
        self.assertFalse(packet["working_tree"]["clean"])
        self.assertEqual(packet["constraints"], ["branch-only", "no merge"])
        self.assertEqual(packet["ledger"]["entry_count"], 1)

    def test_markdown_contains_branch_head_and_changes(self):
        packet = handoff_cli.build_packet(
            {"repo": "owner/repo", "branch": "feat/x", "head_sha": "deadbeef",
             "dirty_files": ["a.py"]},
            [], "goal", [], ["next"], ["no merge"],
        )
        rendered = handoff_cli.render_markdown(packet)
        self.assertIn("feat/x", rendered)
        self.assertIn("deadbeef", rendered)
        self.assertIn("a.py", rendered)
        self.assertIn("## Ledger summary", rendered)

    def test_cli_writes_json_and_markdown_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            json_out = Path(tmp) / "packet.json"
            md_out = Path(tmp) / "packet.md"
            state = {"repo": "owner/repo", "branch": "feat/x", "head_sha": "123",
                     "dirty_files": []}
            with patch.object(handoff_cli, "collect_git_state", return_value=state):
                result = handoff_cli.main([
                    "--ledger", str(Path(tmp) / "absent.jsonl"),
                    "--json-out", str(json_out), "--markdown-out", str(md_out),
                    "--done", "tests added", "--constraint", "never merge",
                ])
            self.assertEqual(result, 0)
            packet = json.loads(json_out.read_text(encoding="utf-8"))
            self.assertEqual(packet["done"], ["tests added"])
            self.assertIn("never merge", md_out.read_text(encoding="utf-8"))

    def test_collects_real_git_branch_head_and_dirty_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init", "-q", "-b", "feat/handoff-test"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.invalid"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=root, check=True)
            (root / "tracked.txt").write_text("base", encoding="utf-8")
            subprocess.run(["git", "add", "tracked.txt"], cwd=root, check=True)
            subprocess.run(["git", "commit", "-qm", "fixture"], cwd=root, check=True)
            (root / "untracked.txt").write_text("pending", encoding="utf-8")
            subprocess.run(
                ["git", "remote", "add", "origin", "https://github.com/HeavenzFire/HeavenzFire-Swarm-Engine.git"],
                cwd=root, check=True,
            )
            state = handoff_cli.collect_git_state(root)
            self.assertEqual(state["repo"], "HeavenzFire/HeavenzFire-Swarm-Engine")
            self.assertEqual(state["branch"], "feat/handoff-test")
            self.assertEqual(len(state["head_sha"]), 40)
            self.assertEqual(state["dirty_files"], ["untracked.txt"])
            self.assertEqual(state["repo"], root.name)


if __name__ == "__main__":
    unittest.main()
