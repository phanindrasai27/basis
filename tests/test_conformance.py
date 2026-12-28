"""Exercise the public reader separately from optional schema validation."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
CASES = {
    "R1-accept": 3, "R2-accept": 0, "R3-accept": 0, "R4-accept": 0, "R5-accept": 0,
    **{f"R{i}-refuse": 2 for i in range(1, 6)},
}


class Conformance(unittest.TestCase):
    def test_reader(self):
        for name, code in CASES.items():
            with self.subTest(name=name):
                result = subprocess.run(
                    [sys.executable, "-m", "basis.cli", "read", f"conformance/{name}.json"],
                    cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(result.returncode, code, result.stderr or result.stdout)
                if code == 2:
                    self.assertIn("refused:", result.stderr)

    def test_schema(self):
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest("optional Draft 2020-12 validator unavailable")
        schema = json.loads((ROOT / "schema/basis-2.schema.json").read_text())
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        for name, code in CASES.items():
            with self.subTest(name=name):
                doc = json.loads((ROOT / "conformance" / f"{name}.json").read_text())
                # Partial coverage and exit-code parsing belong to the reader.
                if code == 2 and name not in {"R2-refuse", "R3-refuse"}:
                    self.assertFalse(validator.is_valid(doc))
                else:
                    validator.validate(doc)
