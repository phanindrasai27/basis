"""The ledger's own acceptance test: it must go red on a number that cannot be re-derived and
green on one that can, in the same file, from the same command."""
import json, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def ledger(*args, cwd=ROOT):
    r = subprocess.run([sys.executable, str(ROOT / "numbers.py"), *args],
                       cwd=cwd, capture_output=True, text=True)
    return r.returncode, r.stdout

class TheRedGreenPair(unittest.TestCase):
    def test_the_planted_catch_rate_is_red_and_names_both_numbers(self):
        code, out = ledger(".", "--allow-known")
        self.assertIn("page says 33, the command prints 31", out)
        self.assertIn("KNOWN RED  README.md:75", out)

    def test_the_near_miss_total_is_green_from_the_same_command(self):
        code, out = ledger(".", "--allow-known")
        self.assertIn("ok   README.md:75  flagged none of the 22 near-miss controls", out)
        self.assertEqual(code, 0, "with known_red allowed, the known defect does not fail the run")

    def test_strict_mode_goes_red_on_the_known_defect(self):
        code, out = ledger(".")
        self.assertEqual(code, 1)
        self.assertIn("->  refuted", out)

class TheMarkerCannotOutliveTheDefect(unittest.TestCase):
    def test_a_known_red_entry_that_now_matches_is_itself_red(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "numbers.json").write_text(json.dumps({"entries": [{
                "file": "README.md", "line": 1, "text": "5 of 5", "value": "5",
                "command": [sys.executable, "-c", "print('5 caught')"],
                "pattern": "(\\d+) caught",
                "known_red": "2026-12-29, a marker with nothing left to mark"}]}))
            (d / "README.md").write_text("5 of 5\n")
            code, out = ledger(".", "--allow-known", cwd=d)
            self.assertIn("stale marker", out)
            self.assertEqual(code, 1)

class TheCommandThatIsGone(unittest.TestCase):
    def test_a_missing_command_is_red_and_named(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "numbers.json").write_text(json.dumps({"entries": [{
                "file": "README.md", "line": 1, "text": "7 of 18", "value": "7 of 18",
                "command": ["no-such-command-anywhere"], "pattern": "(\\d+)"}]}))
            (d / "README.md").write_text("7 of 18\n")
            code, out = ledger(".", cwd=d)
            self.assertIn("the command is gone", out)
            self.assertEqual(code, 1)

if __name__ == "__main__":
    unittest.main()
