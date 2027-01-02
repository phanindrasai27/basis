"""A setup that fails is not a repository that fails its tests.

Two different people's work are at stake in those two sentences, and a tool that conflates them
sends a maintainer looking for a defect that is really a missing dependency on the runner.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from basis import family  # noqa: E402


class Setup(unittest.TestCase):
    def repo(self, name="demo"):
        root = Path(tempfile.mkdtemp())
        (root / name).mkdir()
        return root

    def test_a_failed_setup_is_not_a_failed_suite(self):
        root = self.repo()
        out = family.run_suite(root, {
            "tool": "demo",
            "setup": [sys.executable, "-c", "raise SystemExit(3)"],
            "tests": [sys.executable, "-c", "raise SystemExit(0)"],
        })
        self.assertEqual(out["state"], "setup failed")
        self.assertIsNone(out["exit"])
        self.assertEqual(out["setup"]["exit"], 3)

    def test_a_passed_setup_then_a_passed_suite(self):
        root = self.repo()
        out = family.run_suite(root, {
            "tool": "demo",
            "setup": [sys.executable, "-c", "print('prepared')"],
            "tests": [sys.executable, "-c", "print('OK')"],
        })
        self.assertEqual((out["state"], out["exit"]), ("passed", 0))
        self.assertEqual(out["setup"]["exit"], 0)

    def test_a_row_with_no_tests_has_to_say_why(self):
        root = self.repo()
        out = family.run_suite(root, {"tool": "demo", "tests": None, "tests_why": "needs a JDK"})
        self.assertEqual(out["state"], "not run")
        self.assertIn("JDK", out["last"])

    def test_a_manifest_row_cannot_be_silent_about_being_unchecked(self):
        path = Path(tempfile.mkdtemp()) / "family.json"
        path.write_text(json.dumps({"format": "family/1", "tools": [{"tool": "demo"}]}))
        with self.assertRaisesRegex(ValueError, "names no test command and no reason"):
            family.load_manifest(path)

    def test_a_setup_that_is_not_an_argv_is_refused(self):
        path = Path(tempfile.mkdtemp()) / "family.json"
        path.write_text(json.dumps({"format": "family/1", "tools": [
            {"tool": "demo", "setup": "npm ci", "tests": ["true"]}]}))
        with self.assertRaisesRegex(ValueError, "not an argv list"):
            family.load_manifest(path)

    def test_the_sentence_names_a_setup_failure(self):
        summary = {"state": "refuted", "grid": {"counts": {"met": 1, "claimed": 0, "missing": 0},
                                                "cells": 1},
                   "suites": [{"tool": "demo", "state": "setup failed", "exit": None, "last": ""},
                              {"tool": "other", "state": "passed", "exit": 0, "last": ""}]}
        line = family.sentence(summary)
        self.assertIn("setup", line)
        self.assertIn("demo", line)


class Declarations(unittest.TestCase):
    """Naming is not exercising.

    A claim set is read for the verdicts it records and never run, so an id a claim set names and
    no grid cell does is exactly as unexercised as an id nothing names. That distinction is the
    whole of this class: the check that reported zero orphans over a broken entry counted the two
    the same.
    """

    def family(self, commands, cells=(), claim_commands=()):
        root = Path(tempfile.mkdtemp())
        tool = root / "demo" / "claims"
        tool.mkdir(parents=True)
        (tool / "commands.json").write_text(json.dumps({
            "format": "commands/1", "tool": "demo", "commands": commands}))
        if claim_commands:
            (tool / "basis.json").write_text(json.dumps({"format": "basis/2", "claims": [
                {"id": f"c{i}", "subject": "s", "claim": "c", "verdict": "supported",
                 "kind": "measured", "mode": "gate", "command": command_id,
                 "basis": f"{command_id}; exit 0", "emitted_by": "test",
                 "coverage": {"n": 1, "of": 1, "unit": "thing"},
                 "cannot_see": ["something"], "falsifier": "something else"}
                for i, command_id in enumerate(claim_commands)]}))
        grid = root / "docs" / "principles.json"
        grid.parent.mkdir()
        grid.write_text(json.dumps({"principles": {"P1": "one"}, "rows": [
            {"id": "demo", "label": "demo", "cells": {
                "P1": dict({"status": "met", "repo": "demo"}, **({"command": c} if c else {}))}}
            for c in (cells or [None])]}))
        manifest = {"tools": [{"tool": "demo", "tests": ["true"]}]}
        return root, manifest, grid

    def passing(self):
        return {"passes": {"argv": [sys.executable, "-c", "print('all 3 of 3')"], "exit": 0}}

    def test_an_id_a_claim_set_names_and_no_cell_does_is_an_orphan(self):
        root, manifest, grid = self.family(self.passing(), claim_commands=["demo.passes"])
        self.assertEqual(family.orphan_declarations(root, manifest, grid), ["demo.passes"])

    def test_an_id_a_cell_names_is_not_an_orphan(self):
        root, manifest, grid = self.family(self.passing(), cells=["demo.passes"],
                                           claim_commands=["demo.passes"])
        self.assertEqual(family.orphan_declarations(root, manifest, grid), [])

    def test_the_family_runs_an_unclaimed_id_and_says_so(self):
        root, manifest, grid = self.family(self.passing(), claim_commands=["demo.passes"])
        out = family.exercise_declarations(root, manifest, grid)
        self.assertEqual(out["ran"], ["demo.passes"])
        self.assertEqual(out["unclaimed"], ["demo.passes"])
        self.assertEqual(out["failed"], [])

    def test_an_an_id_no_cell_names_that_exits_wrong_is_a_failure(self):
        root, manifest, grid = self.family(
            {"passes": {"argv": [sys.executable, "-c", "raise SystemExit(1)"], "exit": 0}})
        out = family.exercise_declarations(root, manifest, grid)
        self.assertEqual(out["unclaimed"], [])
        self.assertTrue(out["failed"])
        self.assertIn("exits 1", out["failed"][0])

    def test_an_id_naming_a_tool_the_family_does_not_hold_is_reported_not_run(self):
        """A registry that names another tool's id declares something this family cannot run.

        That is a fact about the run, not about the entry, so it is reported rather than failed:
        calling it a failure would blame a command that was never executed.
        """
        root, manifest, grid = self.family(self.passing())
        doc = json.loads((root / "demo" / "claims" / "commands.json").read_text())
        doc["tool"] = "ghost"
        (root / "demo" / "claims" / "commands.json").write_text(json.dumps(doc))
        out = family.exercise_declarations(root, manifest, grid)
        self.assertEqual(out["failed"], [])
        self.assertEqual(out["ran"], [])
        self.assertEqual(len(out["unrun"]), 1)
        self.assertIn("ghost.passes", out["unrun"][0])

    def test_a_declared_failure_makes_the_family_refuted(self):
        root, manifest, grid = self.family(
            {"passes": {"argv": [sys.executable, "-c", "raise SystemExit(1)"], "exit": 0}})
        declarations = family.exercise_declarations(root, manifest, grid)
        self.assertTrue(declarations["failed"])


if __name__ == "__main__":
    unittest.main()


class ClaimSets(unittest.TestCase):
    """A tool that ships a claim set makes statements about itself; the family answers with them."""

    def family(self, claims):
        root = Path(tempfile.mkdtemp())
        (root / "demo" / "claims").mkdir(parents=True)
        (root / "demo" / "claims" / "basis.json").write_text(json.dumps(
            {"format": "basis/2", "claims": claims}))
        return root, {"tools": [{"tool": "demo", "tests": ["true"]}]}

    def claim(self, **kw):
        base = dict(id="c1", subject="s", claim="c", verdict="supported", kind="artifact",
                    mode="finding", basis="an artifact", emitted_by="test",
                    coverage={"n": 1, "of": 1, "unit": "thing"},
                    cannot_see=["something"], falsifier="something else")
        base.update(kw)
        return base

    def test_an_unproven_claim_makes_the_set_incomplete_not_refuted(self):
        root, manifest = self.family([self.claim(verdict="unproven")])
        rows = family.claim_states(root, manifest)
        self.assertEqual(rows[0]["state"], "incomplete")

    def test_a_refuted_claim_makes_the_set_refuted(self):
        root, manifest = self.family([self.claim(verdict="refuted")])
        rows = family.claim_states(root, manifest)
        self.assertEqual(rows[0]["state"], "refuted")

    def test_a_supported_set_holds(self):
        root, manifest = self.family([self.claim(kind="measured", command="demo.test",
                                                 basis="demo.test; exit 0")])
        self.assertEqual(family.claim_states(root, manifest)[0]["state"], "holds")
