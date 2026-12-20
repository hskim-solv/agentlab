"""Regression checks for the frozen queue example and its local verdicts."""

from copy import deepcopy
import os
import tempfile
import unittest
from unittest.mock import patch

from examples.queue_review import contract
from examples.queue_review.review import assess, evaluate, flow, review


class ReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original, cls.events = review()

    def setUp(self):
        self.runs = deepcopy(self.original)

    def test_visible_checks_can_miss_requirements(self):
        self.assertEqual([r["visible_exit"] for r in self.runs], [0, 0])
        self.assertEqual([r["passed"] for r in self.runs], [4, 10])
        self.assertEqual([r["total"] for r in self.runs], [10, 10])
        self.assertEqual(
            [r["decision"] for r in self.runs], ["needs_revision", "ready_for_review"]
        )
        self.assertEqual(
            [e["kind"] for e in self.events],
            ["assessment", "request_revision", "assessment"],
        )
        self.assertEqual(self.events[1]["actor"], "automated_check")
        self.assertEqual(self.events[1]["origin"], contract.SOURCE_HASH["first"])
        self.assertEqual(
            self.events[1]["reason"],
            ["first-wins", "blank", "trim", "cap-after-filter", "negative", "combined"],
        )
        self.assertEqual(flow(self.runs[:1]), self.events[:2])
        self.assertEqual(self.events[2]["misses"], [])
        self.assertEqual(self.runs[0]["criteria_hash"], self.runs[1]["criteria_hash"])

    def test_wrong_sequence(self):
        with self.assertRaisesRegex(ValueError, "order"):
            flow(self.runs[::-1])

    def test_wrong_protocol(self):
        self.runs[1]["criteria_hash"] = "changed"
        with self.assertRaisesRegex(ValueError, "criteria"):
            flow(self.runs)

    def test_changed_criteria(self):
        with patch.dict(contract._CRITERIA, {"rule": "different"}):
            with self.assertRaisesRegex(ValueError, "criteria"):
                evaluate("first")

    def test_source_drift(self):
        with patch.dict(contract.SOLUTIONS, {"first": contract.SOLUTIONS["revised"]}):
            with self.assertRaisesRegex(ValueError, "source"):
                evaluate("first")

    def test_wrong_patch_identity(self):
        self.runs[1]["file_hash"] = self.runs[0]["file_hash"]
        with self.assertRaisesRegex(ValueError, "patch"):
            flow(self.runs)

    def test_missing_case(self):
        self.runs[1]["outcomes"].pop()
        with self.assertRaisesRegex(ValueError, "coverage"):
            flow(self.runs)

    def test_fake_pass(self):
        self.runs[0]["outcomes"][1]["passed"] = True
        with self.assertRaisesRegex(ValueError, "verdict"):
            flow(self.runs)

    def test_wrong_count(self):
        self.runs[0]["passed"] += 1
        with self.assertRaisesRegex(ValueError, "counts"):
            flow(self.runs)

    def test_wrong_files(self):
        self.runs[1]["changed"].append("visible.py")
        with self.assertRaisesRegex(ValueError, "unapproved"):
            flow(self.runs)

    def test_unreported_failure(self):
        for field in ("agent_exit", "visible_exit"):
            with self.subTest(field=field):
                runs = deepcopy(self.runs)
                runs[1][field] = 1
                with self.assertRaisesRegex(ValueError, "shell"):
                    flow(runs)

    def test_wrong_decision(self):
        self.runs[0]["decision"] = "ready_for_review"
        with self.assertRaisesRegex(ValueError, "decision"):
            flow(self.runs)

    def test_mutation_with_correct_return(self):
        def fake(items, limit):
            items.clear()
            return ["b", "z", "a"]

        case = contract.criteria()["external"][0]
        actual = assess(fake, case)
        self.assertEqual(actual["got"], actual["expected"])
        self.assertFalse(actual["passed"])
        self.assertEqual(len(case["items"]), 3)

    def test_string_is_not_an_exception(self):
        case = next(c for c in contract.criteria()["external"] if c["id"] == "negative")
        self.assertFalse(assess(lambda items, limit: "ValueError", case)["passed"])

    def test_cleanup_after_interrupted_runner(self):
        original_dir = tempfile.gettempdir()
        with patch.dict(os.environ, {"GIT_DIR": "unused-fixture-directory"}):
            with patch(
                "examples.queue_review.review.run_experiment",
                side_effect=RuntimeError("interrupted"),
            ):
                with self.assertRaisesRegex(RuntimeError, "interrupted"):
                    evaluate("first")
            self.assertEqual(os.environ["GIT_DIR"], "unused-fixture-directory")
            self.assertEqual(tempfile.gettempdir(), original_dir)


if __name__ == "__main__":
    unittest.main()
