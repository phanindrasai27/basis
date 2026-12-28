"""The bridge reads the object, not the sentence.

`gate --json` carried the regressed ids and not the denominator they are a count of, so the text
emitter searched a sentence for "N of M dev questions regressed". The denominator is in the object
now, and these tests hold the two properties that matter: the claim's coverage comes from the
object's own numbers, and an object without a denominator is refused rather than read as a rate
over nothing.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from basis.emitters import from_trueline_json  # noqa: E402

GATE = {"failed": True, "dev_questions": 46, "regressed": ["q-1", "q-2"],
        "paired": {"C": {"regressed": 2, "recovered": 0, "p": 0.5, "alpha": 0.05}},
        "causes": {"near-duplicate dilution": 2}}


class TheJsonBridge(unittest.TestCase):

    def test_coverage_comes_from_the_object(self):
        claim = from_trueline_json(GATE, exit_code=1, subject="demo corpus")
        self.assertEqual(claim.coverage, {"n": 44, "of": 46, "unit": "dev questions"})
        self.assertEqual(claim.verdict, "refuted")
        self.assertIn("2 of 46", claim.claim)

    def test_a_clean_gate_is_supported(self):
        clean = dict(GATE, failed=False, regressed=[])
        claim = from_trueline_json(clean, exit_code=0)
        self.assertEqual(claim.verdict, "supported")
        self.assertEqual(claim.coverage, {"n": 46, "of": 46, "unit": "dev questions"})

    def test_an_object_with_no_denominator_is_refused(self):
        # The first rule of the record: a claim over nothing cannot be supported, and a count
        # with no denominator cannot say what it is a count of.
        without = {k: v for k, v in GATE.items() if k != "dev_questions"}
        with self.assertRaisesRegex(ValueError, "dev_questions"):
            from_trueline_json(without, exit_code=1)
        with self.assertRaisesRegex(ValueError, "dev_questions"):
            from_trueline_json(dict(GATE, dev_questions=0), exit_code=1)

    def test_the_pair_is_recorded(self):
        claim = from_trueline_json(GATE, exit_code=1)
        self.assertEqual(claim.evidence["paired_p"], 0.5)
        self.assertEqual(claim.evidence["causes"], {"near-duplicate dilution": 2})


if __name__ == "__main__":
    unittest.main()
