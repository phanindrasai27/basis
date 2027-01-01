"""Keep docs/instruments.md from drifting away from the tools it describes.

A page that states a format version is making a claim about another repository. Written by hand,
that claim goes stale silently: on 28 December 2026 `docs/instruments.md` said `precedent` emitted
`basis/1` while `precedent` vendored `basis/2`. That is the exact defect this record exists to
catch, committed by the page that describes the record, and it had happened once before in this
family with a README's test count.

Two links are checked, and both are needed:

1. **The page against its machine-readable half.** Every tool row in `docs/instruments.md` must
   agree with `docs/instruments.json`: the version it states, and whether it states one at all.
   That stops the page being edited away from the manifest.
2. **The manifest against the tool.** Every entry that names a `declares` file is read from a
   checkout of that repository, and the version the tool declares must be the version the manifest
   states. That stops the manifest being edited away from the tool.

A declaration that cannot be read because the sibling checkout is absent is `incomplete`, exit 3,
with the path named. That is the answer the record gives when a check could not run, and it is
never a pass: a page whose only check was skipped looks exactly like a page that was checked.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Result:
    """What the check found: one line per tool, the state, and why."""

    def __init__(self, lines, state, reasons, checked, unverifiable):
        self.lines = lines
        self.state = state
        self.reasons = reasons
        self.checked = checked
        self.unverifiable = unverifiable

    @property
    def exit_code(self):
        return {"holds": 0, "refuted": 1, "incomplete": 3}[self.state]


def load_manifest(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("format") != "basis/2":
        raise ValueError(f"{path} is not a basis/2 manifest: format is {data.get('format')!r}")
    tools = data.get("tools")
    if not isinstance(tools, list) or not tools:
        raise ValueError(f"{path} lists no tools")
    seen = set()
    for entry in tools:
        name = entry.get("tool")
        if not name:
            raise ValueError(f"{path} has an entry with no tool")
        if name in seen:
            raise ValueError(f"{path} lists {name} twice")
        seen.add(name)
    return data


def table_rows(markdown):
    """The tool rows of the table: first cell -> the whole row, stripped of markdown emphasis."""
    rows = {}
    for line in markdown.splitlines():
        if not line.startswith("|"):
            continue
        cells = line.split("|")
        if len(cells) < 3:
            continue
        first = cells[1].strip().strip("*` ")
        if not first or first.lower() in ("tool",) or set(first) <= set("-: "):
            continue
        rows[first] = line
    return rows


def check_markdown(manifest, markdown):
    """The page against the manifest, cell by cell.

    The version lives in one cell, the one headed "emits basis". Checking the whole row for the
    string is not enough, and that is not a hypothetical: the precedent row said `basis/1` in the
    emits cell and named `basis/2` in the cell that describes the fix, so a row-wide search found
    the version it was looking for in the sentence about how to get there.
    """
    problems = []
    rows = table_rows(markdown)
    for entry in manifest["tools"]:
        name = entry["tool"]
        row = rows.get(name)
        if row is None:
            problems.append(f"{name} is in the manifest and not in the table")
            continue
        cells = [cell.strip() for cell in row.strip().strip("|").split("|")]
        if len(cells) < 3:
            problems.append(f"{name}: the row has {len(cells)} cells, not the table's six")
            continue
        emits_cell = cells[2]
        stated = entry.get("emits")
        found = re.findall(r"basis/\d+", emits_cell)
        if stated:
            if found != [stated]:
                problems.append(
                    f"{name}: the manifest says {stated}, the emits cell says "
                    f"{found[0] if found else 'no version'}")
        elif found:
            problems.append(
                f"{name}: the manifest says it emits no record, the emits cell says {found[0]}")
        stated_command = entry.get("command")
        cell = cells[5].strip().strip("*` ") if len(cells) > 5 else ""
        if "command" not in entry and "command_why" not in entry:
            continue          # a manifest written before the command column: nothing to compare
        if stated_command:
            if cell != stated_command:
                problems.append(f"{name}: the manifest names the command {stated_command}, the "
                                f"page says {cell or 'nothing'}")
        elif cell not in ("—", "-", ""):
            problems.append(f"{name}: the manifest names no command, the page says {cell}")
        elif not entry.get("command_why"):
            problems.append(f"{name}: a row with no command has to say why it has none")
    known = {entry["tool"] for entry in manifest["tools"]}
    for name in rows:
        if name not in known:
            problems.append(f"{name} is in the table and not in the manifest")
    return problems


def check_declarations(manifest, family_root):
    """The manifest against the tools: read each declared version out of the tool's own source."""
    problems, unverifiable, lines, checked = [], [], [], 0
    family_root = Path(family_root)
    for entry in manifest["tools"]:
        name = entry["tool"]
        declared = entry.get("declares")
        stated = entry.get("emits")
        if not declared:
            lines.append(f"  {name:<16} states no format" + ("" if not stated else
                         f" (manifest says {stated}, nothing to read it from)"))
            if stated:
                problems.append(
                    f"{name}: the manifest states {stated} and names no file to read it from")
            continue
        repo_dir = family_root / declared["repo"]
        path = repo_dir / declared["path"]
        if not repo_dir.is_dir():
            unverifiable.append(
                f"{name}: no checkout of {declared['repo']} at {repo_dir}, so {stated} is unchecked")
            lines.append(f"  {name:<16} {stated:<10} unverifiable: no checkout at {repo_dir}")
            continue
        if not path.is_file():
            problems.append(f"{name}: {path} does not exist")
            lines.append(f"  {name:<16} {stated:<10} FAIL: {declared['path']} is not there")
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        found = re.search(declared["regex"], text)
        checked += 1
        if found is None:
            problems.append(
                f"{name}: {declared['path']} does not declare a version this check can read")
            lines.append(f"  {name:<16} {stated:<10} FAIL: no declaration in {declared['path']}")
            continue
        actual = found.group(1)
        if actual != stated:
            problems.append(
                f"{name}: the manifest says {stated}, {declared['path']} declares {actual}")
            lines.append(f"  {name:<16} {stated:<10} FAIL: {declared['path']} declares {actual}")
        else:
            lines.append(f"  {name:<16} {stated:<10} ok: {declared['path']}")
        for pair in entry.get("vendors", []):
            foreign = repo_dir / pair["foreign"]
            local = ROOT / pair["local"]
            if not foreign.is_file():
                problems.append(f"{name}: {foreign} does not exist, so {pair['local']} is unvendored")
                continue
            if foreign.read_bytes() != local.read_bytes():
                problems.append(
                    f"{name}: {pair['foreign']} is not {pair['local']} byte for byte, so "
                    f"\"vendors the record verbatim\" is false")
                lines.append(f"  {name:<16} {'':<10} FAIL: {pair['foreign']} differs from {pair['local']}")
    return problems, unverifiable, lines, checked


def check_commands(manifest, family_root):
    """Every command id the page prints has to resolve and run in the tool it names.

    This is the column that makes the page a question-to-tool map rather than a reading list: a
    stranger copies one line. A row with no id is allowed, but only with a reason, and the reason
    is checked to exist rather than trusted to be true.
    """
    from .commands import Registry, Unresolved

    problems, lines = [], []
    registry = Registry(family_root)
    for entry in manifest["tools"]:
        name = entry["tool"]
        command_id = entry.get("command")
        if "command" not in entry and "command_why" not in entry:
            continue          # a manifest written before the command column
        if not command_id:
            lines.append(f"  {name:<16} no command: {entry.get('command_why', '')[:70]}")
            continue
        try:
            why = registry.check(command_id)
        except Unresolved as exc:      # registry.check catches its own; this is belt and braces
            why = [str(exc)]
        if why:
            problems.extend(f"{name}: {w}" for w in why)
            lines.append(f"  {name:<16} {command_id}  FAIL: {why[0][:90]}")
        else:
            lines.append(f"  {name:<16} {command_id}  ok")
    return problems, lines


def run(family_root, manifest_path=None, markdown_path=None):
    manifest_path = Path(manifest_path or ROOT / "docs" / "instruments.json")
    markdown_path = Path(markdown_path or ROOT / "docs" / "instruments.md")
    manifest = load_manifest(manifest_path)
    markdown = markdown_path.read_text(encoding="utf-8")
    problems = check_markdown(manifest, markdown)
    declared, unverifiable, lines, checked = check_declarations(manifest, family_root)
    problems += declared
    command_problems, command_lines = check_commands(manifest, family_root)
    problems += command_problems
    lines += command_lines
    if problems:
        state = "refuted"
    elif unverifiable or checked == 0:
        state = "incomplete"
    else:
        state = "holds"
    reasons = problems + unverifiable
    return Result(lines, state, reasons, checked, len(unverifiable))


def main(argv=None):
    """The command the page names, and the exit codes the record already uses."""
    import argparse
    import sys

    parser = argparse.ArgumentParser(
        description="check docs/instruments.md against its manifest and the tools it describes")
    parser.add_argument("--family-root", default=str(ROOT.parent),
                        help="directory holding the sibling checkouts (default: the repo's parent)")
    parser.add_argument("--manifest", default=None)
    parser.add_argument("--markdown", default=None)
    args = parser.parse_args(argv)
    manifest_path = Path(args.manifest or ROOT / "docs" / "instruments.json")
    result = run(args.family_root, manifest_path, args.markdown)
    manifest = load_manifest(manifest_path)
    print(f"instruments check  {manifest_path}")
    for line in result.lines:
        print(line)
    print()
    print(f"  {len(manifest['tools'])} row(s), {result.checked} declaration(s) read, "
          f"{result.unverifiable} unverifiable  ->  {result.state}")
    for reason in result.reasons:
        print(f"  {reason}")
    return result.exit_code


if __name__ == "__main__":
    import sys

    sys.exit(main())
