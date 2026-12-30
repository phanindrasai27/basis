"""The ledger's own tests: the declared numbers must hold, and the mechanism must still go red on a
number it cannot re-derive, so the tool cannot pass by having nothing to check."""
import json, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def ledger(*args, cwd=ROOT):
    r = subprocess.run([sys.executable, str(ROOT / "ledger.py"), *args],
                       cwd=cwd, capture_output=True, text=True)
    return r.returncode, r.stdout

class TheDeclaredNumbers(unittest.TestCase):
    def test_every_declared_number_is_printed_by_its_command(self):
        code, out = ledger(".")
        self.assertEqual(code, 0, out)
        self.assertIn("ok   README.md:76  caught 31 of 31  ->  prints 31", out)
        self.assertIn("ok   README.md:76  flagged none of the 22 near-miss controls  ->  prints 0 of 22", out)
        self.assertIn("->  holds", out)

class TheRedGreenPair(unittest.TestCase):
    def test_one_command_green_on_one_number_and_red_on_another(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            cmd = [sys.executable, "-c", "print('31 confirmed violation(s)'); print('near-miss flagged 0/5'); print('near-miss flagged 0/17')"]
            (d / "numbers.json").write_text(json.dumps({"entries": [
                {"file": "README.md", "line": 1, "text": "caught 33 of 33", "value": "33",
                 "command": cmd, "pattern": "(\\d+) confirmed violation"},
                {"file": "README.md", "line": 2, "text": "0 of 22 near-miss", "value": "0 of 22",
                 "command": cmd, "pattern": "near-miss flagged (\\d+)/(\\d+)", "aggregate": "sum"}]}))
            (d / "README.md").write_text("caught 33 of 33\n0 of 22 near-miss\n")
            code, out = ledger(".", cwd=d)
            self.assertIn("page says 33, the command prints 31", out)
            self.assertIn("ok   README.md:2  0 of 22 near-miss  ->  prints 0 of 22", out)
            self.assertEqual(code, 1)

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

class TheUndeclaredCeiling(unittest.TestCase):
    """The numbers the ledger cannot enforce yet are held at a ceiling that may only go down."""

    def tree(self, d, ceiling, prose):
        d = Path(d)
        (d / "README.md").write_text(prose)
        (d / "numbers.json").write_text(json.dumps({"undeclared_ceiling": ceiling, "entries": []}))
        return d

    def test_growth_above_the_ceiling_is_red(self):
        with tempfile.TemporaryDirectory() as t:
            d = self.tree(t, 1, "1 of 14\n4 of 14\n")
            code, out = ledger(".", cwd=d)
            self.assertEqual(code, 1)
            self.assertIn("undeclared numbers grew", out)

    def test_a_ceiling_above_the_count_is_red_so_a_reduction_is_permanent(self):
        with tempfile.TemporaryDirectory() as t:
            d = self.tree(t, 5, "1 of 14\n")
            code, out = ledger(".", cwd=d)
            self.assertEqual(code, 1)
            self.assertIn("undeclared_ceiling is stale", out)

    def test_a_ceiling_equal_to_the_count_holds(self):
        with tempfile.TemporaryDirectory() as t:
            d = self.tree(t, 2, "1 of 14\n4 of 14\n")
            code, out = ledger(".", cwd=d)
            self.assertEqual(code, 0, out)
            self.assertIn("may only go down", out)

    def test_counts_prints_the_two_numbers_without_running_any_command(self):
        with tempfile.TemporaryDirectory() as t:
            d = self.tree(t, 2, "1 of 14\n4 of 14\n")
            (d / "numbers.json").write_text(json.dumps({"entries": [
                {"file": "README.md", "line": 1, "text": "1 of 14", "value": "1 of 14",
                 "command": ["no-such-command-anywhere"], "pattern": "(\\d+)"}]}))
            code, out = ledger(".", "--counts", cwd=d)
            self.assertEqual(code, 0, out)
            self.assertIn("entries 1", out)
            self.assertIn("undeclared 1", out)

class TheIgnoreMarkerIsCounted(unittest.TestCase):
    """A marker silences a line, so a marker written with the number is an escape hatch unless
    the markers themselves are counted and held at a ceiling."""

    def tree(self, d, markers):
        d = Path(d)
        (d / "README.md").write_text("".join(f"{i} of 9 <!-- ledger: ignore -->\n" for i in range(markers)))
        (d / "numbers.json").write_text(json.dumps({"entries": [], "ignored_ceiling": 1}))
        return d

    def test_one_marker_holds(self):
        with tempfile.TemporaryDirectory() as t:
            code, out = ledger(".", cwd=self.tree(t, 1))
            self.assertEqual(code, 0, out)
            self.assertIn("ignored  README.md:1", out)

    def test_a_second_marker_is_red(self):
        with tempfile.TemporaryDirectory() as t:
            code, out = ledger(".", cwd=self.tree(t, 2))
            self.assertEqual(code, 1)
            self.assertIn("ledger: ignore markers grew", out)
