import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

from os1_runtime import OS1, NeedsBaseline, Reply, PrefixNB
from os1_runtime import solvers
from os1_runtime.runtime import PROMPT


class TestRuntime(unittest.TestCase):
    def test_registered_families(self):
        cases = {
            "What is 6 * (8 - 1)?": "42",
            "Consider the following new operations:\n$a # b$ equals $a + b$ if $a > b$ and $b$ otherwise.\nLet A = 9 # 1\nLet B = 2 # 3\nCompute A - B.": "7",
            "Balanced: ([])": "true",
            "Balanced: ([)]": "false",
            "From the following five expressions, only one evaluates to true. Which one is it?\n(A) False\n(B) 4 < 2\n(C) 3 > 0\n(D) not True\n(E) False": "(C)",
            "Red has cat, Blue has dog. Red and Blue swap. What does Red have?": "dog",
            "In a variant of English, we are given that the following sentences have correct adjective order:\n(1) big red ball (2) big blue box\nIn this variant of English, choose correct options.\n(A) small blue ball\n(B) red small box\n(K) None of the above": "A",
            "Table:\nid,price\nx,3\ny,8\nQuery: price for y": "8",
        }
        model = Mock(side_effect=AssertionError("unexpected inference"))
        routed = set()
        for question, answer in cases.items():
            with self.subTest(question=question[:25]):
                result = OS1(model).answer(question)
                self.assertEqual(result.answer, answer)
                self.assertEqual(result.receipt["adapter_calls"], 0)
                self.assertEqual(result.receipt["decision"], "adopt")
                routed.add(result.receipt["route"])
        self.assertEqual(routed, set(solvers.FAMILIES))
        model.assert_not_called()

    def test_multiline_swaps(self):
        q = (
            "Red, Blue, and Green are dancers at a square dance. "
            "At the start of a song, they each have a partner: Red is dancing with One, "
            "Blue is dancing with Two, and Green is dancing with Three.\n"
            "Throughout the song, the dancers often trade partners. "
            "First, Blue and Red switch partners (let's call it Action 1). "
            "Then, Red and Green switch partners. Finally, Action 1 repeats. "
            "At the end of the dance, Green is dancing with"
        )
        for prompt in [q, q.replace("\n", " "), q.replace("Then, ", "Then,\n")]:
            result = OS1().answer(prompt + "\nOptions:\n(A) One\n(B) Two\n(C) Three")
            self.assertEqual(result.answer, "(B)")

    def test_wrong_value_rejected_even_when_well_formed(self):
        valid = solvers.arithmetic("2+2")
        forged = solvers.Candidate("5", valid.check, valid.method)
        with patch.dict(solvers.EXECUTORS, {"multistep arithmetic": lambda _: forged}):
            result = OS1().answer("2+2", baseline="  four\n")
        self.assertEqual(result.answer, "  four\n")
        self.assertEqual(result.receipt["reason"], "verification_failed")

    def test_incomplete_or_ambiguous_preserves_control(self):
        for q in (
            "2025-01-02",
            "1/0",
            "3**5",
            "What is 2+2? Then explain.",
            "0.1+0.2",
            "Table:\nid,n\nx,3\nx,5\nQuery: n for x",
            "Red has cat, Blue has dog. Action 7 repeats. What does Red have?",
            "Compute: __import__('example')",
            "From the following five expressions, only one evaluates to true. Which one is it?\n(A) True\n(B) True\n(C) False\n(D) False\n(E) False",
        ):
            self.assertEqual(OS1().answer(q, baseline=" floor \n").answer, " floor \n")
        self.assertEqual(
            OS1().answer("1+1", family="other", baseline="unchanged").answer, "unchanged"
        )
        with self.assertRaises(NeedsBaseline):
            OS1().answer("What happened?")

    def test_model_path(self):
        model = Mock(return_value=Reply(" answer\n", "small", 10, 8, 4))
        result = OS1(model).answer("Explain a receipt")
        model.assert_called_once_with([{"role": "user", "content": "Explain a receipt"}])
        self.assertEqual(result.receipt["adapter_calls"], 1)
        self.assertEqual(result.receipt["decision"], "fallback")
        self.assertEqual(result.answer, " answer\n")
        self.assertEqual(result.receipt["reasoning_tokens"], 4)
        self.assertNotIn("Explain", json.dumps(result.receipt))
        self.assertEqual(PROMPT, (Path(__file__).resolve().parents[1] / "OS1.txt").read_text())

    def test_fallback_preserves_the_host_request(self):
        question = "  Explain this receipt.\n"
        original = [
            {"role": "system", "content": "Reply with one sentence."},
            {"role": "user", "content": question},
        ]
        downstream = Mock(return_value="  Accepted.\n")

        def host(messages):
            return downstream(original[:1] + messages)

        result = OS1(host).answer(question)
        downstream.assert_called_once_with(original)
        self.assertEqual(result.answer, "  Accepted.\n")

    def test_prompt_is_opt_in_and_never_used_on_baseline_or_local_solve(self):
        model = Mock(return_value="model answer")
        engine = OS1(model, include_os1_prompt=True)
        self.assertEqual(
            engine.answer("What happened?", baseline="exact existing text").answer,
            "exact existing text",
        )
        self.assertEqual(engine.answer("What is 7 * 8?").answer, "56")
        model.assert_not_called()
        engine.answer("What happened?")
        model.assert_called_once_with(
            [
                {"role": "system", "content": PROMPT},
                {"role": "user", "content": "What happened?"},
            ]
        )
        with self.assertRaises(TypeError):
            OS1(model, include_os1_prompt="false")

    def test_intent_gate_and_reset(self):
        model = Mock(return_value="other")
        classifier = Mock(return_value="ship\n")
        session = OS1(model, intent_provider=classifier).intent_session(
            estimator=lambda x: ("ship", 0.99), labels=["ship", "cancel"]
        )
        results = [session.step(str(k)) for k in range(6)]
        self.assertEqual([x.receipt["adapter_calls"] for x in results], [1, 1, 1, 1, 0, 0])
        self.assertEqual(results[4].receipt["reason"], "ADMITTED")
        self.assertEqual(results[5].receipt["reason"], "LOCKED_CARRY")
        self.assertEqual(results[5].answer, "ship\n")
        self.assertEqual(results[5].receipt["donor_depth"], 4)
        self.assertEqual(classifier.call_count, 4)
        model.assert_not_called()
        session.reset()
        self.assertEqual(session.step("new case").receipt["depth"], 1)
        self.assertEqual(classifier.call_count, 5)

    def test_fail_closed(self):
        for top, confidence, prior in [
            ("ship", 0.974, "ship"),
            ("cancel", 1.0, "ship"),
            ("ship", 1.0, "ship."),
            ("ship", 1.0, "cancel"),
        ]:
            case = OS1().intent_session(
                labels=["ship", "cancel"], estimator=lambda x: (top, confidence)
            )
            for row in ["ship", "ship", "ship", prior]:
                case.step("update", baseline=row)
            self.assertEqual(case.step("more", baseline="new answer").answer, "new answer")
        model = Mock(side_effect=[TimeoutError(), "ship"])
        session = OS1(model).intent_session()
        with self.assertRaises(TimeoutError):
            session.step("first")
        self.assertEqual(session.step("first").receipt["depth"], 1)

    def test_bundled_estimator(self):
        adapter = Mock(return_value="recover_password")
        session = OS1(adapter, include_os1_prompt=True).intent_session()
        self.assertEqual(len(session.labels), 47)
        for _ in range(5):
            last = session.step(
                "I forgot my password and need to reset my password because I cannot log in."
            )
        self.assertEqual(last.receipt["policy"], "CERTIFIED_DEPTH_STOP")
        self.assertEqual(adapter.call_count, 4)
        self.assertNotIn(PROMPT, adapter.call_args.args[0][0]["content"])

    def test_custom_estimator(self):
        esm = PrefixNB.fit([("ship", ["shipping now"]), ("cancel", ["cancel order"])])
        self.assertEqual(esm(["cancel"])[0], "cancel")
        with self.assertRaises(ValueError):
            OS1().intent_session(estimator=esm, labels=["a", "b"])

    def test_cli_stream(self):
        msgs = [
            dict(task="abcd", session="case", turn="shipping", baseline="status"),
            dict(task="abcd", session="other", turn="hello", baseline="manage"),
            dict(task="reset", session="case"),
            dict(question="3*8"),
        ]
        p = subprocess.run(
            [sys.executable, "-m", "os1_runtime", "stream"],
            input="".join(json.dumps(x) + "\n" for x in msgs),
            text=True,
            capture_output=True,
            check=True,
        )
        a, b, c, d = map(json.loads, p.stdout.splitlines())
        self.assertEqual(
            (a["receipt"]["depth"], b["receipt"]["depth"], c, d["answer"]),
            (1, 1, {"reset": True}, "24"),
        )


if __name__ == "__main__":
    unittest.main()
