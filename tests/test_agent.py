"""Core adapter contract; no optional dependencies or live models."""

from pathlib import Path
import json
import subprocess
import sys
import unittest
from unittest.mock import patch

from os1_runtime.mcp_server import os1_solve, os1_policy, os1_intent, os1_compare


class AgentTests(unittest.TestCase):
    def test_cli_recount(self):
        row = {"id": "one", "before": True, "after": False}
        cmd = [
            sys.executable,
            "-m",
            "os1_runtime",
            "compare",
            "--reference",
            "bare",
            "--variant",
            "tool",
        ]
        checked = subprocess.run(
            cmd, input=json.dumps(row), text=True, capture_output=True, check=True
        )
        self.assertEqual(json.loads(checked.stdout)["broken_ids"], ["one"])

    def test_all_transitions(self):
        rows = [
            dict(id=str(i), before=a, after=b)
            for i, (a, b) in enumerate([(False, True), (True, False), (True, True), (False, False)])
        ]
        result = os1_compare("base", "new", rows)
        self.assertEqual(
            [result[k] for k in ("fixed_count", "broke_correct_count", "net")], [1, 1, 0]
        )
        self.assertEqual(result["broken_ids"], ["1"])
        with self.assertRaises(ValueError):
            os1_compare("base", "base", rows)
        for bad in (
            [],
            rows + rows,
            [dict(id="x", before="false", after=True)],
            [dict(id="empty", after=True)],
        ):
            with self.assertRaises(ValueError):
                os1_compare("base", "new", bad)

    @patch("socket.socket.connect", side_effect=AssertionError("unexpected network"))
    def test_no_remote_model(self, _):
        self.assertEqual(os1_solve("7 * 8")["answer"], "56")
        self.assertEqual(os1_solve("Explain a receipt.")["status"], "needs_baseline")
        r = os1_solve("Explain a receipt.", "  received\n")
        self.assertEqual((r["answer"], r["status"]), ("  received\n", "fallback"))
        self.assertEqual(
            os1_policy(), (Path(__file__).resolve().parents[1] / "OS1.txt").read_text()
        )

    def test_one_case_per_call(self):
        turns = ["I forgot my password. Please help me reset my password."] * 6
        prior = ["recover_password"] * 5
        self.assertEqual(os1_intent(turns[:1], [])["status"], "needs_baseline")
        self.assertEqual(os1_intent(turns, prior)["receipt"]["donor_depth"], 4)
        with self.assertRaises(ValueError):
            os1_intent(turns, prior[:-1])
        with self.assertRaises(ValueError):
            os1_intent(turns, prior[:-1] + ["status"])
        self.assertEqual(os1_intent(["New case"], [])["depth"], 1)


if __name__ == "__main__":
    unittest.main()
