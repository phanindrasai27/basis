"""The eight principles, as a grid that is checked rather than asserted.

A grid of prose is another claim. This one is a file where every cell is one of three states, and
each state carries evidence that a machine can check:

- **met**: the property is demonstrated, either by a command that runs and passes (behaviour) or
  by a quote that exists in the file it names (documentation, for properties that are about the
  document itself);
- **claimed**: a sentence asserts the property and the sentence exists, but nothing demonstrates
  it. The quote is checked so a claimed cell cannot be invented either;
- **missing**: neither, and the cell says what is missing.

`python3 -m basis.cli principles --family-root ..` runs every command and checks every quote.
Exit 0 when every cell holds, 1 when a command fails or a quote is absent, 3 when a checkout is
missing, which is incomplete and never green.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATUSES = ("met", "claimed", "missing")


def _contains(text: str, quote: str) -> bool:
    """Exact words, whitespace-normalised: a sentence that wraps in a file is still that sentence."""
    return " ".join(quote.split()) in " ".join(text.split())


class Cell:
    def __init__(self, row, principle, data):
        self.row = row
        self.principle = principle
        self.data = data

    @property
    def status(self):
        return self.data.get("status")

    def check(self, family_root: Path):
        """(ok, detail). A missing checkout is not a failure: it is an unverifiable cell."""
        if self.status == "met":
            if self.data.get("command"):
                repo = family_root / self.data["repo"]
                if not repo.is_dir():
                    return "unverifiable", f"no checkout of {self.data['repo']} at {repo}"
                try:
                    result = subprocess.run(self.data["command"], shell=True, cwd=str(repo),
                                            capture_output=True, text=True, timeout=180)
                except subprocess.TimeoutExpired:
                    return False, "the command did not finish in 180s"
                expected = self.data.get("expect_exit", 0)
                if result.returncode != expected:
                    return False, (f"exit {result.returncode}, expected {expected}: "
                                   f"{(result.stderr or result.stdout).strip().splitlines()[:1]}")
                needle = self.data.get("expect_text")
                if needle and needle not in (result.stdout + result.stderr):
                    return False, f"the output does not contain {needle!r}"
                return True, f"exit {expected}" + (f", output contains {needle!r}" if needle else "")
            quote = self.data.get("quote")
            source = family_root / self.data["repo"] / self.data["source"]
            if not source.is_file():
                return "unverifiable", f"{self.data['source']} is not in the checkout"
            if not _contains(source.read_text(encoding="utf-8", errors="replace"), quote):
                return False, f"the quote is not in {self.data['source']}"
            return True, f"quote found in {self.data['source']}"
        if self.status == "claimed":
            quote, source = self.data.get("quote"), self.data.get("source")
            if not quote or not source:
                return False, "a claimed cell needs a quote and its source"
            path = family_root / self.data["repo"] / source
            if not path.is_file():
                return "unverifiable", f"{source} is not in the checkout"
            if not _contains(path.read_text(encoding="utf-8", errors="replace"), quote):
                return False, f"the quote is not in {source}"
            return True, f"claimed in {source}: {self.data.get('why_unmeasured', '')[:70]}"
        if self.status == "missing":
            if not self.data.get("why"):
                return False, "a missing cell must say what is missing"
            # A missing cell is the only kind that new evidence cannot contradict, so it has to
            # name where the thing would live. If one of those paths appears, the cell is stale.
            for path in self.data.get("absent", []):
                repo = family_root / self.data.get("repo", "")
                if (repo / path).exists():
                    return "stale", f"{path} exists, so this cell is out of date"
            return True, "absent, and the paths it would appear at are named"
        return False, f"unknown status {self.status!r}"


class Grid:
    def __init__(self, path):
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        self.principles = raw["principles"]
        self.rows = raw["rows"]

    def validate(self):
        problems = []
        for row in self.rows:
            cells = row.get("cells", {})
            for key in self.principles:
                if key not in cells:
                    problems.append(f"{row['id']} has no cell for {key}")
                elif cells[key].get("status") not in STATUSES:
                    problems.append(f"{row['id']}/{key}: {cells[key].get('status')!r} is not a status")
                elif cells[key].get("status") == "missing" and not cells[key].get("absent"):
                    problems.append(f"{row['id']}/{key}: a missing cell must name the paths it would "
                                    f"appear at, or nothing can make it stale")
        for row in self.rows:
            for key in row.get("cells", {}):
                if key not in self.principles:
                    problems.append(f"{row['id']} has a cell for an unknown principle {key}")
        return problems

    def check(self, family_root):
        results, unverifiable, stale = [], [], []
        for row in self.rows:
            for key, data in row["cells"].items():
                cell = Cell(row["id"], key, data)
                ok, detail = cell.check(family_root)
                if ok == "unverifiable":
                    unverifiable.append(f"{row['id']}/{key}: {detail}")
                    results.append((row["id"], key, cell.status, None, detail))
                elif ok == "stale":
                    stale.append(f"{row['id']}/{key}: {detail}")
                    results.append((row["id"], key, cell.status, None, detail))
                else:
                    results.append((row["id"], key, cell.status, ok is True, detail))
        return results, unverifiable, stale

    def counts(self):
        out = {s: 0 for s in STATUSES}
        for row in self.rows:
            for cell in row["cells"].values():
                out[cell["status"]] += 1
        return out

    def render(self) -> str:
        keys = list(self.principles)
        lines = ["# The eight principles, checked", "",
                 "Generated by `python3 -m basis.cli principles --write`. Every `met` cell names a",
                 "command that runs or a quote that exists; `claimed` means a sentence asserts it and",
                 "nothing demonstrates it; `missing` means neither. A cell cannot be edited into the",
                 "table without the evidence behind it changing too.", "",
                 "A missing cell is the only kind new evidence cannot contradict, so each one names the",
                 "paths where the thing would live. When one of those paths appears the grid exits 3,",
                 "incomplete rather than refuted: a rung shipping is the grid being out of date, not the",
                 "grid being wrong, and the two deserve different exit codes. Control and Optimize both",
                 "shipped while this grid was first being built, and the rule fired on both within one",
                 "afternoon: that is what it is for.", "",
                 "| unit | " + " | ".join(keys) + " |",
                 "|---|" + "---|" * len(keys)]
        mark = {"met": "met", "claimed": "claimed", "missing": "missing"}
        for row in self.rows:
            cells = [mark[row["cells"][k]["status"]] for k in keys]
            lines.append(f"| **{row['label']}** | " + " | ".join(cells) + " |")
        lines += ["", "## The principles", ""]
        for key, text in self.principles.items():
            lines.append(f"- **{key}**: {text}")
        lines += ["", "## The evidence, cell by cell", ""]
        for row in self.rows:
            lines.append(f"### {row['label']}")
            if row.get("note"):
                lines.append("")
                lines.append(row["note"])
            for key in keys:
                cell = row["cells"][key]
                if cell["status"] == "met" and cell.get("command"):
                    lines.append(f"- **{key} met** (`{cell['repo']}`): `{cell['command']}` "
                                 f"exits {cell.get('expect_exit', 0)}. {cell.get('note', '')}".strip())
                elif cell["status"] == "met":
                    lines.append(f"- **{key} met** (`{cell['repo']}/{cell['source']}`): "
                                 f"\"{cell['quote']}\"")
                elif cell["status"] == "claimed":
                    lines.append(f"- **{key} claimed** (`{cell['repo']}/{cell['source']}`): "
                                 f"\"{cell['quote']}\" Not measured: {cell.get('why_unmeasured', '')}")
                else:
                    where = cell.get("absent") or []
                    lines.append(f"- **{key} missing**: {cell.get('why', '')}"
                                 + (f" Would appear at: {', '.join('`' + w + '`' for w in where)}."
                                    if where else ""))
            lines.append("")
        counts = self.counts()
        lines += [f"Totals: {counts['met']} met, {counts['claimed']} claimed without measuring, "
                  f"{counts['missing']} missing, out of {sum(counts.values())} cells.", "",
                  "## What this table cannot say", "",
                  "Most of these cells are met, and that is what you get when the units are the tools that "
                  "were built to satisfy these principles: a grid of the family's own instruments will "
                  "mostly be green, because each one was written to a rule it already keeps. Read it as "
                  "honesty per unit, not as coverage of the ladder.",
                  "",
                  "Decide is the clearest case. It scores eight of eight because a calculator that measures "
                  "nothing can still state its limits, refuse a missing input, name the number that flips "
                  "the verdict, carry its recipe and be tested in one command. Those are the things the "
                  "principles ask for, and they are all satisfied by a page that is honest about measuring "
                  "nothing. The grid is not saying the rung is instrumented; it is saying the rung does not "
                  "lie about what it is.",
                  "",
                  "The unit that is not green says the opposite thing. The github-talker app has no "
                  "evaluation of its own, and its cells are missing because nothing there can be run to "
                  "check it. That is the only row where the grid reports an absence rather than a virtue, "
                  "and it is worth more attention than the total.",
                  ""]
        return "\n".join(lines)


def run(family_root, path=None, markdown=None, write=False):
    """family_root is where the sibling checkouts live: an argument, or BASIS_FAMILY, or the parent."""
    family_root = Path(family_root or os.environ.get("BASIS_FAMILY") or ROOT.parent)
    path = Path(path or ROOT / "docs" / "principles.json")
    grid = Grid(path)
    problems = grid.validate()
    results, unverifiable, stale = grid.check(family_root)
    failed = [r for r in results if r[3] is False]
    if write:
        out = Path(markdown or ROOT / "docs" / "principles.md")
        out.write_text(grid.render())
    # Stale is incomplete, not refuted: a rung shipping is the grid being out of date, not wrong,
    # and the two deserve different exit codes so a red grid keeps meaning something.
    state = ("refuted" if problems or failed
             else "incomplete" if unverifiable or stale or grid.counts()["met"] == 0
             else "holds")
    return grid, results, unverifiable, problems, failed, state, stale
