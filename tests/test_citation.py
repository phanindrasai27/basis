"""A chunk that declares the characters it holds is compared with that range, not with the line.

The case is `undone`'s `packets/rev-vuejs_core-11ec51aa/record.md`, line 188, which is 3105
characters on one line. github-talker's chunker caps a chunk at 3000 characters, and when a
single line is longer than the cap it now splits the line into windows that keep the line number
and carry `charStart`/`charEnd`. The instrument read the whole line as the range, so the first
window (chars 0-3000) was a `prefix` and every later window was `other`: it counted the chunker's
honest declaration as a citation pointing somewhere else, and the count got worse, 2 to 4, with no
text lost.

These tests are the measured case, at its measured length, not a smaller invention.
"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from basis.instruments.citation import fidelity  # noqa: E402

LINE_CHARS = 3105          # the length of line 188 in packets/rev-vuejs_core-11ec51aa/record.md
CAP = 3000                 # github-talker's MAX_CHUNK_CHARS


class WindowsOfAnOverCapLine(unittest.TestCase):

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.dir, True))
        self.line = "a" * LINE_CHARS
        self.root = self.dir / "root"
        (self.root / "packets" / "rev-vuejs_core-11ec51aa").mkdir(parents=True)
        (self.root / "packets" / "rev-vuejs_core-11ec51aa" / "record.md").write_text(
            "first line\n" + self.line + "\ntail\n", encoding="utf-8")

    def index(self, *chunks):
        return {"chunks": list(chunks)}

    def window(self, start, end, content=None):
        return {"id": f"packets/rev-vuejs_core-11ec51aa/record.md#{start}",
                "filePath": "packets/rev-vuejs_core-11ec51aa/record.md",
                "startLine": 2, "endLine": 2, "charStart": start, "charEnd": end,
                "content": self.line[start:end] if content is None else content}

    def test_the_second_window_is_exact_rather_than_pointing_elsewhere(self):
        result = fidelity(self.root, self.index(self.window(3000, 3105)), allow_declared=True)
        self.assertEqual(result["other"], 0)
        self.assertEqual(result["exact"], 1)
        self.assertEqual(result["failures"], [])

    def test_both_windows_of_the_line_are_exact(self):
        result = fidelity(self.root, self.index(self.window(0, CAP), self.window(CAP, LINE_CHARS)),
                          allow_declared=True)
        self.assertEqual((result["exact"], result["prefix"], result["other"], result["declared"]),
                         (2, 0, 0, 0))

    def test_a_window_whose_text_is_not_its_own_slice_is_still_caught(self):
        # The fix must not turn the check into one that passes everything: a window that claims
        # chars 3000-3105 and carries other text is a quote that does not match its pointer.
        wrong = self.window(CAP, LINE_CHARS, content="b" * 105)
        result = fidelity(self.root, self.index(wrong), allow_declared=True)
        self.assertEqual(result["exact"], 0)
        self.assertEqual(result["other"], 1)

    def test_a_window_that_names_only_its_start_claims_the_rest_of_the_line(self):
        chunk = self.window(CAP, LINE_CHARS)
        del chunk["charEnd"]
        result = fidelity(self.root, self.index(chunk), allow_declared=True)
        self.assertEqual((result["exact"], result["declared"], result["other"]), (1, 0, 0))

    def test_a_window_that_quotes_less_than_it_names_is_a_declared_partial(self):
        chunk = self.window(CAP, LINE_CHARS, content=self.line[CAP:CAP + 80])
        result = fidelity(self.root, self.index(chunk), allow_declared=True)
        self.assertEqual((result["declared"], result["other"]), (1, 0))
        strict = fidelity(self.root, self.index(chunk), allow_declared=False)
        self.assertEqual((strict["prefix"], strict["other"]), (1, 0))

    def test_an_undeclared_partial_is_still_a_prefix(self):
        chunk = {"id": "x", "filePath": "packets/rev-vuejs_core-11ec51aa/record.md",
                 "startLine": 2, "endLine": 2, "content": self.line[:CAP]}
        result = fidelity(self.root, self.index(chunk), allow_declared=True)
        self.assertEqual((result["prefix"], result["exact"]), (1, 0))
        self.assertEqual(result["failures"][0]["kind"], "prefix")

    def test_a_whole_line_chunk_is_unchanged(self):
        chunk = {"id": "y", "filePath": "packets/rev-vuejs_core-11ec51aa/record.md",
                 "startLine": 2, "endLine": 2, "content": self.line}
        result = fidelity(self.root, self.index(chunk))
        self.assertEqual((result["exact"], result["other"]), (1, 0))


if __name__ == "__main__":
    unittest.main()
