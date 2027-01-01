"""family: one contract across the eleven tools, and the one command that enforces it.

The eleven tools in this family each state their limits in prose, and prose cannot fail. This
module turns "every claim names the command that prints it" into a check that walks all eleven
checkouts, runs the commands, and fails when a claim has nothing behind it.

The contract is `docs/family.md` and its machine-readable half `docs/family.json`. Each tool
carries a `claims/basis.json`: a `basis/2` claim set whose claims carry, in `evidence`, the two
things a record does not have of its own - where the claim is published (`declared_in`) and how
to re-derive it (`command`). The record already carries what was checked (`basis`), what was
missed (`cannot_see`) and what would prove it wrong (`falsifier`).

Three statuses per tool, and the exit code is the record's:

  enforced      a claim set exists, every claim's command ran and agreed with the page, and
                the rate-shaped strings no claim covers are within the tool's ceiling
  partial       a claim set exists and at least one claim has no command behind it, or a
                command disagrees with the page, or the uncovered count grew
  absent        no claim set: every published claim in that tool is prose

Exit 0 only when all eleven are enforced. Exit 1 when any is absent or partial, which is the
failure this exists to produce. Exit 3 when the only thing wrong is a checkout that is not
there, which is incomplete and never green.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

from . import record

ROOT = Path(__file__).resolve().parent.parent
FORMAT = "family/1"
RATE = re.compile(r"\b\d+\s*(?:of|out of)\s*\d+\b|\b\d+/\d+\b|\b\d+(?:\.\d+)?\s*%")

EXIT_ENFORCED, EXIT_UNBACKED, EXIT_INCOMPLETE = 0, 1, 3


def ints(text: str) -> list:
    return [int(x) for x in re.findall(r"\d+", text or "")]


def norm(text: str) -> str:
    return " ".join((text or "").split())


def contains(haystack: str, needle: str) -> bool:
    return norm(needle) in norm(haystack)


def is_subsequence(needles, haystack) -> bool:
    """Every number the claim asserts has to appear, in order, in the sentence it defends.

    This is what stops a claim set from carrying a count the page never published: a claim
    cannot assert a number that is not in the sentence it says it is defending.
    """
    it = iter(haystack)
    return all(any(n == h for h in it) for n in needles)


def load_manifest(path) -> dict:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if raw.get("format") != FORMAT:
        raise ValueError(f"{path} is {raw.get('format')!r}, not {FORMAT}")
    tools = raw.get("tools") or []
    if not tools:
        raise ValueError(f"{path} names no tools")
    seen = set()
    for tool in tools:
        for field in ("tool", "repo", "answers", "claims", "docs"):
            if not tool.get(field):
                raise ValueError(f"{path}: a tool row has no {field}: {tool}")
        if tool["tool"] in seen:
            raise ValueError(f"{path}: {tool['tool']} is listed twice")
        seen.add(tool["tool"])
        if not isinstance(tool.get("ceiling"), int):
            raise ValueError(f"{path}: {tool['tool']} has no integer ceiling for the numbers "
                             f"no claim covers")
    return raw


class ToolResult:
    def __init__(self, row):
        self.row = row
        self.status = None
        self.reasons = []
        self.claims = 0
        self.backed = 0
        self.uncovered = 0
        self.covered = 0
        self.sets = None

    @property
    def name(self):
        return self.row["tool"]


def _run(argv, cwd, timeout):
    try:
        done = subprocess.run(argv, cwd=str(cwd), capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError as exc:
        return None, f"the command is not here: {exc.filename}"
    except subprocess.TimeoutExpired:
        return None, f"the command did not finish in {timeout}s"
    except OSError as exc:
        return None, f"the command would not run: {exc}"
    return (done.stdout or "") + (done.stderr or ""), done.returncode


def check_claim(repo: Path, claim) -> list:
    """Every reason this claim has no command behind it, or an empty list."""
    why = []
    ev = claim.evidence or {}
    declared = ev.get("declared_in") or {}
    file, line, text = declared.get("file"), declared.get("line"), declared.get("text")
    if not file or not isinstance(line, int) or not text:
        why.append("no declared_in: the claim does not say where it is published")
        page = None
    else:
        path = repo / file
        if not path.is_file():
            why.append(f"declared_in names {file}, which is not in the checkout")
            page = None
        else:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            page = lines[line - 1] if 0 < line <= len(lines) else ""
            if page is None or not contains(page, text):
                why.append(f"{file}:{line} does not carry the sentence this claim defends")
                page = None

    command = ev.get("command") or {}
    argv = command.get("argv") or []
    if not argv:
        why.append("no command: this claim is prose with a record around it")
        return why
    expect = command.get("exit", 0)
    if f"exit {expect}" not in claim.basis and f"exit {expect}" not in command.get("stated", ""):
        why.append(f"the record's basis does not name exit {expect}, so the command and the "
                   f"record can drift apart")

    numbers = [int(n) for n in (command.get("numbers") or [])]
    if numbers:
        if page is None:
            why.append("the claim asserts numbers but has no published sentence to check them "
                       "against")
        elif not is_subsequence(numbers, ints(page)):
            why.append(f"the claim asserts {numbers}, which are not in {file}:{line} in that "
                       f"order; a claim cannot carry a count the page does not publish")

    out, code = _run(argv, repo / command.get("cwd", "."), command.get("timeout", 300))
    if out is None:
        why.append(f"the command did not run: {code}")
        return why
    if code != expect:
        first = next((l for l in out.splitlines() if l.strip()), "")
        why.append(f"the command exits {code}, the claim says exit {expect}: {first[:120]}")
    needle = command.get("contains")
    if needle and needle not in out:
        why.append(f"the command does not print {needle!r}")
    pattern = command.get("pattern")
    if pattern:
        hits = [m.groups() for m in re.finditer(pattern, out, re.S)]
        if not hits:
            why.append(f"the command prints nothing matching {pattern!r}")
        elif numbers:
            if command.get("aggregate") == "sum":
                got = [sum(int(g[i]) for g in hits) for i in range(len(hits[0]))]
            else:
                distinct = {tuple(g) for g in hits}
                if len(distinct) > 1:
                    why.append("the command prints more than one value: "
                               + ", ".join("/".join(d) for d in sorted(distinct)))
                    got = None
                else:
                    got = [int(x) for x in hits[0]]
            if got is not None and got != numbers:
                why.append(f"the page says {numbers}, the command prints {got}")
    return why


def _docs(repo: Path, globs) -> list:
    seen = []
    for pattern in globs:
        for path in sorted(repo.glob(pattern)):
            if path.is_file() and path not in seen:
                seen.append(path)
    return seen


def scan(repo: Path, globs, declared) -> tuple:
    """(uncovered, covered): every rate-shaped string in the tool's docs, by whether a claim
    declares the line it sits on. A line a claim names is covered even if it holds more than
    one number, because the claim is about that line."""
    uncovered, covered = [], 0
    for path in _docs(repo, globs):
        rel = str(path.relative_to(repo))
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            hits = list(RATE.finditer(line))
            if not hits:
                continue
            if "family: ignore" in line:
                continue
            if (rel, i) in declared:
                covered += len(hits)
                continue
            uncovered.extend(f"{rel}:{i}  {m.group(0)}" for m in hits)
    return uncovered, covered


def check_tool(family_root: Path, row) -> ToolResult:
    result = ToolResult(row)
    repo = family_root / row["repo"]
    if not repo.is_dir():
        result.status = "unverifiable"
        result.reasons.append(f"no checkout of {row['repo']} at {repo}")
        return result
    claims_path = repo / row["claims"]
    if not claims_path.is_file():
        result.status = "absent"
        result.reasons.append(f"no {row['claims']}: every published claim in this tool is prose")
        result.sets = ([], [])
        declared = set()
        result.uncovered = len(scan(repo, row["docs"], declared)[0])
        return result

    try:
        claims, not_attempted = record.load(claims_path)
    except record.InvalidClaim as exc:
        result.status = "partial"
        result.reasons.append(f"{row['claims']} is not a readable claim set: {exc}")
        result.sets = ([], [])
        return result

    declared = set()
    for claim in claims:
        declared_in = (claim.evidence or {}).get("declared_in") or {}
        if declared_in.get("file") and isinstance(declared_in.get("line"), int):
            declared.add((declared_in["file"], declared_in["line"]))
    uncovered, covered = scan(repo, row["docs"], declared)

    result.claims = len(claims)
    result.covered = covered
    result.uncovered = len(uncovered)
    result.sets = (claims, not_attempted)
    for claim in claims:
        why = check_claim(repo, claim)
        if why:
            result.reasons.append(f"{claim.id}: " + "; ".join(why))
        else:
            result.backed += 1
    if result.uncovered > row["ceiling"]:
        result.reasons.append(
            f"{result.uncovered} rate-shaped string(s) in this tool's docs have no claim behind "
            f"them, over the ceiling of {row['ceiling']}: the gap may not grow")

    if result.reasons:
        result.status = "partial"
    else:
        result.status = "enforced"
    return result


def grid_counts(family_root: Path, manifest: dict, loaded: dict) -> dict:
    """Re-derive the principles grid's quote-only count from the committed table.

    A met cell that names a command is counted as one. A met cell that names a quote is
    claim-backed when some claim in the cited repository declares that file and a sentence that
    contains the quote: the sentence now has a command behind it. Otherwise the cell is
    quote-only, which is the number this migration is meant to move.
    """
    path = ROOT / "docs" / "principles.json"
    if not path.is_file():
        return {}
    grid = json.loads(path.read_text(encoding="utf-8"))
    counts = {"met": 0, "command": 0, "claim": 0, "quote_only": 0, "claimed": 0, "missing": 0}
    quote_only = []
    for row in grid["rows"]:
        for key, cell in row["cells"].items():
            status = cell.get("status")
            if status != "met":
                counts[status] = counts.get(status, 0) + 1
                continue
            counts["met"] += 1
            if cell.get("command"):
                counts["command"] += 1
                continue
            quote = cell.get("quote") or ""
            source = cell.get("source") or ""
            claims = (loaded.get(cell.get("repo")) or ([], []))[0]
            backed = False
            for claim in claims:
                declared_in = (claim.evidence or {}).get("declared_in") or {}
                if declared_in.get("file") == source and contains(declared_in.get("text", ""), quote):
                    backed = True
                    break
            if backed:
                counts["claim"] += 1
            else:
                counts["quote_only"] += 1
                quote_only.append({"row": row["id"], "principle": key, "repo": cell.get("repo"),
                                   "source": source, "quote": quote[:90]})
    counts["quote_only_cells"] = quote_only
    return counts


def run(family_root, manifest_path=None) -> dict:
    family_root = Path(family_root)
    manifest_path = Path(manifest_path) if manifest_path else ROOT / "docs" / "family.json"
    manifest = load_manifest(manifest_path)
    results = [check_tool(family_root, row) for row in manifest["tools"]]
    loaded = {r.name: r.sets for r in results if r.sets is not None}
    counts = {s: sum(1 for r in results if r.status == s) for s in
              ("enforced", "partial", "absent", "unverifiable")}
    claims = sum(r.claims for r in results)
    backed = sum(r.backed for r in results)
    uncovered = sum(r.uncovered for r in results)
    covered = sum(r.covered for r in results)
    if counts["partial"] or counts["absent"]:
        state, code = "refuted", EXIT_UNBACKED
    elif counts["unverifiable"]:
        state, code = "incomplete", EXIT_INCOMPLETE
    else:
        state, code = "holds", EXIT_ENFORCED
    return {
        "format": FORMAT,
        "manifest": str(manifest_path),
        "tools": len(results),
        "counts": counts,
        "state": state,
        "exit": code,
        "claims": claims,
        "backed": backed,
        "uncovered": uncovered,
        "covered": covered,
        "grid": grid_counts(family_root, manifest, loaded),
        "results": results,
    }


def render(summary) -> list:
    lines = []
    for result in summary["results"]:
        row = result.row
        if result.status == "enforced":
            detail = (f"{result.claims} claim(s), all with a command that ran and agreed; "
                      f"{result.covered} number(s) covered, {result.uncovered} named and "
                      f"uncovered of a ceiling {row['ceiling']}")
        elif result.status == "absent":
            detail = result.reasons[0]
        elif result.status == "unverifiable":
            detail = result.reasons[0]
        else:
            detail = (f"{result.backed} of {result.claims} claim(s) backed; "
                      + result.reasons[0] if result.reasons else "partial")
        lines.append(f"  {row['tool']:<24}{result.status:<13}{detail}")
        if result.status == "partial":
            for reason in result.reasons[1:]:
                lines.append(f"  {'':<24}{'':<13}{reason}")
    return lines
