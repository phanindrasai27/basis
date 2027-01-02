"""contract: one command over every repository in the family, and the rule it enforces.

The family already runs the grid, the instruments page and every suite, and it already reads the
claim set a tool publishes. What nothing did was ask the question the whole family exists for:
does every claim in every repository have a command behind it?

A claim set is a document. `basis read` answers whether the work in it is proven; `basis check`
answers whether the document is well formed. Neither walks twelve checkouts and refuses a
repository whose claims are still prose. That is this module, and it is deliberately one command
with one exit code:

    python3 -m basis.cli contract --family-root ..

Exit 0 only when every repository in the manifest publishes a claim set and every claim in every
one of them names a command id that resolves in that repository's own registry. Exit 1 when any
claim has nothing behind it, naming the claim and the reason, and when any repository publishes no
claim set at all - a repository with no claim set is every one of its claims resting on a sentence,
which is the thing being counted.

A claim that cannot be measured does not get to be a claim here. It belongs in the set-level
`not_attempted` list, where it is printed as a named gap and counted, never claimed. That is the
difference between "we did not check this" and "we checked this": the first is honest and visible,
the second has a command.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import record
from .commands import Registry, Unresolved

FORMAT = "contract/1"

_PAIR = re.compile(r"(\d+)\s*(?:of|/)\s*(\d+)")


def manifest_path(family_root: Path) -> Path:
    return Path(family_root) / "basis" / "docs" / "family.json"


def load_manifest(family_root, path=None) -> dict:
    """The manifest, read from the family's own basis checkout unless one is named."""
    path = Path(path or manifest_path(family_root))
    raw = json.loads(path.read_text(encoding="utf-8"))
    tools = raw.get("tools") or []
    if not tools:
        raise ValueError(f"{path} names no tools")
    return raw


def _numbers_watched(claim, output: str, entry: dict) -> str:
    """Whether the tool's own output carries the numbers the record states.

    A record that says "6 of 6" while the tool prints "5 of 6" is the failure this check exists
    for: every other check stays green, because the command ran, exited as its registry says, and
    the record is a document nothing compares with the run. So the executed check compares them.

    Ways a claim's numbers can be watched, and nothing else counts:

      A. the output carries the pair, `n of of` or `n/of`;
      B. the claim names the line its run printed in `evidence.printed`, and that line carries the
         claim's numbers - the pair, or (for a gate over `of` units) a pair whose denominator is
         `of`, or (for a single run) any number at all. A `printed` string with no number in it is
         not evidence of a number, which is why "OK" cannot stand for a suite;
      C. a single-run claim whose command is expected to exit non-zero: the exit code is the
         assertion, and the printed string only names what the refusal said;
      D. the output carries `n <unit>` ("Ran 24 tests", "122 fixtures linted"), read only after
         every `a of b` and `a/b` pair is removed, because otherwise "5 of 6 chunks" matches
         "6 chunks" and the denominator of a failed run passes the gate;
      E. the registry's own `contains` carries the pair, which is the only way a digit in a
         `contains` string may be read: "107" inside "75/107" is a substring, not a check.
    """
    coverage = claim.coverage or {}
    n, of, unit = coverage.get("n"), coverage.get("of"), (coverage.get("unit") or "")
    if not isinstance(n, int) or not isinstance(of, int):
        return "the claim states no coverage, so there is no number to compare with the run"
    pairs = {(int(a), int(b)) for a, b in _PAIR.findall(output)}
    if (n, of) in pairs:
        return ""
    printed = str((claim.evidence or {}).get("printed") or "")
    if printed:
        if printed not in output:
            return f"the claim says its numbers are printed as {printed!r} and the tool did not print it"
        printed_pairs = {(int(a), int(b)) for a, b in _PAIR.findall(printed)}
        if (n, of) in printed_pairs:
            return ""
        if (n, of) == (1, 1):
            # One run, and the line it names says what the run did. A line that carries a number
            # must carry 1 of 1: "0 of 1 records refused" is a different record from the one the
            # claim states. A line with no number is only evidence when the exit code and the
            # registry's own `contains` carry the assertion - a refusal, not a pass.
            if printed_pairs:
                return (f"it names the printed line {printed!r}, which says "
                        f"{sorted(printed_pairs)[0][0]} of {sorted(printed_pairs)[0][1]}, not 1 of 1")
            if re.search(r"\d", printed):
                return ""
            if entry.get("exit", 0) != 0 and entry.get("contains"):
                return ""
            return (f"it names the printed line {printed!r}, which carries no number, and its "
                    f"command is expected to exit 0, so nothing ties the record to the run")
        # A gate over `of` units passes only when the line it names reports no failures out of
        # that denominator: "0 of 6 chunks quote less" is a 6-of-6 gate with 0 failing. A line
        # that says "5 of 6" is the tool reporting five failures, and a record that copies it is
        # not a 6-of-6 gate. The numerator is read, not assumed from the exit code, because an
        # honest exit code is the property this check exists to test rather than to trust.
        if n == of and any(a == 0 and b == of for a, b in printed_pairs):
            return ""
        return (f"the printed line it names, {printed!r}, does not carry its coverage "
                f"{n} of {of} {unit}")
    stripped = _PAIR.sub(" ", output)
    if unit and re.search(rf"\b{n}\s+{re.escape(unit)}\b", stripped):
        return ""
    contains = str(entry.get("contains") or "")
    if f"{n}/{of}" in contains or f"{n} of {of}" in contains:
        return ""
    printed_pairs = ", ".join(f"{a} of {b}" for a, b in sorted(pairs)[:3]) or "no pairs at all"
    return (f"the record says {n} of {of} {unit} and the tool's output does not carry it "
            f"(it printed {printed_pairs}), so nothing ties the record to the run")


def _behind(claim, registry, run: bool) -> str:
    """Why this claim has no command behind it, or "" when it has one.

    Three ways to have nothing behind a claim, and they are different failures:

      - no command id at all: the claim is a sentence, and a sentence is not evidence;
      - an id that does not resolve: the claim points at a command that is not in the
        repository's registry, or at a tool with no registry;
      - an id that resolves and does not do what its registry says, when `run` is set: the
        command is there and the claim's evidence is not what the repository says it is.
    """
    command_id = getattr(claim, "command", "") or ""
    if not command_id:
        return "names no command id; a claim with no command behind it is a sentence"
    try:
        registry.entry(command_id)
    except Unresolved as exc:
        return str(exc)
    if command_id not in (claim.basis or ""):
        return (f"its basis sentence does not name {command_id}, so the evidence and the claim "
                f"can drift apart")
    if run:
        problems = registry.check(command_id)
        if problems:
            return "; ".join(problems)
        try:
            output, _code, entry = registry.run(command_id)
        except (Unresolved, Exception) as exc:  # a command that will not run has no output to read
            return f"its command will not run, so the record cannot be compared with it: {exc}"
        return _numbers_watched(claim, output, entry)
    return ""


def check(family_root, manifest=None, run: bool = False) -> dict:
    """Walk every repository in the manifest and answer with counts and the ones that fail."""
    root = Path(family_root)
    manifest = manifest or load_manifest(root)
    registry = Registry(root)
    rows = []
    for tool in manifest["tools"]:
        name = tool["tool"]
        path = root / name / "claims" / "basis.json"
        row = {"tool": name, "set": "absent", "claims": 0, "backed": 0, "unproven": [],
               "unbacked": [], "not_attempted": 0}
        if not path.is_file():
            rows.append(row)
            continue
        row["set"] = "present"
        try:
            claims, not_attempted = record.load(path)
        except record.InvalidClaim as exc:
            row["set"] = "refused"
            row["unbacked"].append({"id": "-", "why": str(exc)})
            rows.append(row)
            continue
        row["claims"] = len(claims)
        row["not_attempted"] = len(not_attempted)
        if not claims:
            # An empty claim set is a repository that publishes no claims, which is the same fact
            # as no claim set at all. It used to pass, because nothing counted what was in it.
            row["set"] = "empty"
            rows.append(row)
            continue
        for claim in claims:
            if claim.verdict == "refuted":
                row["unbacked"].append({"id": claim.id,
                                        "why": "a refuted claim in the set is one the tool says "
                                               "is false"})
                continue
            if claim.verdict == "unproven":
                # An unproven claim is not a claim of truth: it does not count as backed, and it
                # does not fail the contract, because it is the honest state of a check nobody has
                # run. Counting it inside "backed" is how 47 claims read as 47 backed with one of
                # them unproven.
                row["unproven"].append(claim.id)
                if claim.command:
                    # Resolve the id, but do not compare numbers: an unproven claim asserts
                    # nothing, so there is no number for the run to agree with.
                    why = _behind(claim, registry, False)
                    if why:
                        row["unbacked"].append({"id": claim.id, "why": why})
                continue
            why = _behind(claim, registry, run)
            if why:
                row["unbacked"].append({"id": claim.id, "why": why})
            else:
                row["backed"] += 1
        rows.append(row)

    unrecorded = [r["tool"] for r in rows if r["set"] in ("absent", "empty")]
    refused = [r["tool"] for r in rows if r["set"] == "refused"]
    unbacked = [{"tool": r["tool"], **u} for r in rows for u in r["unbacked"]]
    unproven = [{"tool": r["tool"], "id": i} for r in rows for i in r["unproven"]]
    claims = sum(r["claims"] for r in rows)
    backed = sum(r["backed"] for r in rows)
    gaps = sum(r["not_attempted"] for r in rows)
    holds = not unbacked and not unrecorded
    return {
        "format": FORMAT,
        "state": "holds" if holds else "incomplete",
        "exit": record.EXIT_SUPPORTED if holds else record.EXIT_REFUTED,
        "executed": bool(run),
        "repositories": len(rows),
        "publishing": len(rows) - len(unrecorded) - len(refused),
        "claims": claims,
        "backed": backed,
        "unproven": unproven,
        "unbacked": unbacked,
        "unrecorded": unrecorded,
        "refused": refused,
        "not_attempted": gaps,
        "rows": rows,
    }


def sentence(summary) -> str:
    named = []
    if summary["unproven"]:
        named.append(f"{len(summary['unproven'])} unproven and named")
    if summary["not_attempted"]:
        named.append(f"{summary['not_attempted']} named as not attempted")
    tail = f" ({', '.join(named)})" if named else ""
    if summary["state"] == "holds":
        return (f"the contract holds: {summary['publishing']} of {summary['repositories']} "
                f"repositories publish a claim set, {summary['claims']} claims, every one with a "
                f"command behind it{tail}")
    parts = []
    if summary["unbacked"]:
        parts.append(f"{len(summary['unbacked'])} of {summary['claims']} claims have no command "
                     f"behind them")
    if summary["unrecorded"]:
        parts.append(f"{len(summary['unrecorded'])} of {summary['repositories']} repositories "
                     f"publish no claim set ({', '.join(summary['unrecorded'])})")
    return ("the contract does not hold: " + " and ".join(parts)
            + f"; {summary['backed']} of {summary['claims']} claims are backed{tail}")


def render(summary) -> list:
    lines = [sentence(summary), ""]
    for row in summary["rows"]:
        state = {"absent": "no claim set", "empty": "an empty claim set", "refused": "refused",
                 "present": f"{row['backed']}/{row['claims']} backed"}[row["set"]]
        gap = f", {row['not_attempted']} named not attempted" if row["not_attempted"] else ""
        gap += f", {len(row['unproven'])} unproven" if row["unproven"] else ""
        lines.append(f"  {row['tool']:<26}{state}{gap}")
    for item in summary["unbacked"]:
        lines.append(f"  no command    {item['tool']}.{item['id']}: {item['why']}")
    for item in summary["unproven"]:
        lines.append(f"  unproven      {item['tool']}.{item['id']}: named, and not counted as backed")
    return lines
