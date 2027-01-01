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


if __name__ == "__main__":
    unittest.main()
