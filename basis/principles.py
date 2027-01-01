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

    @staticmethod
    def registry(family_root):
        """One runner for every tool's ids. A cell names an id; the id resolves in the tool's own
        claims/commands.json, where the argv and the expected exit code live. A cell that names a
        command line instead of an id is refused by the runner, not by a reviewer."""
        from .commands import Registry
        return Registry(family_root)

    @property
    def status(self):
        return self.data.get("status")

    def effective(self):
        """The status this cell earns, not the one it declares.

        A `met` cell with no command is not met. A quote proves one thing: that the sentence is in
        the file it cites. A grep proves that too, and proves nothing about whether the sentence is
        true. This is the branch that used to return True on finding its quote, and it was 64 of the
        101 met cells: most of the evidence in this family could not be contradicted by a result.
        The quote is still checked, so a claimed cell cannot be invented either, but the cell is
        counted as claimed, which is what it is.
        """
        if self.status == "met" and not self.data.get("command"):
            return "claimed"
        return self.status

    def check(self, family_root: Path):
        """(ok, detail). A missing checkout is not a failure: it is an unverifiable cell."""
        status = self.effective()
        if status == "met":
            repo = family_root / self.data["repo"]
            if not repo.is_dir():
                return "unverifiable", f"no checkout of {self.data['repo']} at {repo}"
            why = self.registry(family_root).check(self.data["command"])
            if why:
                return False, why[0]
            entry = self.registry(family_root).entry(self.data["command"])[1]
            needle = entry.get("contains")
            return True, (f"{self.data['command']} exits {entry['exit']}"
                          + (f", output contains {needle!r}" if needle else ""))
        if status == "claimed":
            quote, source = self.data.get("quote"), self.data.get("source")
            if not quote or not source:
                return False, "a claimed cell needs a quote and its source"
            path = family_root / self.data["repo"] / source
            if not path.is_file():
                return "unverifiable", f"{source} is not in the checkout"
            if not _contains(path.read_text(encoding="utf-8", errors="replace"), quote):
                return False, f"the quote is not in {source}"
            declared = self.status
            if declared == "met":
                return True, (f"declared met, counted claimed: a quote is not a command "
                              f"({source} has the sentence)")
            return True, f"claimed in {source}: {self.data.get('why_unmeasured', '')[:70]}"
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
        self.raw = raw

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
                    results.append((row["id"], key, cell.effective(), None, detail))
                elif ok == "stale":
                    stale.append(f"{row['id']}/{key}: {detail}")
                    results.append((row["id"], key, cell.effective(), None, detail))
                else:
                    results.append((row["id"], key, cell.effective(), ok is True, detail))
        return results, unverifiable, stale

    def skipped(self):
        """The repositories this grid does not cover, with the reason each one gives itself.

        R6 of the record: a check that was not run is named, not dropped. Five tools in this
        family have no cells, and inventing a command for one of them to make the table look
        whole is the exact defect the grid exists to catch.
        """
        return self.raw.get("not_attempted") or []

    def counts(self):
        """Counted by what each cell earns, not by what it declares: a `met` cell with no command
        behind it is a claimed cell, and the total has to say so."""
        out = {s: 0 for s in STATUSES}
        for row in self.rows:
            for key, data in row["cells"].items():
                out[Cell(row["id"], key, data).effective()] += 1
        return out

    def render(self, family_root=None) -> str:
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
            cells = [mark[Cell(row["id"], k, row["cells"][k]).effective()] for k in keys]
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
                effective = Cell(row["id"], key, cell).effective()
                if effective == "claimed" and cell["status"] == "met":
                    lines.append(f"- **{key} claimed** (`{cell['repo']}/{cell['source']}`): "
                                 f"\"{cell['quote']}\" Declared met on a quote. A quote is not a "
                                 f"command: nothing here can be contradicted by a result.")
                    continue
                if effective == "met" and cell.get("command"):
                    command, exits = cell["command"], 0
                    if family_root is not None:
                        try:
                            _, entry = Cell(row["id"], key, cell).registry(family_root).entry(command)
                            command = " ".join(entry["argv"])
                            exits = entry["exit"]
                        except Exception:
                            pass
                    lines.append(f"- **{key} met** (`{cell['repo']}`, id `{cell['command']}`): "
                                 f"`{command}` exits {exits}. {cell.get('note', '')}".strip())
                elif effective == "met":
                    lines.append(f"- **{key} met** (`{cell['repo']}/{cell['source']}`): "
                                 f"\"{cell['quote']}\"")
                elif effective == "claimed":
                    lines.append(f"- **{key} claimed** (`{cell['repo']}/{cell['source']}`): "
                                 f"\"{cell['quote']}\" Not measured: {cell.get('why_unmeasured', '')}")
                else:
                    where = cell.get("absent") or []
                    lines.append(f"- **{key} missing**: {cell.get('why', '')}"
                                 + (f" Would appear at: {', '.join('`' + w + '`' for w in where)}."
                                    if where else ""))
            lines.append("")
        counts = self.counts()
        lines += [f"Totals: {counts['met']} met by a command, {counts['claimed']} claimed on a "
                  f"quote and measuring nothing, {counts['missing']} missing, out of "
                  f"{sum(counts.values())} cells.", "",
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
        # Rendered from the data file alone, so the page and the file cannot disagree and the
        # check that compares them needs no sibling checkout to run.
        out.write_text(grid.render())
    # Stale is incomplete, not refuted: a rung shipping is the grid being out of date, not wrong,
    # and the two deserve different exit codes so a red grid keeps meaning something.
    # A claimed cell makes the grid incomplete, not green: a quote is not a command, and a grid
    # that counted the two the same was the defect this run exists to remove.
    counts = grid.counts()
    state = ("refuted" if problems or failed
             else "incomplete" if unverifiable or stale or counts["met"] == 0 or counts["claimed"]
             else "holds")
    return grid, results, unverifiable, problems, failed, state, stale
