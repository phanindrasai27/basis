"""A grid of prose is another claim. These tests are what stops this one being one.

The sibling-backed tests skip when the checkouts are absent, which is right locally and was, for a
day, how the CI job stayed red without anyone seeing it: the local suite was green because it skipped
what the job ran, and the job was red because it never gave the grid a basis checkout. A skip is the
right answer for a machine that has no neighbours and the wrong answer for a job that promised them,
so the job checks the failure direction itself (`the same run goes red when the basis checkout is
removed`) and the test below pins the rule it depends on.

Every state has to be earned: a met cell by a command that passes or a quote that exists, a
claimed cell by a quote that exists, a missing cell by a reason. A checkout that is absent is
incomplete, which is exit 3 and never green.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FAMILY = Path(os.environ.get("BASIS_FAMILY") or ROOT.parent)
SIBLINGS = ("precedent", "trueline", "undone", "two-answers", "evidence", "github-talker")


def missing_siblings():
    """The checkouts the grid reads beside this repository, by name."""
    return [name for name in SIBLINGS if not (FAMILY / name).is_dir()]
sys.path.insert(0, str(ROOT))

from basis import principles  # noqa: E402

PRINCIPLES = {"P1": "a claim states its limits", "P2": "read the failures before you measure"}


def grid(rows, principles_=None):
    return {"format": "principles/1",
            "principles": principles_ or PRINCIPLES,
            "rows": rows}


def write(directory, data):
    path = Path(directory) / "principles.json"
    path.write_text(json.dumps(data))
    return path


def row(name, cells):
    return {"id": name, "label": name, "cells": cells}


def repo_with(directory, name, files):
    root = Path(directory) / name
    root.mkdir(parents=True, exist_ok=True)
    for filename, text in files.items():
        (root / filename).write_text(text)
    return root


def registry_with(directory, name, commands):
    """The repo's claims/commands.json, which is the only place a met cell's id can resolve."""
    root = Path(directory) / name
    (root / "claims").mkdir(parents=True, exist_ok=True)
    (root / "claims" / "commands.json").write_text(
        json.dumps({"format": "commands/1", "tool": name, "commands": commands}))
    return root


class Validation(unittest.TestCase):

    def test_a_cell_with_an_unknown_status_is_a_problem(self):
        g = principles.Grid(write(tempfile.mkdtemp(), grid([row("x", {"P1": {"status": "sort-of"},
                                                                     "P2": {"status": "missing", "why": "w"}})])))
        self.assertTrue(any("is not a status" in p for p in g.validate()))

    def test_a_row_missing_a_principle_is_a_problem(self):
        g = principles.Grid(write(tempfile.mkdtemp(), grid([row("x", {"P1": {"status": "missing", "why": "w"}})])))
        self.assertTrue(any("has no cell for P2" in p for p in g.validate()))

    def test_a_cell_for_a_principle_that_does_not_exist_is_a_problem(self):
        g = principles.Grid(write(tempfile.mkdtemp(), grid([row("x", {"P1": {"status": "missing", "why": "w"},
                                                                     "P2": {"status": "missing", "why": "w"},
                                                                     "P9": {"status": "missing", "why": "w"}})])))
        self.assertTrue(any("unknown principle P9" in p for p in g.validate()))


class Evidence(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def run_grid(self, rows):
        path = write(self.tmp.name, grid(rows))
        return principles.run(self.root, path=path)

    def test_a_met_cell_whose_command_passes_holds(self):
        repo_with(self.tmp.name, "r", {"ok.py": "print('fine')\n"})
        registry_with(self.tmp.name, "r", {"ok": {"argv": [sys.executable, "ok.py"], "exit": 0}})
        g, results, unverifiable, problems, failed, state, stale = self.run_grid([
            row("x", {"P1": {"status": "met", "repo": "r", "command": "r.ok"},
                      "P2": {"status": "missing", "why": "not built", "repo": "r", "absent": ["not-here"]}})])
        self.assertEqual(state, "holds", results)

    def test_a_met_cell_whose_command_fails_refutes_the_grid(self):
        repo_with(self.tmp.name, "r", {"bad.py": "raise SystemExit(4)\n"})
        registry_with(self.tmp.name, "r", {"bad": {"argv": [sys.executable, "bad.py"], "exit": 0}})
        g, results, unverifiable, problems, failed, state, stale = self.run_grid([
            row("x", {"P1": {"status": "met", "repo": "r", "command": "r.bad"},
                      "P2": {"status": "missing", "why": "not built", "repo": "r", "absent": ["not-here"]}})])
        self.assertEqual(state, "refuted")
        self.assertTrue(any("exits 4" in str(r[4]) for r in failed))

    def test_a_command_that_runs_but_does_not_say_the_thing_refutes_the_grid(self):
        repo_with(self.tmp.name, "r", {"ok.py": "print('fine')\n"})
        registry_with(self.tmp.name, "r", {"ok": {"argv": [sys.executable, "ok.py"], "exit": 0,
                                                "contains": "regressed"}})
        g, results, unverifiable, problems, failed, state, stale = self.run_grid([
            row("x", {"P1": {"status": "met", "repo": "r", "command": "r.ok"},
                      "P2": {"status": "missing", "why": "not built", "repo": "r", "absent": ["not-here"]}})])
        self.assertEqual(state, "refuted")

    def test_a_met_cell_whose_quote_is_absent_refutes_the_grid(self):
        repo_with(self.tmp.name, "r", {"doc.md": "the page says something else\n"})
        g, results, unverifiable, problems, failed, state, stale = self.run_grid([
            row("x", {"P1": {"status": "met", "repo": "r", "source": "doc.md", "quote": "a claim states its limits"},
                      "P2": {"status": "missing", "why": "not built", "repo": "r", "absent": ["not-here"]}})])
        self.assertEqual(state, "refuted")
        self.assertTrue(any("quote is not in" in str(r[4]) for r in failed))

    def test_a_quote_that_wraps_across_lines_still_counts(self):
        # The quote is still read, and finding it is no longer enough to make the cell met: a
        # sentence that exists is a claimed cell, so the grid is incomplete rather than green.
        repo_with(self.tmp.name, "r", {"doc.md": "a claim states\nits limits\n"})
        g, results, unverifiable, problems, failed, state, stale = self.run_grid([
            row("x", {"P1": {"status": "met", "repo": "r", "source": "doc.md", "quote": "a claim states its limits"},
                      "P2": {"status": "missing", "why": "not built", "repo": "r", "absent": ["not-here"]}})])
        self.assertEqual(state, "incomplete", results)
        self.assertFalse(failed)
        self.assertTrue(any("counted claimed" in str(r[4]) for r in results))

    def test_a_claimed_cell_needs_its_quote_to_exist_too(self):
        repo_with(self.tmp.name, "r", {"doc.md": "nothing like it\n"})
        g, results, unverifiable, problems, failed, state, stale = self.run_grid([
            row("x", {"P1": {"status": "claimed", "repo": "r", "source": "doc.md", "quote": "we measure it",
                             "why_unmeasured": "nothing runs"},
                      "P2": {"status": "missing", "why": "not built", "repo": "r", "absent": ["not-here"]}})])
        self.assertEqual(state, "refuted")

    def test_a_missing_cell_must_say_what_is_missing(self):
        g, results, unverifiable, problems, failed, state, stale = self.run_grid([
            row("x", {"P1": {"status": "missing"}, "P2": {"status": "missing", "why": "not built", "repo": "r", "absent": ["not-here"]}})])
        self.assertEqual(state, "refuted")

    def test_an_absent_checkout_is_incomplete_not_green(self):
        g, results, unverifiable, problems, failed, state, stale = self.run_grid([
            row("x", {"P1": {"status": "met", "repo": "nowhere", "command": "true"},
                      "P2": {"status": "missing", "why": "not built", "repo": "r", "absent": ["not-here"]}})])
        self.assertEqual(state, "incomplete")
        self.assertFalse(failed)


class TheShippedGrid(unittest.TestCase):
    """The grid read against its neighbours, which a bare checkout of this repository does not have.

    In CI the sibling job checks them out and runs this; here the tests skip and say which are
    missing, because a test that needs a directory nobody promised it would have fails for the
    wrong reason - and a red build that means "no neighbours" is a red build nobody reads.
    """

    def setUp(self):
        missing = missing_siblings()
        if missing:
            self.skipTest(f"needs sibling checkouts that are not here: {', '.join(missing)}")

    def test_the_grid_in_this_repository_is_incomplete_rather_than_green(self):
        # The shipped grid carries cells that rest on a quote and nothing else. They are counted
        # as claimed, so the run is incomplete: exit 3, never green, and never red either.
        path = ROOT / "docs" / "principles.json"
        family_root = FAMILY
        g, results, unverifiable, problems, failed, state, stale = principles.run(family_root, path=path)
        self.assertEqual(problems, [])
        self.assertEqual([(r[0], r[1], r[4]) for r in failed], [])
        self.assertEqual(state, "incomplete")

    def test_the_rendered_page_is_what_the_data_file_produces(self):
        g = principles.Grid(ROOT / "docs" / "principles.json")
        self.assertEqual((ROOT / "docs" / "principles.md").read_text(), g.render())

    def test_the_command_exits_three_while_cells_are_claimed(self):
        result = subprocess.run([sys.executable, "-m", "basis.cli", "principles",
                                 "--family-root", str(FAMILY)],
                                cwd=str(ROOT), capture_output=True, text=True)
        self.assertEqual(result.returncode, 3, result.stdout[-2000:] + result.stderr[-2000:])
        self.assertIn("incomplete", result.stdout)


class TheJobsOwnRule(unittest.TestCase):
    """A cell whose repo is `basis` resolves inside the family root, so the job must put it there."""

    def test_a_basis_cell_is_unverifiable_when_the_family_root_has_no_basis(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = write(directory, grid([
                row("x", {"P1": {"status": "met", "repo": "basis", "command": "basis.ok"},
                          "P2": {"status": "missing", "why": "not built", "repo": "basis",
                                 "absent": ["not-here"]}})]))

            g, results, unverifiable, problems, failed, state, stale = principles.run(root, path=path)
            self.assertEqual(state, "incomplete")
            self.assertTrue(any("no checkout of basis" in u for u in unverifiable))

            (root / "basis").mkdir()
            registry_with(root, "basis", {"ok": {"argv": [sys.executable, "ok.py"], "exit": 0}})
            (root / "basis" / "ok.py").write_text("print('fine')\n")
            g, results, unverifiable, problems, failed, state, stale = principles.run(root, path=path)
            self.assertEqual(state, "holds")


if __name__ == "__main__":
    unittest.main()


class Rendered(unittest.TestCase):
    """The page is the data file or it is wrong, and this needs no neighbour to check."""

    def test_the_rendered_page_is_what_the_data_file_produces(self):
        g = principles.Grid(ROOT / "docs" / "principles.json")
        self.assertEqual((ROOT / "docs" / "principles.md").read_text(), g.render())


class Freshness(unittest.TestCase):
    """A missing cell must be able to go out of date, or the grid can only flatter the work."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def run_grid(self, rows):
        path = write(self.tmp.name, grid(rows))
        return principles.run(self.root, path=path)

    def test_a_missing_cell_without_a_predicted_path_is_a_problem(self):
        path = write(self.tmp.name, grid([row("x", {"P1": {"status": "missing", "why": "w"},
                                                   "P2": {"status": "missing", "why": "w",
                                                          "absent": ["p"]}})]))
        g = principles.Grid(path)
        self.assertTrue(any("must name the paths" in p for p in g.validate()))

    def test_a_predicted_path_appearing_makes_the_cell_stale(self):
        repo_with(self.tmp.name, "r", {"ok.py": "print('fine')\n"})
        registry_with(self.tmp.name, "r", {"ok": {"argv": [sys.executable, "ok.py"], "exit": 0}})
        rows = [row("x", {"P1": {"status": "met", "repo": "r", "command": "r.ok"},
                          "P2": {"status": "missing", "why": "not built", "repo": "r",
                                 "absent": ["optimize.md"]}})]
        g, results, unverifiable, problems, failed, state, stale = self.run_grid(rows)
        self.assertEqual(state, "holds", stale)  # nothing exists yet
        (self.root / "r" / "optimize.md").write_text("shipped\n")
        g, results, unverifiable, problems, failed, state, stale = self.run_grid(rows)
        self.assertEqual(state, "incomplete")
        self.assertTrue(any("optimize.md exists" in s for s in stale))
        self.assertFalse(failed)

    def test_the_shipped_grid_has_no_stale_cell(self):
        missing = missing_siblings()
        if missing:
            self.skipTest(f"needs sibling checkouts that are not here: {', '.join(missing)}")
        g, results, unverifiable, problems, failed, state, stale = principles.run(
            FAMILY, path=ROOT / "docs" / "principles.json")
        self.assertEqual(stale, [])
