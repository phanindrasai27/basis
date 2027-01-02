"""family: one command over the eleven, so a stranger gets a sentence rather than a reading list.

The pieces existed and nobody could run them together. `basis principles` measures the grid,
`basis instruments` checks the page that describes the tools, and each repository has its own test
suite; three kinds of evidence, three invocations, and no single answer to "does this family hold".

This is that answer, and it is deliberately one command with one exit code:

    python3 -m basis.cli family --family-root ..

What it will not do is call the family green while a cell rests on a sentence. A claimed cell keeps
the run incomplete, so the honest state tonight is `incomplete` with both numbers printed, and the
exit code is the record's: 1 when something is false or a suite fails, 3 when nothing is false and
something is unproven, 0 only when every cell has a command behind it and every suite passes.
"""
from __future__ import annotations

import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import instruments_page, principles, record

ROOT = Path(__file__).resolve().parent.parent
FORMAT = "family/1"


def manifest_path() -> Path:
    return ROOT / "docs" / "family.json"


def load_manifest(path=None) -> dict:
    path = Path(path or manifest_path())
    raw = json.loads(path.read_text(encoding="utf-8"))
    if raw.get("format") != FORMAT:
        raise ValueError(f"{path} is {raw.get('format')!r}, not {FORMAT}")
    for tool in raw.get("tools") or []:
        if not tool.get("tool"):
            raise ValueError(f"{path}: a tool row has no name")
        if tool.get("setup") and not isinstance(tool["setup"], list):
            raise ValueError(f"{path}: {tool['tool']} has a setup that is not an argv list")
        if not tool.get("tests") and not tool.get("tests_why"):
            raise ValueError(f"{path}: {tool['tool']} names no test command and no reason it has "
                             f"none; a row cannot be silent about being unchecked")
    return raw


def _run_step(argv, cwd, timeout):
    try:
        done = subprocess.run(argv, cwd=str(cwd), capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, f"did not finish in {timeout}s"
    except OSError as exc:
        return None, f"will not run: {exc}"
    text = (done.stdout or "") + (done.stderr or "")
    lines = [l for l in text.splitlines() if l.strip()]
    return done.returncode, (lines[-1] if lines else "")[:120]


def run_suite(family_root: Path, tool: dict) -> dict:
    """One repository's own tests: the command, its exit code, and the last line it printed.

    A row may declare a `setup` that runs first - `npm ci`, a package install, a fixture download.
    A setup that fails is reported as `setup failed`, never as the repository failing its tests:
    those are different facts about different people's work, and a tool that conflates them sends
    a maintainer looking for a defect that is really a missing dependency on the runner.
    """
    name = tool["tool"]
    repo = family_root / name
    out = {"tool": name, "state": None, "exit": None, "last": "", "setup": None}
    if not tool.get("tests"):
        out["state"] = "not run"
        out["last"] = tool.get("tests_why", "")
        return out
    if not repo.is_dir():
        out["state"] = "absent"
        out["last"] = f"no checkout at {repo}"
        return out
    if tool.get("setup"):
        code, last = _run_step(tool["setup"], repo, tool.get("setup_timeout", 600))
        out["setup"] = {"exit": code, "last": last}
        if code != 0:
            out["state"] = "setup failed"
            out["last"] = last
            return out
    try:
        done = subprocess.run(tool["tests"], cwd=str(repo), capture_output=True, text=True,
                              timeout=tool.get("timeout", 600))
    except subprocess.TimeoutExpired:
        out["state"] = "failed"
        out["last"] = f"did not finish in {tool.get('timeout', 600)}s"
        return out
    except OSError as exc:
        out["state"] = "absent"
        out["last"] = f"will not run: {exc}"
        return out
    text = (done.stdout or "") + (done.stderr or "")
    lines = [l for l in text.splitlines() if l.strip()]
    out["exit"] = done.returncode
    out["last"] = (lines[-1] if lines else "")[:120]
    out["state"] = "passed" if done.returncode == 0 else "failed"
    return out


def grid_consumed(grid_path=None) -> set:
    """The ids a grid cell names, which is the same thing as the ids the grid runs.

    Only a cell resolves an id and runs its argv. A claim set is a record of verdicts that is read
    and never executed, so it is not a consumer: an id a claim set names and no cell does is
    exactly as unexercised as an id nothing names at all, and counting the two the same is how
    this check came to report zero orphans over a broken entry.
    """
    path = Path(grid_path or (ROOT / "docs" / "principles.json"))
    consumed = set()
    for row in json.loads(path.read_text(encoding="utf-8"))["rows"]:
        for cell in row["cells"].values():
            if cell.get("command"):
                consumed.add(cell["command"])
    return consumed


def declared_commands(family_root: Path, manifest: dict) -> list:
    """Every id every registry in the family declares, in manifest order."""
    out = []
    for tool in manifest["tools"]:
        registry = family_root / tool["tool"] / "claims" / "commands.json"
        if not registry.is_file():
            continue
        doc = json.loads(registry.read_text(encoding="utf-8"))
        name = doc.get("tool") or tool["tool"]
        for key in sorted(doc.get("commands") or {}):
            out.append(f"{name}.{key}")
    return out


def orphan_declarations(family_root: Path, manifest: dict, grid_path=None) -> list:
    """Declared command ids that no grid cell runs.

    A declaration no cell names is the inverse of a claim with no command behind it, and just as
    quiet: the family can stay green while a declared command is broken. So an id in a registry
    has to be named by a grid cell, or it is an orphan and the family says so. A claim set does not
    count: it is read for its verdicts and never run, so it proves nothing about whether the entry
    works. The answer to an id that cannot run on a bare clone is to declare its setup or stop
    declaring it, not to leave it in the registry where nothing exercises it.
    """
    consumed = grid_consumed(grid_path)
    return [command_id for command_id in declared_commands(family_root, manifest)
            if command_id not in consumed]


def exercise_declarations(family_root: Path, manifest: dict, grid_path=None) -> dict:
    """Run every declared id once, whether or not a cell names it.

    The grid runs the ids its cells name and nothing else, so an entry no cell asks for is a
    declaration nothing has ever executed: it can go stale in the same commit that changes the CLI
    it describes and no run says so. This is the run that closes that, and it is deliberately the
    same runner the cells use, so "named" and "exercised" stop being two different things.

    An id whose tool has no checkout is reported as not run rather than failed: the family not
    holding that repository is a fact about this run, not about the entry. Everything else is
    measured: a mismatch is a failure, an id no cell names is `unclaimed`, and a setup that did
    not run is `setup failed` rather than a failing command.
    """
    from .commands import Registry
    runner = Registry(family_root)
    consumed = grid_consumed(grid_path)
    out = {"ran": [], "unclaimed": [], "failed": [], "setup_failed": [], "unrun": []}
    for command_id in declared_commands(family_root, manifest):
        tool = command_id.split(".", 1)[0]
        if not (family_root / tool).is_dir():
            out["unrun"].append(f"{command_id}: no checkout of {tool} at {family_root / tool}")
            continue
        result = runner.measure(command_id)
        if result["state"] == "setup failed":
            out["setup_failed"].extend(result["why"])
            continue
        if result["state"] == "failed":
            out["failed"].extend(result["why"])
            continue
        out["ran"].append(command_id)
        if command_id not in consumed:
            out["unclaimed"].append(command_id)
    return out


def claim_states(family_root: Path, manifest: dict) -> list:
    """Every claim set a tool publishes, answered by its own verdicts.

    A tool that ships a claim set is making statements about itself, and the family's verdict has
    to account for them: an unproven claim in one of them is the family being incomplete, not the
    tool failing and not a green. Nothing here runs the claim set's commands - the grid does that
    for the cells - so this reads the verdicts the tool itself recorded and answers with them.
    """
    rows = []
    for tool in manifest["tools"]:
        path = family_root / tool["tool"] / "claims" / "basis.json"
        if not path.is_file():
            continue
        try:
            claims, skipped = record.load(path)
        except record.InvalidClaim as exc:
            rows.append({"tool": tool["tool"], "state": "refuted", "claims": 0, "counts": {},
                         "why": [str(exc)]})
            continue
        summary = record.read(claims, skipped)
        rows.append({"tool": tool["tool"], "state": summary["state"], "claims": len(claims),
                     "counts": summary["counts"], "why": summary.get("why_incomplete") or []})
    return rows


def run(family_root, manifest=None, progress=None) -> dict:
    family_root = Path(family_root)
    manifest = load_manifest(manifest)
    grid, results, unverifiable, problems, failed, grid_state, stale = principles.run(family_root)
    counts = grid.counts()
    instruments = instruments_page.run(family_root)
    # The suites are independent checkouts, so they run side by side: one command a stranger types
    # should not take ten minutes because nine repositories are queued behind the slowest one.
    sets = claim_states(family_root, manifest)
    orphans = orphan_declarations(family_root, manifest)
    declarations = exercise_declarations(family_root, manifest)
    suites = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(run_suite, family_root, tool) for tool in manifest["tools"]]
        for future in futures:
            result = future.result()
            suites.append(result)
            if progress:
                progress(result)
    order = {tool["tool"]: i for i, tool in enumerate(manifest["tools"])}
    suites.sort(key=lambda s: order.get(s["tool"], 0))

    failed_cells = [f"{r}/{k}: {d}" for r, k, _s, ok, d in results if ok is False]
    broken_suites = [s for s in suites if s["state"] == "failed"]
    broken_setups = [s for s in suites if s["state"] == "setup failed"]
    missing = [s for s in suites if s["state"] in ("absent", "not run")]

    # A failed setup makes this exit 1, not 3, and that is deliberate: exit 3 is the record's
    # answer for "a check that could not run", and a broken setup taking that path would never
    # fail CI, which is how a green tick gets manufactured. The exit code is about the job; the
    # per-row state ("setup failed", with the setup's own exit code) is about whose fault it is.
    # Do not "fix" this by moving it to 3 without giving the job its own way to go red.
    refuted_sets = [s for s in sets if s["state"] == "refuted"]
    incomplete_sets = [s for s in sets if s["state"] == "incomplete"]
    if (failed_cells or broken_suites or broken_setups or refuted_sets or declarations["failed"]
            or declarations["setup_failed"] or instruments.state == "refuted"):
        state, code = "refuted", record.EXIT_REFUTED
    elif (counts["claimed"] or grid_state == "incomplete" or missing or incomplete_sets or orphans
          or declarations["unclaimed"] or declarations["unrun"]):
        state, code = "incomplete", record.EXIT_UNPROVEN
    else:
        state, code = "holds", record.EXIT_SUPPORTED

    return {
        "format": FORMAT,
        "state": state,
        "exit": code,
        "grid": {"state": grid_state, "counts": counts, "cells": sum(counts.values()),
                 "failed": failed_cells, "unverifiable": unverifiable, "skipped": grid.skipped()},
        "instruments": {"state": instruments.state, "reasons": instruments.reasons},
        "claim_sets": sets,
        "orphan_declarations": orphans,
        "declarations": declarations,
        "suites": suites,
        "tools": len(manifest["tools"]),
    }


def sentence(summary) -> str:
    """One line a stranger can act on."""
    g = summary["grid"]["counts"]
    cells = summary["grid"]["cells"]
    suites = summary["suites"]
    passed = sum(1 for s in suites if s["state"] == "passed")
    ran = sum(1 for s in suites if s["state"] in ("passed", "failed"))
    verdict = {
        "holds": "holds: every cell has a command behind it and every suite passes",
        "incomplete": (f"is incomplete: {g['met']} of {cells} cells are met by a command and "
                       f"{g['claimed']} rest on a sentence, so it does not hold yet"),
        "refuted": "is refuted: something in it is false",
    }[summary["state"]]
    if summary.get("orphan_declarations"):
        verdict += ("; declared and run by no grid cell: "
                    + ", ".join(summary["orphan_declarations"]))
    declarations = summary.get("declarations") or {}
    if declarations.get("failed") or declarations.get("setup_failed"):
        broken = declarations.get("failed", []) + declarations.get("setup_failed", [])
        verdict += f"; {len(broken)} declared command(s) do not do what their registry says"
    sets = summary.get("claim_sets") or []
    if sets:
        named = "; ".join(f"{s['tool']} {s['claims']} claims -> {s['state']}" for s in sets)
        verdict += f" (claim sets: {named})"
    setup_failed = [s["tool"] for s in suites if s["state"] == "setup failed"]
    if setup_failed:
        verdict += (f"; {len(setup_failed)} suite(s) never ran because their declared setup "
                    f"failed: {', '.join(setup_failed)}")
    return (f"the family {verdict}. {passed} of {ran} test suites that can run here pass"
            + (f", {len(suites) - ran} could not run and are named" if len(suites) > ran else ""))


def render(summary) -> list:
    g = summary["grid"]
    lines = [sentence(summary), ""]
    lines.append(f"  grid          {g['counts']['met']} met by a command, "
                 f"{g['counts']['claimed']} claimed on a quote, {g['counts']['missing']} missing, "
                 f"{g['cells']} cells  ->  {g['state']}")
    for item in g["skipped"]:
        lines.append(f"  not attempted {item['repo']:<26}{item['where']}")
    for f in g["failed"]:
        lines.append(f"  FAIL          {f}")
    for command_id in summary.get("orphan_declarations") or []:
        lines.append(f"  unclaimed id  {command_id}  declared, and no grid cell runs it")
    for why in (summary.get("declarations") or {}).get("failed") or []:
        lines.append(f"  FAIL          {why}")
    for why in (summary.get("declarations") or {}).get("setup_failed") or []:
        lines.append(f"  FAIL          {why}")
    for why in (summary.get("declarations") or {}).get("unrun") or []:
        lines.append(f"  not run       {why}")
    for s in summary.get("claim_sets") or []:
        c = s["counts"]
        lines.append(f"  claim set     {s['tool']:<26}{s['claims']:>3} claims, "
                     f"{c.get('supported', 0)} supported, {c.get('unproven', 0)} unproven, "
                     f"{c.get('refuted', 0)} refuted  ->  {s['state']}")
    lines.append(f"  instruments   {summary['instruments']['state']}")
    for reason in summary["instruments"]["reasons"]:
        lines.append(f"                {reason}")
    lines.append("  suites")
    for s in summary["suites"]:
        tail = f"  {s['last']}" if s["last"] else ""
        if s.get("setup") and s["state"] == "setup failed":
            tail = f"  setup exit {s['setup']['exit']}: {s['setup']['last']}"
        code = "" if s["exit"] is None else f" (exit {s['exit']})"
        lines.append(f"    {s['tool']:<26}{s['state']:<10}{code}{tail}")
    return lines
