"""The contract check has to be able to fail, or it is a green tick and nothing more.

Each test below builds a family of two repositories in a temporary directory and moves one thing
at a time: a repository with no claim set, a claim naming a command id that is not in the
registry, a claim naming nothing at all, and a claim whose command does not do what the registry
says. The check is allowed to pass only in the last test, where every claim has a command behind
it, and the reason it refuses is asserted, not just the exit code: a check that fails for the
wrong reason is as wrong as one that passes.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from basis import contract  # noqa: E402

MANIFEST = {"format": "family/1", "tools": [{"tool": "alpha", "tests": ["true"]},
                                           {"tool": "beta", "tests": ["true"]}]}


def claim(id="c1", command="alpha.ok", basis="alpha.ok: python3 -c pass; exit 0"):
    return {
        "id": id, "subject": "a thing", "claim": "the thing holds", "verdict": "supported",
        "kind": "measured", "mode": "gate", "basis": basis, "emitted_by": "alpha/claims/basis.json",
        "coverage": {"n": 1, "of": 1, "unit": "runs"},
        "cannot_see": ["what it does not look at"], "falsifier": "the thing not holding",
        "command": command,
    }


def write(root, tool, claims=None, commands=None):
    d = Path(root) / tool / "claims"
    d.mkdir(parents=True, exist_ok=True)
    if commands is not None:
        (d / "commands.json").write_text(json.dumps(
            {"format": "commands/1", "tool": tool, "commands": commands}))
    if claims is not None:
        (d / "basis.json").write_text(json.dumps({"format": "basis/2", "claims": claims}))


GOOD = {"ok": {"argv": [sys.executable, "-c", "print('1 of 1 runs')"], "exit": 0}}
BROKEN = {"ok": {"argv": [sys.executable, "-c", "print('1 of 1 runs')"], "exit": 3}}


class TheCheckCanFail(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_repository_with_no_claim_set_is_counted(self):
        write(self.root, "alpha", [claim()], GOOD)
        summary = contract.check(self.root, MANIFEST)
        self.assertEqual(summary["exit"], 1)
        self.assertEqual(summary["unrecorded"], ["beta"])
        self.assertIn("publish no claim set", contract.sentence(summary))
        self.assertEqual(summary["publishing"], 1)
        self.assertEqual(summary["backed"], 1)

    def test_a_claim_naming_an_id_the_registry_does_not_hold_is_refused(self):
        write(self.root, "alpha", [claim()], GOOD)
        write(self.root, "beta", [claim(id="b1", command="beta.nothere",
                                        basis="beta.nothere: exit 0")],
              {"other": {"argv": [sys.executable, "-c", "pass"], "exit": 0}})
        summary = contract.check(self.root, MANIFEST)
        self.assertEqual(summary["exit"], 1)
        self.assertEqual([u["id"] for u in summary["unbacked"]], ["b1"])
        self.assertIn("not in beta/claims/commands.json", summary["unbacked"][0]["why"])

    def test_a_claim_with_no_command_at_all_is_refused(self):
        write(self.root, "alpha", [claim()], GOOD)
        sentence = claim(id="b1", command="")
        sentence["kind"] = "artifact"
        sentence["basis"] = "read off the case files at emit time"
        write(self.root, "beta", [sentence], GOOD)
        summary = contract.check(self.root, MANIFEST)
        self.assertEqual(summary["exit"], 1)
        self.assertIn("names no command id", summary["unbacked"][0]["why"])
        self.assertEqual(summary["backed"], 1)

    def test_a_claim_whose_basis_does_not_name_the_id_is_refused(self):
        write(self.root, "alpha", [claim()], GOOD)
        drifted = claim(id="b1", command="beta.ok", basis="we checked it by hand; exit 0")
        write(self.root, "beta", [drifted], GOOD)
        summary = contract.check(self.root, MANIFEST)
        self.assertEqual(summary["exit"], 1)
        self.assertEqual(summary["refused"], ["beta"])
        self.assertIn("does not name the command id 'beta.ok'", summary["unbacked"][0]["why"])

    def test_running_finds_a_command_that_does_not_do_what_the_registry_says(self):
        write(self.root, "alpha", [claim()], GOOD)
        write(self.root, "beta", [claim(id="b1", command="beta.ok",
                                        basis="beta.ok: exit 3")], BROKEN)
        resolved = contract.check(self.root, MANIFEST)
        self.assertEqual(resolved["exit"], 0, "resolving alone cannot see a command that lies")
        executed = contract.check(self.root, MANIFEST, run=True)
        self.assertEqual(executed["exit"], 1)
        self.assertIn("the registry says exit 3", executed["unbacked"][0]["why"])

    def test_every_claim_backed_holds(self):
        write(self.root, "alpha", [claim()], GOOD)
        write(self.root, "beta", [claim(id="b1", command="beta.ok", basis="beta.ok: exit 0")], GOOD)
        summary = contract.check(self.root, MANIFEST, run=True)
        self.assertEqual(summary["exit"], 0)
        self.assertEqual(summary["state"], "holds")
        self.assertEqual(summary["claims"], 2)
        self.assertEqual(summary["backed"], 2)
        self.assertIn("the contract holds", contract.sentence(summary))



class TheRecordIsComparedWithTheRun(unittest.TestCase):
    """A record that disagrees with its own tool has to go red, or the contract is a filing cabinet.

    This is the reviewer's experiment as a test: state a number the tool does not print and the
    executed check refuses it, naming both numbers.
    """

    def test_a_record_that_states_a_number_the_tool_does_not_print_is_refused(self):
        with tempfile.TemporaryDirectory() as root:
            write(root, "alpha", [claim()], GOOD)
            six = claim(id="b1", command="beta.ok", basis="beta.ok: exit 0")
            six["coverage"] = {"n": 6, "of": 6, "unit": "chunks"}
            write(root, "beta", [six],
                  {"ok": {"argv": [sys.executable, "-c", "print('6 of 6 chunks')"], "exit": 0}})
            manifest = {"format": "family/1", "tools": [{"tool": "alpha"}, {"tool": "beta"}]}
            honest = contract.check(root, manifest, run=True)
            self.assertEqual([u["id"] for u in honest["unbacked"]], [], contract.sentence(honest))
            path = Path(root) / "beta" / "claims" / "basis.json"
            doc = json.loads(path.read_text())
            doc["claims"][0]["coverage"] = {"n": 7, "of": 7, "unit": "chunks"}
            path.write_text(json.dumps(doc))
            edited = contract.check(root, manifest, run=True)
            self.assertEqual(edited["exit"], 1)
            self.assertIn("the record says 7 of 7 chunks", edited["unbacked"][0]["why"])
            self.assertIn("6 of 6", edited["unbacked"][0]["why"])


class TheCheckIsSoundAboutNumbers(unittest.TestCase):
    """The four ways a number check can be wrong, each one demonstrated.

    These are the reviewer's findings as tests. A denominator is not a numerator, a substring is
    not a pair, an empty claim set is not a claim set, and an unproven claim is not a backed one.
    """

    def _run(self, root, manifest, beta_claims, beta_commands, alpha_claims=None):
        write(root, "alpha", alpha_claims or [claim()], GOOD)
        write(root, "beta", beta_claims, beta_commands)
        return contract.check(root, manifest, run=True)

    def test_a_denominator_is_not_a_numerator(self):
        # "5 of 6 chunks" carries "6 chunks", and a gate that failed must not pass on that.
        with tempfile.TemporaryDirectory() as root:
            six = claim(id="b1", command="beta.ok", basis="beta.ok: exit 0")
            six["coverage"] = {"n": 6, "of": 6, "unit": "chunks"}
            manifest = {"format": "family/1", "tools": [{"tool": "alpha"}, {"tool": "beta"}]}
            summary = self._run(root, manifest, [six],
                                {"ok": {"argv": [sys.executable, "-c",
                                                 "print('5 of 6 chunks quote the range they name')"],
                                        "exit": 0}})
            self.assertEqual(summary["exit"], 1, contract.sentence(summary))
            self.assertIn("the record says 6 of 6 chunks", summary["unbacked"][0]["why"])

    def test_a_substring_of_a_rate_is_not_the_pair(self):
        with tempfile.TemporaryDirectory() as root:
            rate = claim(id="b1", command="beta.ok", basis="beta.ok: exit 0")
            rate["coverage"] = {"n": 107, "of": 107, "unit": "wrong answers"}
            manifest = {"format": "family/1", "tools": [{"tool": "alpha"}, {"tool": "beta"}]}
            # The registry's contains carries "107", a digit that is a substring of the rate the
            # tool prints and not the pair the claim states. The old branch accepted any digit.
            summary = self._run(root, manifest, [rate],
                                {"ok": {"argv": [sys.executable, "-c",
                                                 "print('wrong answers it rejected: 75/107')"],
                                        "exit": 0, "contains": "107"}})
            self.assertEqual(summary["exit"], 1, contract.sentence(summary))
            self.assertIn("does not carry it", summary["unbacked"][0]["why"])

    def test_an_empty_claim_set_is_not_a_claim_set(self):
        with tempfile.TemporaryDirectory() as root:
            write(root, "alpha", [claim()], GOOD)
            write(root, "beta", [], GOOD)
            manifest = {"format": "family/1", "tools": [{"tool": "alpha"}, {"tool": "beta"}]}
            summary = contract.check(root, manifest)
            self.assertEqual(summary["exit"], 1)
            self.assertEqual(summary["unrecorded"], ["beta"])

    def test_an_unproven_claim_is_named_and_not_counted_as_backed(self):
        with tempfile.TemporaryDirectory() as root:
            unproven = claim(id="b1", command="beta.ok", basis="beta.ok: exit 0")
            unproven["verdict"] = "unproven"
            unproven["coverage"] = {"n": 0, "of": 300, "unit": "cases"}
            manifest = {"format": "family/1", "tools": [{"tool": "alpha"}, {"tool": "beta"}]}
            summary = self._run(root, manifest, [unproven], GOOD)
            self.assertEqual(summary["exit"], 0, contract.sentence(summary))
            self.assertEqual(summary["backed"], 1)
            self.assertEqual([u["id"] for u in summary["unproven"]], ["b1"])

    def test_a_coverage_of_zero_of_zero_is_refused(self):
        with tempfile.TemporaryDirectory() as root:
            nothing = claim(id="b1", command="beta.ok", basis="beta.ok: exit 0")
            nothing["coverage"] = {"n": 0, "of": 0, "unit": "tests"}
            manifest = {"format": "family/1", "tools": [{"tool": "alpha"}, {"tool": "beta"}]}
            summary = self._run(root, manifest, [nothing],
                                {"ok": {"argv": [sys.executable, "-c", "print('Ran 0 tests')"],
                                        "exit": 0}})
            self.assertEqual(summary["exit"], 1)
            self.assertEqual(summary["refused"], ["beta"], contract.sentence(summary))
            self.assertIn("nothing was measured (0 of 0)", summary["unbacked"][0]["why"])



class ThePrintedLineIsReadForItsNumbers(unittest.TestCase):
    """`evidence.printed` names a line; the line has to carry the number, not just be there."""

    def test_a_bare_word_does_not_stand_in_for_a_suite(self):
        with tempfile.TemporaryDirectory() as root:
            one = claim(id="b1", command="beta.ok", basis="beta.ok: exit 0")
            one["coverage"] = {"n": 1, "of": 1, "unit": "suite run"}
            one["evidence"] = {"printed": "OK"}
            manifest = {"format": "family/1", "tools": [{"tool": "alpha"}, {"tool": "beta"}]}
            write(root, "alpha", [claim()], GOOD)
            write(root, "beta", [one],
                  {"ok": {"argv": [sys.executable, "-c", "print('Ran 0 tests / OK')"],
                          "exit": 0, "contains": "OK"}})
            summary = contract.check(root, manifest, run=True)
            self.assertEqual(summary["exit"], 1, contract.sentence(summary))
            self.assertIn("carries no number", summary["unbacked"][0]["why"])

    def test_a_printed_line_that_contradicts_the_record_is_refused(self):
        with tempfile.TemporaryDirectory() as root:
            one = claim(id="b1", command="beta.ok", basis="beta.ok: exit 0")
            one["coverage"] = {"n": 1, "of": 1, "unit": "record"}
            one["evidence"] = {"printed": "0 of 1 records"}
            manifest = {"format": "family/1", "tools": [{"tool": "alpha"}, {"tool": "beta"}]}
            write(root, "alpha", [claim()], GOOD)
            write(root, "beta", [one],
                  {"ok": {"argv": [sys.executable, "-c", "print('0 of 1 records refused')"],
                          "exit": 0}})
            summary = contract.check(root, manifest, run=True)
            self.assertEqual(summary["exit"], 1, contract.sentence(summary))
            self.assertIn("not 1 of 1", summary["unbacked"][0]["why"])

    def test_a_printed_line_that_carries_the_pair_passes(self):
        with tempfile.TemporaryDirectory() as root:
            six = claim(id="b1", command="beta.ok", basis="beta.ok: exit 0")
            six["coverage"] = {"n": 6, "of": 6, "unit": "chunks"}
            six["evidence"] = {"printed": "0 of 6 chunks"}
            manifest = {"format": "family/1", "tools": [{"tool": "alpha"}, {"tool": "beta"}]}
            write(root, "alpha", [claim()], GOOD)
            write(root, "beta", [six],
                  {"ok": {"argv": [sys.executable, "-c",
                                   "print('0 of 6 chunks quote less than the range they name')"],
                          "exit": 0}})
            summary = contract.check(root, manifest, run=True)
            self.assertEqual(summary["exit"], 0, contract.sentence(summary))


class TheGateReadsItsNumerator(unittest.TestCase):
    """A gate over 6 units is not passed by a line that reports 5 failures out of 6."""

    def test_a_line_reporting_failures_does_not_pass_a_gate(self):
        with tempfile.TemporaryDirectory() as root:
            six = claim(id="b1", command="beta.ok", basis="beta.ok: exit 0")
            six["coverage"] = {"n": 6, "of": 6, "unit": "chunks"}
            six["evidence"] = {"printed": "5 of 6 chunks"}
            manifest = {"format": "family/1", "tools": [{"tool": "alpha"}, {"tool": "beta"}]}
            write(root, "alpha", [claim()], GOOD)
            write(root, "beta", [six],
                  {"ok": {"argv": [sys.executable, "-c",
                                   "print('5 of 6 chunks quote less than the range they name')"],
                          "exit": 0}})
            summary = contract.check(root, manifest, run=True)
            self.assertEqual(summary["exit"], 1, contract.sentence(summary))
            self.assertIn("does not carry its coverage", summary["unbacked"][0]["why"])

    def test_a_single_run_may_name_a_line_with_a_bare_number(self):
        with tempfile.TemporaryDirectory() as root:
            one = claim(id="b1", command="beta.ok", basis="beta.ok: exit 0")
            one["coverage"] = {"n": 1, "of": 1, "unit": "suite run"}
            one["evidence"] = {"printed": "Ran 24 tests"}
            manifest = {"format": "family/1", "tools": [{"tool": "alpha"}, {"tool": "beta"}]}
            write(root, "alpha", [claim()], GOOD)
            write(root, "beta", [one],
                  {"ok": {"argv": [sys.executable, "-c", "print('Ran 24 tests')"], "exit": 0}})
            summary = contract.check(root, manifest, run=True)
            self.assertEqual(summary["exit"], 0, contract.sentence(summary))


if __name__ == "__main__":
    unittest.main()
