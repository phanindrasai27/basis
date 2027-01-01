import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from basis.record import Claim, InvalidClaim, read  # noqa: E402

BASE = dict(
    id="x", subject="s", claim="c", verdict="supported", kind="measured", mode="gate",
    basis="basis.test; exit 0", command="basis.test", emitted_by="test",
    coverage={"n": 1, "of": 1, "unit": "thing"},
    cannot_see=["something"], falsifier="something else",
)


class Rules(unittest.TestCase):
    def make(self, **kw):
        return Claim(**{**BASE, **kw}).validate()

    def test_a_normal_claim_passes(self):
        self.assertEqual(self.make().verdict, "supported")

    def test_a_rate_over_nothing_cannot_be_supported(self):
        with self.assertRaisesRegex(InvalidClaim, "0 of 0"):
            self.make(coverage={"n": 0, "of": 0, "unit": "questions"})

    def test_a_rate_over_nothing_can_be_unproven(self):
        self.assertEqual(self.make(verdict="unproven", coverage={"n": 0, "of": 0, "unit": "q"}).verdict,
                         "unproven")

    def test_measured_needs_a_command_and_an_exit_code(self):
        with self.assertRaisesRegex(InvalidClaim, "command id"):
            self.make(basis="I ran the tests and they passed", command="")

    def test_a_command_id_has_to_be_named_in_the_basis(self):
        with self.assertRaisesRegex(InvalidClaim, "drift"):
            self.make(command="other.tool")

    def test_a_claim_must_say_what_it_cannot_see(self):
        with self.assertRaisesRegex(InvalidClaim, "cannot see"):
            self.make(cannot_see=[])

    def test_a_claim_must_say_what_would_falsify_it(self):
        with self.assertRaisesRegex(InvalidClaim, "prove it false"):
            self.make(falsifier="  ")

    def test_more_passes_than_attempts_is_refused(self):
        with self.assertRaisesRegex(InvalidClaim, "not a coverage"):
            self.make(coverage={"n": 3, "of": 2, "unit": "x"})

    def test_a_set_with_a_refuted_claim_does_not_hold(self):
        s = read([self.make(), self.make(id="y", verdict="refuted")])
        self.assertFalse(s["holds"])
        self.assertEqual(s["exit"], 1)

    def test_a_set_of_only_artifacts_does_not_hold(self):
        s = read([self.make(kind="artifact", basis="a file on disk")])
        self.assertFalse(s["holds"])

    def test_a_gate_over_part_of_its_units_is_not_supported(self):
        with self.assertRaisesRegex(InvalidClaim, "gate over 2 of 3"):
            self.make(mode="gate", coverage={"n": 2, "of": 3, "unit": "kinds"})

    def test_the_same_numbers_are_fine_as_a_finding(self):
        c = self.make(mode="finding", coverage={"n": 2, "of": 3, "unit": "kinds"},
                      claim="the set covers two of three kinds")
        self.assertEqual(c.verdict, "supported")

    def test_a_partial_gate_is_unproven_and_makes_the_set_incomplete(self):
        s = read([self.make(), self.make(id="y", mode="gate", verdict="unproven",
                                         coverage={"n": 2, "of": 3, "unit": "kinds"})])
        self.assertEqual((s["state"], s["exit"], s["holds"]), ("incomplete", 3, False))

    def test_a_check_nobody_attempted_makes_the_set_incomplete(self):
        s = read([self.make()], [{"check": "refusals", "reason": "no such case"}])
        self.assertEqual((s["state"], s["exit"]), ("incomplete", 3))
        self.assertEqual(s["not_attempted"], ["refusals"])

    def test_a_refutation_outranks_an_incompleteness(self):
        s = read([self.make(verdict="refuted")], [{"check": "x", "reason": "y"}])
        self.assertEqual((s["state"], s["exit"]), ("refuted", 1))

    def test_a_full_gate_and_a_finding_hold(self):
        s = read([self.make(), self.make(id="y", mode="finding", coverage={"n": 2, "of": 9, "unit": "x"})])
        self.assertEqual((s["state"], s["exit"], s["holds"]), ("holds", 0, True))

    def test_why_incomplete_joins_when_something_was_measured(self):
        s = read([self.make()], [{"check": "refusal", "reason": "no case"}])
        self.assertEqual(s["why_incomplete"], ["refusal was not attempted"])
        self.assertEqual("; ".join(s["why_incomplete"]), "refusal was not attempted")

    def test_why_incomplete_joins_when_nothing_was_measured(self):
        s = read([self.make(kind="artifact", basis="a file on disk")])
        self.assertIn("no claim was measured here", s["why_incomplete"])
        self.assertEqual("; ".join(s["why_incomplete"]), "no claim was measured here")

    def test_why_incomplete_is_empty_when_the_set_holds(self):
        self.assertEqual(read([self.make()])["why_incomplete"], [])

    def test_a_basis_1_file_is_refused_with_the_migration(self):
        import json as _json, tempfile, os
        from basis.record import load
        path = os.path.join(tempfile.mkdtemp(), "claims.json")
        open(path, "w").write(_json.dumps({"format": "basis/1", "claims": [dict(BASE, id="x")]}))
        with self.assertRaisesRegex(InvalidClaim, "Add `mode`"):
            load(path)

    def test_a_set_round_trips_with_its_unattempted_checks(self):
        import tempfile, os
        from basis.record import dump, load
        path = os.path.join(tempfile.mkdtemp(), "claims.json")
        dump([self.make()], path, [{"check": "refusals", "reason": "no case"}])
        claims, skipped = load(path)
        self.assertEqual((len(claims), skipped[0]["check"]), (1, "refusals"))

    def test_the_blind_spots_are_carried_into_the_answer(self):
        s = read([self.make(cannot_see=["answer quality"]), self.make(id="y", cannot_see=["scale"])])
        self.assertEqual(s["cannot_see"], ["answer quality", "scale"])


if __name__ == "__main__":
    unittest.main()


class Declared(unittest.TestCase):
    """A partial quote is a smaller claim only when the chunk says so."""

    def setUp(self):
        import tempfile
        from pathlib import Path
        self.dir = tempfile.mkdtemp()
        self.path = Path(self.dir) / "a.md"
        self.path.write_text("one\ntwo\n" + "x" * 60 + "\n", encoding="utf-8")

    def chunk(self, **kw):
        return {"id": "a.md#0", "filePath": "a.md", "startLine": 3, "endLine": 3,
                "content": "x" * 30, **kw}

    def run_check(self, allow, **kw):
        from basis.instruments.citation import fidelity
        return fidelity(self.dir, {"chunks": [self.chunk(**kw)]}, allow_declared=allow)

    def test_a_silent_partial_quote_is_wrong(self):
        self.assertEqual(self.run_check(False)["exact"], 0)

    def test_declaring_it_does_not_help_when_declarations_are_not_accepted(self):
        self.assertEqual(self.run_check(False, truncated=True)["prefix"], 1)

    def test_a_declared_partial_quote_is_counted_separately(self):
        res = self.run_check(True, truncated=True)
        self.assertEqual((res["exact"], res["declared"], res["prefix"]), (0, 1, 0))

    def test_a_declared_range_that_matches_is_exact(self):
        # A chunk that names the characters it holds is claiming that slice of the line, so a
        # content equal to the slice is the pointer matching the quote, which is what this
        # instrument measures. It read as `declared` until 28 December 2026, when a chunker that
        # split an over-cap line into windows was counted as pointing elsewhere for telling the
        # truth about which characters it held.
        res = self.run_check(True, charStart=0, charEnd=30)
        self.assertEqual((res["exact"], res["declared"]), (1, 0))

    def test_a_declared_range_that_quotes_less_than_it_names_is_declared(self):
        res = self.run_check(True, charStart=0, charEnd=60, content="x" * 30)
        self.assertEqual((res["exact"], res["declared"], res["other"]), (0, 1, 0))

    def test_an_exact_quote_is_exact_either_way(self):
        c = self.chunk(content="x" * 60)
        from basis.instruments.citation import fidelity
        self.assertEqual(fidelity(self.dir, {"chunks": [c]}, allow_declared=True)["exact"], 1)


class AccidentalGreen(unittest.TestCase):
    """The two paths a coverage claim goes green through without covering anything."""

    def completeness(self, measured, defined, defined_by="precedent/case.py CLASSES"):
        from basis.units import completeness
        return completeness(
            "case-classes", "the case set", measured, defined, defined_by, unit="case kinds",
            basis="the case files, read at emit time", cannot_see=["x"], falsifier="y",
            emitted_by="test")

    def test_the_denominator_is_the_definition_not_the_sample(self):
        c = self.completeness(["in-evidence", "out-of-evidence"],
                              ["in-evidence", "out-of-evidence", "near-miss"])
        self.assertEqual((c.coverage["n"], c.coverage["of"]), (2, 3))
        self.assertEqual(c.verdict, "unproven")
        self.assertIn("near-miss", c.claim)

    def test_a_sample_that_supplies_its_own_denominator_is_refused(self):
        with self.assertRaisesRegex(ValueError, "where the full list"):
            self.completeness(["a", "b"], ["a", "b"], defined_by="  ")

    def test_an_empty_definition_is_refused(self):
        with self.assertRaisesRegex(ValueError, "vacuous"):
            self.completeness([], [])

    def test_a_label_that_is_not_a_unit_is_refused(self):
        with self.assertRaisesRegex(ValueError, "not in the definition"):
            self.completeness(["in-evidence", "near-miss", "typo"], ["in-evidence", "near-miss"])

    def test_a_duplicated_unit_is_refused(self):
        with self.assertRaisesRegex(ValueError, "more than once"):
            self.completeness(["a"], ["a", "b", "b"])

    def test_repeats_in_the_measurement_dedupe_and_say_so(self):
        c = self.completeness(["in-evidence", "in-evidence"],
                              ["in-evidence", "out-of-evidence", "near-miss"])
        self.assertEqual((c.coverage["n"], c.coverage["of"]), (1, 3))
        self.assertEqual(c.evidence["deduped"], ["in-evidence"])
        self.assertEqual(c.evidence["measured_raw"], 2)

    def test_repeats_in_the_definition_are_refused(self):
        with self.assertRaisesRegex(ValueError, "inflates the denominator"):
            self.completeness(["a"], ["a", "a", "b"])

    def test_a_fourth_kind_turns_the_old_three_of_three_red(self):
        three = ["in-evidence", "out-of-evidence", "near-miss"]
        self.assertEqual(self.completeness(three, three).verdict, "supported")
        four = three + ["answered-unanswerable"]
        self.assertEqual(self.completeness(three, four).verdict, "unproven")

    def gate(self, units):
        from basis.units import gate
        return gate("cases-pass", "the case set", units, "cases",
                    basis="precedent.check; exit 0", command="precedent.check",
                    cannot_see=["x"], falsifier="y", emitted_by="test")

    def test_a_unit_counted_without_evidence_is_refused(self):
        with self.assertRaisesRegex(ValueError, "without evidence"):
            self.gate([{"id": "c1", "passed": True, "evidence": " "}])

    def test_a_skipped_unit_is_not_a_unit(self):
        with self.assertRaisesRegex(ValueError, "skipped"):
            self.gate([{"id": "c1", "passed": True, "evidence": "fact 2/2"},
                       {"id": "c2", "passed": None, "evidence": "trap skipped"}])

    def test_a_gate_over_no_units_is_refused(self):
        with self.assertRaisesRegex(ValueError, "not_attempted"):
            self.gate([])

    def test_the_gate_counts_from_its_units(self):
        c = self.gate([{"id": "c1", "passed": True, "evidence": "fact 2/2"},
                       {"id": "c2", "passed": False, "evidence": "fact 0/2"}])
        self.assertEqual((c.coverage["n"], c.coverage["of"], c.verdict), (1, 2, "refuted"))
