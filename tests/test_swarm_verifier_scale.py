import contextlib
import io
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import swarm_verifier


class SwarmVerifierScaleTests(unittest.TestCase):
    def test_1000_seed_gate_is_deterministic_and_balanced(self):
        runs = []
        for _ in range(2):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = swarm_verifier.verify(1000)
            self.assertEqual(code, 0)
            lines = output.getvalue().splitlines()
            self.assertEqual(len(lines), 1001)
            receipts = [json.loads(line) for line in lines[:-1]]
            summary = json.loads(lines[-1])
            self.assertEqual([r["seed"] for r in receipts], list(range(1000)))
            self.assertTrue(all(r["ok"] for r in receipts))
            self.assertEqual(summary["summary"], "1000_GATE_PERFECT")
            self.assertEqual(summary["kind_counts"],
                             {"glyph": 200, "iqp": 200, "jones": 200,
                              "gyroid": 200, "capacity": 200})
            self.assertEqual(summary["paid"], 0)
            self.assertEqual(summary["gemma"], 0)
            runs.append(output.getvalue())
        self.assertEqual(runs[0], runs[1])

    def test_small_scale_and_default_cli(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(swarm_verifier.verify(5), 0)
        summary = json.loads(output.getvalue().splitlines()[-1])
        self.assertEqual(summary["passed"], 5)

    def test_invalid_seed_count_fails_closed(self):
        for value in (0, -1, True, 1.5):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    swarm_verifier.verify(value)

    def test_invalid_seed_fails_closed(self):
        for value in (-1, True, 1.5):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    swarm_verifier.gate(value)


if __name__ == "__main__":
    unittest.main()
