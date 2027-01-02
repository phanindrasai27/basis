"""`basis check` answers a narrower question than `basis read`, and never the other one.

An emitter in another language needs to know whether the document it wrote is well formed,
without asking basis what the document means. These tests pin both halves: every conformance
fixture validates exactly as it is expected to read, and a set the reader refutes is still
valid here, which is what stops a verdict leaking into validation.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(*args):
    return subprocess.run([sys.executable, "-m", "basis.cli", *args],
                          cwd=ROOT, capture_output=True, text=True)


class Check(unittest.TestCase):
    def test_every_conformance_fixture_validates_or_refuses(self):
        for i in range(1, 6):
            with self.subTest(f"R{i}-accept"):
                r = run("check", f"conformance/R{i}-accept.json")
                self.assertEqual(r.returncode, 0, r.stderr or r.stdout)
            with self.subTest(f"R{i}-refuse"):
                r = run("check", f"conformance/R{i}-refuse.json")
                self.assertEqual(r.returncode, 2, r.stderr or r.stdout)
                self.assertIn("refused:", r.stderr)

    def test_a_set_the_reader_refutes_is_still_valid(self):
        # A verdict is not a defect: this set holds together and the reader still says exit 1.
        check = run("check", "examples/claims.json")
        read = run("read", "examples/claims.json")
        self.assertEqual(check.returncode, 0, check.stderr)
        self.assertEqual(read.returncode, 1, read.stdout)

    def test_two_files_under_one_claim_id_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = json.loads((ROOT / "examples/claims.json").read_text())
            one = json.dumps({"format": doc["format"], "claims": doc["claims"][:1]})
            a, b = Path(tmp) / "a.json", Path(tmp) / "b.json"
            a.write_text(one)
            b.write_text(one)
            r = run("check", str(a), str(b))
            self.assertEqual(r.returncode, 2, r.stdout)
            self.assertIn("both carry the claim id", r.stderr)

    def test_a_file_that_is_not_json_is_refused_rather_than_crashing(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text("{not json")
            r = run("check", str(bad))
            self.assertEqual(r.returncode, 2, r.stdout)
            self.assertIn("refused:", r.stderr)
            self.assertNotIn("Traceback", r.stderr)


if __name__ == "__main__":
    unittest.main()
