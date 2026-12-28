"""A grid of prose is another claim. These tests are what stops this one being one.

Every state has to be earned: a met cell by a command that passes or a quote that exists, a
claimed cell by a quote that exists, a missing cell by a reason. A checkout that is absent is
incomplete, which is exit 3 and never green.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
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
        g, results, unverifiable, problems, failed, state = self.run_grid([
            row("x", {"P1": {"status": "met", "repo": "r", "command": f"{sys.executable} ok.py"},
                      "P2": {"status": "missing", "why": "not built"}})])
        self.assertEqual(state, "holds", results)

    def test_a_met_cell_whose_command_fails_refutes_the_grid(self):
        repo_with(self.tmp.name, "r", {"bad.py": "raise SystemExit(4)\n"})
        g, results, unverifiable, problems, failed, state = self.run_grid([
            row("x", {"P1": {"status": "met", "repo": "r", "command": f"{sys.executable} bad.py"},
                      "P2": {"status": "missing", "why": "not built"}})])
        self.assertEqual(state, "refuted")
        self.assertTrue(any("exit 4, expected 0" in str(r[4]) for r in failed))

    def test_a_command_that_runs_but_does_not_say_the_thing_refutes_the_grid(self):
        repo_with(self.tmp.name, "r", {"ok.py": "print('fine')\n"})
        g, results, unverifiable, problems, failed, state = self.run_grid([
            row("x", {"P1": {"status": "met", "repo": "r", "command": f"{sys.executable} ok.py",
                             "expect_text": "regressed"},
                      "P2": {"status": "missing", "why": "not built"}})])
        self.assertEqual(state, "refuted")

    def test_a_met_cell_whose_quote_is_absent_refutes_the_grid(self):
        repo_with(self.tmp.name, "r", {"doc.md": "the page says something else\n"})
        g, results, unverifiable, problems, failed, state = self.run_grid([
            row("x", {"P1": {"status": "met", "repo": "r", "source": "doc.md", "quote": "a claim states its limits"},
                      "P2": {"status": "missing", "why": "not built"}})])
        self.assertEqual(state, "refuted")
        self.assertTrue(any("quote is not in" in str(r[4]) for r in failed))

    def test_a_quote_that_wraps_across_lines_still_counts(self):
        repo_with(self.tmp.name, "r", {"doc.md": "a claim states\nits limits\n"})
        g, results, unverifiable, problems, failed, state = self.run_grid([
            row("x", {"P1": {"status": "met", "repo": "r", "source": "doc.md", "quote": "a claim states its limits"},
                      "P2": {"status": "missing", "why": "not built"}})])
        self.assertEqual(state, "holds", results)

    def test_a_claimed_cell_needs_its_quote_to_exist_too(self):
        repo_with(self.tmp.name, "r", {"doc.md": "nothing like it\n"})
        g, results, unverifiable, problems, failed, state = self.run_grid([
            row("x", {"P1": {"status": "claimed", "repo": "r", "source": "doc.md", "quote": "we measure it",
                             "why_unmeasured": "nothing runs"},
                      "P2": {"status": "missing", "why": "not built"}})])
        self.assertEqual(state, "refuted")

    def test_a_missing_cell_must_say_what_is_missing(self):
        g, results, unverifiable, problems, failed, state = self.run_grid([
            row("x", {"P1": {"status": "missing"}, "P2": {"status": "missing", "why": "not built"}})])
        self.assertEqual(state, "refuted")

    def test_an_absent_checkout_is_incomplete_not_green(self):
        g, results, unverifiable, problems, failed, state = self.run_grid([
            row("x", {"P1": {"status": "met", "repo": "nowhere", "command": "true"},
                      "P2": {"status": "missing", "why": "not built"}})])
        self.assertEqual(state, "incomplete")
        self.assertFalse(failed)


class TheShippedGrid(unittest.TestCase):

    def test_the_grid_in_this_repository_holds(self):
        path = ROOT / "docs" / "principles.json"
        family_root = ROOT.parent
        g, results, unverifiable, problems, failed, state = principles.run(family_root, path=path)
        self.assertEqual(problems, [])
        self.assertEqual([(r[0], r[1], r[4]) for r in failed], [])
        self.assertEqual(state, "holds")

    def test_the_rendered_page_is_what_the_data_file_produces(self):
        g = principles.Grid(ROOT / "docs" / "principles.json")
        self.assertEqual((ROOT / "docs" / "principles.md").read_text(), g.render())

    def test_the_command_exits_zero_on_holds(self):
        result = subprocess.run([sys.executable, "-m", "basis.cli", "principles",
                                 "--family-root", str(ROOT.parent)],
                                cwd=str(ROOT), capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout[-2000:] + result.stderr[-2000:])
        self.assertIn("holds", result.stdout)


if __name__ == "__main__":
    unittest.main()
