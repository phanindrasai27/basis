"""The page, its manifest and the tools: three links, each one able to fail on its own.

This file exists because the page drifted. On 28 December 2026 `docs/instruments.md` said
`precedent` emitted `basis/1` while `precedent` vendored `basis/2`, and nothing failed: the page is
prose, the tool is another repository, and no test joined them. Each test below is one of the ways
that join can break, including the one that actually happened, so a fix that only edits the row
would fail here as soon as the row drifted again.
"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from basis import instruments_page as page  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "docs" / "instruments.json"
MARKDOWN = ROOT / "docs" / "instruments.md"


def manifest_for(entries):
    return {"format": "basis/2", "tools": entries}


def entry(name, emits=None, declares=None, vendors=None):
    data = {"tool": name, "answers": "a question", "emits": emits,
            "bridged": "no", "what_it_would_take": "nothing"}
    if declares:
        data["declares"] = declares
    if vendors:
        data["vendors"] = vendors
    return data


DECLARES = {"repo": "precedent", "path": "precedent/_vendor/basis/record.py",
            "regex": 'FORMAT\\s*=\\s*"(basis/[0-9]+)"'}


class Tree:
    """A throwaway family root with one sibling checkout, so a declaration can be read or absent."""

    def __init__(self, test, records=None, extra=None):
        self.dir = Path(tempfile.mkdtemp())
        test.addCleanup(shutil.rmtree, self.dir, True)
        repo = self.dir / "precedent" / "precedent" / "_vendor" / "basis"
        repo.mkdir(parents=True)
        for name, text in (records or {}).items():
            (repo / name).write_text(text, encoding="utf-8")
        for name, text in (extra or {}).items():
            path = self.dir / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        self.root = self.dir

    def path(self, name):
        return self.dir / name


class ThePageAgainstItsManifest(unittest.TestCase):
    """Link one: the table cell, not the whole row, and every row accounted for."""

    def setUp(self):
        self.manifest = page.load_manifest(MANIFEST)
        self.markdown = MARKDOWN.read_text(encoding="utf-8")

    def test_the_shipped_page_agrees_with_the_shipped_manifest(self):
        self.assertEqual(page.check_markdown(self.manifest, self.markdown), [])

    def test_the_defect_that_happened_is_caught(self):
        # The real row before the fix: basis/1 in the emits cell, basis/2 in the cell about the fix.
        broken = self.markdown.replace(
            "| **yes, `basis/2`** | n/a |", "| **yes, `basis/1`** | n/a |", 1)
        self.assertIn("basis/1", broken)
        problems = page.check_markdown(self.manifest, broken)
        self.assertTrue(problems, "a page saying basis/1 where the manifest says basis/2 passed")
        self.assertIn("precedent", problems[0])
        self.assertIn("basis/2", problems[0])
        self.assertIn("basis/1", problems[0])

    def test_a_row_that_states_no_version_when_the_manifest_does_is_caught(self):
        broken = self.markdown.replace("| **yes, `basis/2`** |", "| **yes** |", 1)
        problems = page.check_markdown(self.manifest, broken)
        self.assertTrue(any("no version" in p for p in problems), problems)

    def test_a_tool_that_emits_nothing_but_states_a_version_is_caught(self):
        broken = self.markdown.replace(
            "| **trueline** | did a corpus change make retrieval worse | no |",
            "| **trueline** | did a corpus change make retrieval worse | `basis/2` |", 1)
        self.assertNotEqual(broken, self.markdown)
        problems = page.check_markdown(self.manifest, broken)
        self.assertTrue(any("trueline" in p and "basis/2" in p for p in problems), problems)

    def test_a_row_with_no_manifest_entry_is_caught(self):
        broken = self.markdown.replace(
            "| **github-talker** |",
            "| **newtool** | a question | no | no | nothing |\n| **github-talker** |", 1)
        problems = page.check_markdown(self.manifest, broken)
        self.assertTrue(any("newtool" in p and "not in the manifest" in p for p in problems), problems)

    def test_a_manifest_entry_with_no_row_is_caught(self):
        manifest = manifest_for(self.manifest["tools"] + [entry("ghost")])
        problems = page.check_markdown(manifest, self.markdown)
        self.assertTrue(any("ghost" in p and "not in the table" in p for p in problems), problems)


class TheManifestAgainstTheTool(unittest.TestCase):
    """Link two: the version read out of the tool's source, and the vendored bytes."""

    def test_a_matching_declaration_is_read_and_agreed(self):
        tree = Tree(self, {"record.py": 'FORMAT = "basis/2"\n'})
        problems, unverifiable, lines, checked = page.check_declarations(
            manifest_for([entry("precedent", "basis/2", DECLARES)]), tree.root)
        self.assertEqual((problems, unverifiable, checked), ([], [], 1))
        self.assertIn("ok", lines[0])

    def test_a_drifted_declaration_names_both_versions(self):
        tree = Tree(self, {"record.py": 'FORMAT = "basis/1"\n'})
        problems, _, _, _ = page.check_declarations(
            manifest_for([entry("precedent", "basis/2", DECLARES)]), tree.root)
        self.assertEqual(len(problems), 1)
        self.assertIn("basis/2", problems[0])
        self.assertIn("basis/1", problems[0])

    def test_a_file_with_no_readable_declaration_fails_rather_than_skips(self):
        tree = Tree(self, {"record.py": "# the format moved somewhere else\n"})
        problems, unverifiable, _, checked = page.check_declarations(
            manifest_for([entry("precedent", "basis/2", DECLARES)]), tree.root)
        self.assertEqual(unverifiable, [])
        self.assertEqual(checked, 1)
        self.assertIn("does not declare a version", problems[0])

    def test_a_missing_declaration_file_fails(self):
        tree = Tree(self, {"other.py": 'FORMAT = "basis/2"\n'})
        problems, _, _, _ = page.check_declarations(
            manifest_for([entry("precedent", "basis/2", DECLARES)]), tree.root)
        self.assertTrue(any("does not exist" in p for p in problems), problems)

    def test_an_absent_sibling_checkout_is_unverifiable_not_a_pass(self):
        with tempfile.TemporaryDirectory() as empty:
            problems, unverifiable, _, checked = page.check_declarations(
                manifest_for([entry("precedent", "basis/2", DECLARES)]), empty)
        self.assertEqual(problems, [])
        self.assertEqual(checked, 0)
        self.assertEqual(len(unverifiable), 1)
        self.assertIn("no checkout", unverifiable[0])

    def test_a_stated_version_with_nothing_to_read_it_from_is_a_problem(self):
        # A manifest that asserts a version and names no file is the hand-written claim this
        # check exists to stop, so it is refused rather than skipped.
        problems, _, _, _ = page.check_declarations(
            manifest_for([entry("precedent", "basis/2")]), "/nonexistent")
        self.assertTrue(any("names no file" in p for p in problems), problems)

    def test_vendored_bytes_that_differ_are_caught(self):
        tree = Tree(self, {"record.py": 'FORMAT = "basis/2"\n'})
        local = tree.path("local_record.py")
        local.write_text('FORMAT = "basis/2"\n# a local edit\n', encoding="utf-8")
        declares = dict(DECLARES, path="precedent/_vendor/basis/record.py")
        problems, _, _, _ = page.check_declarations(
            manifest_for([entry("precedent", "basis/2", declares,
                                [{"foreign": "precedent/_vendor/basis/record.py",
                                  "local": str(local)}])]), tree.root)
        self.assertTrue(any("byte for byte" in p for p in problems), problems)


class TheAnswer(unittest.TestCase):
    """The three states and the exit codes, including the one that is neither pass nor failure."""

    def write(self, tree, tools):
        manifest = tree.path("manifest.json")
        manifest.write_text(json.dumps(manifest_for(tools)), encoding="utf-8")
        markdown = tree.path("page.md")
        rows = ["| tool | answers | emits basis | bridged here | what it would take |",
                "|---|---|---|---|---|"]
        for tool in tools:
            rows.append(f"| **{tool['tool']}** | {tool['answers']} | "
                        f"{'**yes, `' + tool['emits'] + '`**' if tool['emits'] else 'no'} | "
                        f"{tool['bridged']} | {tool['what_it_would_take']} |")
        markdown.write_text("\n".join(rows) + "\n", encoding="utf-8")
        return manifest, markdown

    def test_holds_when_the_version_is_read_and_agreed(self):
        tree = Tree(self, {"record.py": 'FORMAT = "basis/2"\n'})
        manifest, markdown = self.write(tree, [entry("precedent", "basis/2", DECLARES)])
        result = page.run(tree.root, manifest, markdown)
        self.assertEqual((result.state, result.exit_code), ("holds", 0))

    def test_refuted_when_they_disagree(self):
        tree = Tree(self, {"record.py": 'FORMAT = "basis/1"\n'})
        manifest, markdown = self.write(tree, [entry("precedent", "basis/2", DECLARES)])
        result = page.run(tree.root, manifest, markdown)
        self.assertEqual((result.state, result.exit_code), ("refuted", 1))

    def test_incomplete_when_no_checkout_is_reachable(self):
        tree = Tree(self)
        manifest, markdown = self.write(tree, [entry("precedent", "basis/2", DECLARES)])
        result = page.run(tree.path("nowhere"), manifest, markdown)
        self.assertEqual((result.state, result.exit_code), ("incomplete", 3))
        self.assertIn("no checkout", result.reasons[0])

    def test_incomplete_when_no_version_is_stated_at_all(self):
        # A claim over nothing cannot be supported, which is this repository's first rule.
        tree = Tree(self)
        manifest, markdown = self.write(tree, [entry("twice")])
        result = page.run(tree.root, manifest, markdown)
        self.assertEqual((result.state, result.exit_code), ("incomplete", 3))


if __name__ == "__main__":
    unittest.main()
