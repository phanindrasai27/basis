"""Reading two emitters' sets as one answer, which is what the chain needed and could not do.

precedent writes one set from its cases and a trueline emitter writes another from the gate. A
reader that takes one file at a time makes the person concatenate JSON by hand before the family
can answer, and a hand concatenation is where a duplicate id or a dropped `not_attempted` goes
unnoticed.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from basis.record import InvalidClaim, merge, read  # noqa: E402

BASE = dict(subject="s", verdict="supported", kind="measured", mode="gate",
            command="test.thing", basis="test.thing; exit 0", emitted_by="test",
            coverage={"n": 1, "of": 1, "unit": "thing"},
            cannot_see=["something"], falsifier="something else")


def claim(**kw):
    return {**BASE, "id": "x", "claim": "c", **kw}


class SeveralSets(unittest.TestCase):

    def write(self, name, claims, not_attempted=None):
        path = Path(self.dir) / name
        payload = {"format": "basis/2", "claims": claims}
        if not_attempted:
            payload["not_attempted"] = not_attempted
        path.write_text(json.dumps(payload), encoding="utf-8")
        return str(path)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = self.tmp.name

    def test_two_sets_read_as_one_answer(self):
        a = self.write("a.json", [claim(id="cases-pass", verdict="refuted",
                                        coverage={"n": 0, "of": 1, "unit": "cases"})])
        b = self.write("b.json", [claim(id="retrieval-regression", verdict="supported",
                                        coverage={"n": 46, "of": 46, "unit": "dev questions"})],
                       [{"check": "refusals-hold", "reason": "no out-of-evidence case"}])
        claims, not_attempted = merge([a, b])
        summary = read(claims, not_attempted)
        self.assertEqual(summary["claims"], 2)
        self.assertEqual(summary["state"], "refuted")
        self.assertEqual(summary["not_attempted"], ["refusals-hold"])

    def test_a_duplicate_id_is_refused_and_both_files_are_named(self):
        a = self.write("a.json", [claim(id="same")])
        b = self.write("b.json", [claim(id="same", verdict="refuted")])
        with self.assertRaisesRegex(InvalidClaim, "same"):
            merge([a, b])

    def test_one_file_still_reads_the_way_it_did(self):
        a = self.write("a.json", [claim(id="only")])
        claims, not_attempted = merge([a])
        self.assertEqual([c.id for c in claims], ["only"])
        self.assertEqual(not_attempted, [])

    def test_an_old_format_is_refused_through_merge_too(self):
        path = Path(self.dir) / "old.json"
        path.write_text(json.dumps({"format": "basis/1", "claims": [claim(id="old")]}),
                        encoding="utf-8")
        with self.assertRaisesRegex(InvalidClaim, "basis/1"):
            merge([str(path)])


if __name__ == "__main__":
    unittest.main()
