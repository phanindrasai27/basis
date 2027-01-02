"""A claim whose command id does not resolve is refused, not reviewed.

The old rule was a regular expression over a sentence: `basis` had to contain the word "exit" and
a digit. `"I ran the tests and they passed; exit 0"` satisfied it. These tests are the ones that
make that unrepresentable: an id that does not resolve, a sentence where an id belongs, and an id
whose command does not do what the registry says are all refused by the loader, which is what CI
runs at merge.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from basis import record  # noqa: E402
from basis.commands import Registry, Unresolved  # noqa: E402

CLAIM = dict(
    id="x", subject="s", claim="c", verdict="supported", kind="measured", mode="gate",
    emitted_by="test", coverage={"n": 1, "of": 1, "unit": "thing"},
    cannot_see=["something"], falsifier="something else",
)


class AFamily(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        tool = self.root / "demo" / "claims"
        tool.mkdir(parents=True)
        (tool / "commands.json").write_text(json.dumps({
            "format": "commands/1", "tool": "demo",
            "commands": {
                "passes": {"argv": [sys.executable, "-c", "print('all 3 of 3 things pass')"],
                           "exit": 0, "contains": "3 of 3"},
                "fails": {"argv": [sys.executable, "-c", "print('nope'); raise SystemExit(1)"],
                          "exit": 0},
                "silent": {"argv": [sys.executable, "-c", "print('something else')"],
                           "exit": 0, "contains": "3 of 3"},
            }}))
        self.registry = Registry(self.root)

    def write(self, **kw):
        body = {"format": "basis/2",
                "claims": [dict(CLAIM, **kw)]}
        path = self.root / "claims.json"
        path.write_text(json.dumps(body))
        return path

    def test_an_id_that_does_not_resolve_is_refused(self):
        path = self.write(basis="demo.missing; exit 0", command="demo.missing")
        with self.assertRaisesRegex(record.InvalidClaim, "demo.missing"):
            record.load(path, registry=self.registry)

    def test_a_sentence_where_an_id_belongs_is_refused(self):
        path = self.write(basis="python3 -m unittest; exit 0",
                          command="python3 -m unittest")
        with self.assertRaisesRegex(record.InvalidClaim, "not a command id"):
            record.load(path, registry=self.registry)

    def test_a_command_that_exits_differently_is_refused(self):
        path = self.write(basis="demo.fails; exit 0", command="demo.fails")
        with self.assertRaisesRegex(record.InvalidClaim, "exits 1"):
            record.load(path, registry=self.registry)

    def test_a_command_that_does_not_print_what_the_registry_says_is_refused(self):
        path = self.write(basis="demo.silent; exit 0", command="demo.silent")
        with self.assertRaisesRegex(record.InvalidClaim, "does not print"):
            record.load(path, registry=self.registry)

    def test_a_resolving_id_is_read(self):
        path = self.write(basis="demo.passes; exit 0", command="demo.passes")
        claims, _ = record.load(path, registry=self.registry)
        self.assertEqual(claims[0].command, "demo.passes")

    def test_an_argv_that_is_not_a_list_is_refused(self):
        tool = self.root / "demo" / "claims"
        doc = json.loads((tool / "commands.json").read_text())
        doc["commands"]["shellish"] = {"argv": "python3 -m unittest", "exit": 0}
        (tool / "commands.json").write_text(json.dumps(doc))
        with self.assertRaisesRegex(Unresolved, "not an argv"):
            self.registry.entry("demo.shellish")

    def test_a_tool_with_no_registry_cannot_resolve_anything(self):
        path = self.write(basis="other.passes; exit 0", command="other.passes")
        with self.assertRaisesRegex(record.InvalidClaim, "no claims/commands.json"):
            record.load(path, registry=self.registry)

    def test_without_a_registry_the_format_still_demands_an_id(self):
        path = self.write(basis="demo.passes; exit 0", command="")
        with self.assertRaisesRegex(record.InvalidClaim, "command id"):
            record.load(path)

    def test_an_entry_may_declare_a_setup_that_runs_first(self):
        tool = self.root / "demo" / "claims"
        doc = json.loads((tool / "commands.json").read_text())
        doc["commands"]["installed"] = {
            "argv": [sys.executable, "-c", "print('tests ran')"],
            "setup": [sys.executable, "-c", "print('prepared')"],
            "exit": 0, "contains": "tests ran"}
        (tool / "commands.json").write_text(json.dumps(doc))
        self.assertEqual(self.registry.check("demo.installed"), [])

    def test_a_setup_that_fails_says_the_command_never_ran(self):
        tool = self.root / "demo" / "claims"
        doc = json.loads((tool / "commands.json").read_text())
        doc["commands"]["unprepared"] = {
            "argv": [sys.executable, "-c", "print('tests ran')"],
            "setup": [sys.executable, "-c", "raise SystemExit(3)"],
            "exit": 0, "contains": "tests ran"}
        (tool / "commands.json").write_text(json.dumps(doc))
        why = self.registry.check("demo.unprepared")
        self.assertEqual(len(why), 1)
        self.assertIn("setup exits 3", why[0])
        self.assertIn("never ran", why[0])
        self.assertEqual(self.registry.measure("demo.unprepared")["state"], "setup failed")

    def test_a_setup_that_is_not_a_list_is_refused(self):
        tool = self.root / "demo" / "claims"
        doc = json.loads((tool / "commands.json").read_text())
        doc["commands"]["shellish-setup"] = {"argv": [sys.executable, "-c", "print(1)"],
                                             "setup": "npm ci", "exit": 0}
        (tool / "commands.json").write_text(json.dumps(doc))
        with self.assertRaisesRegex(Unresolved, "setup is not a list"):
            self.registry.entry("demo.shellish-setup")


if __name__ == "__main__":
    unittest.main()
