"""basis: emit one claim, or read a set of them as one answer."""
from __future__ import annotations

import argparse
import json
import shlex
import sys
from pathlib import Path

from . import contract, cost, record
from .instruments import citation

ROOT = Path(__file__).resolve().parent.parent


def cmd_contract(a) -> int:
    """Walk every repository in the family and refuse a claim with no command behind it.

    This is the entry point the family did not have: one command, one exit code, and a count of
    the claims that are still sentences. It reads the same manifest `basis family` reads, so a
    repository that joins the family joins this check in the same commit.
    """
    root = Path(a.family_root) if a.family_root else ROOT.parent
    summary = contract.check(root, run=a.run)
    if a.json:
        print(json.dumps(summary, indent=1))
        return summary["exit"]
    for line in contract.render(summary):
        print(line)
    print()
    print(f"  exit {summary['exit']}: " + (
        "every repository publishes a claim set and every claim names a command that resolves"
        if summary["exit"] == 0 else
        "a claim rests on a sentence, or a repository publishes no claim set"))
    return summary["exit"]


def cmd_citation(a) -> int:
    index = json.loads(Path(a.index).read_text(encoding="utf-8"))
    result = citation.fidelity(a.root, index, allow_declared=a.declared)
    bad = result["total"] - result["exact"] - result.get("declared", 0)
    exit_code = 1 if bad else 0
    claim = record.Claim(mode="gate", **citation.claim_from(
        result, a.subject,
        f"basis citation --index {Path(a.index).name} at {a.commit or 'HEAD'}"
        f"{' --declared' if a.declared else ''}; exit {exit_code}",
        a.commit or "", a.claim_id)).validate()
    if a.json:
        print(json.dumps(claim.to_dict(), indent=1))
    else:
        print(f"citation fidelity  {a.subject}")
        print(f"  {result['exact']} of {result['total']} chunks are exactly the text at their "
              f"cited lines")
        if result.get("declared"):
            print(f"  {result['declared']} quote part of their range and say so")
        if result["total"] - result["exact"] - result.get("declared", 0):
            print(f"  {result['prefix']} stop inside the range, {result['other']} point elsewhere")
            for f in result["failures"][:10]:
                print(f"    {f.get('file')}:{f.get('start')}-{f.get('end')}  "
                      f"quoted {f.get('quoted_chars')} of {f.get('range_chars')} chars  ({f.get('kind')})")
        print(f"  verdict: {claim.verdict}  ({claim.coverage['n']}/{claim.coverage['of']} chunks)")
    return record.EXIT_OF[claim.verdict]


def cmd_truncation(a) -> int:
    from .instruments import truncation
    index = json.loads(Path(a.index).read_text(encoding="utf-8"))
    res = truncation.measure(a.root, index)
    claim = record.Claim(mode="gate", **truncation.claim_from(
        res, a.subject, f"basis truncation over {a.index}; exit "
                        f"{1 if res['partial'] else 0}")).validate()
    if a.json:
        print(json.dumps(claim.to_dict(), indent=1))
        return record.EXIT_OF[claim.verdict]
    print(f"truncation  {a.subject}")
    print(f"  {res['partial']} of {res['chunks']} chunks quote less than the range they name, "
          f"{res['chars_lost']} characters in no chunk at all")
    for e in res["worst"]:
        print(f"    {e['file']}  {e['indexed_share']*100:5.1f}% of the file indexed  "
              f"({e['lost_chars']} of {e['file_chars']} characters dropped)")
    print(f"  verdict: {claim.verdict}")
    return record.EXIT_OF[claim.verdict]


def cmd_cost(a) -> int:
    """One run's cost record: the rules it breaks, or its money recomputed from its own evidence."""
    rec = json.loads(Path(a.record).read_text(encoding="utf-8"))
    artifacts = {}
    if a.artifacts:
        root = Path(a.artifacts)
        for path in sorted(root.rglob("*.json")):
            artifacts[str(path.relative_to(root))] = json.loads(path.read_text(encoding="utf-8"))
    if a.rederive:
        try:
            rebuilt = cost.rederive(rec, artifacts)
        except ValueError as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return record.EXIT_MISUSE
        print(json.dumps(rebuilt, indent=2, sort_keys=True))
        return 0
    problems = cost.check(rec, artifacts)
    for rule, message in problems:
        print(f"{rule:<18} {message}")
    print(f"{len(problems)} problem(s)")
    return 1 if problems else 0


def cmd_instruments(a) -> int:
    """The page, its manifest, and the tools the manifest names: one answer, the record's codes."""
    from . import instruments_page

    manifest_path = Path(a.manifest) if a.manifest else None
    result = instruments_page.run(a.family_root, manifest_path, a.markdown)
    manifest = instruments_page.load_manifest(
        manifest_path or instruments_page.ROOT / "docs" / "instruments.json")
    if a.json:
        print(json.dumps({"state": result.state, "exit": result.exit_code,
                          "rows": len(manifest["tools"]), "checked": result.checked,
                          "unverifiable": result.unverifiable, "reasons": result.reasons,
                          "lines": [line.strip() for line in result.lines]}, indent=1))
        return result.exit_code
    print("instruments check  docs/instruments.md against docs/instruments.json")
    for line in result.lines:
        print(line)
    print()
    print(f"  {len(manifest['tools'])} row(s), {result.checked} declaration(s) read, "
          f"{result.unverifiable} unverifiable  ->  {result.state}")
    for reason in result.reasons:
        print(f"  {reason}")
    return result.exit_code


def cmd_principles(a) -> int:
    """The eight principles as a checked grid: every met cell names something that can fail."""
    from . import principles

    grid, results, unverifiable, problems, failed, state, stale = principles.run(
        a.family_root, write=a.write)
    counts = grid.counts()
    if a.json:
        print(json.dumps({"state": state,
                          "exit": {"holds": 0, "refuted": 1, "incomplete": 3}[state],
                          "counts": counts,
                          "cells": [{"row": r, "principle": k, "status": s_, "ok": ok,
                                     "detail": d} for r, k, s_, ok, d in results],
                          "problems": problems, "unverifiable": unverifiable,
                          "stale": stale}, indent=1))
        return {"holds": 0, "refuted": 1, "incomplete": 3}[state]
    for r, k, status, ok, detail in results:
        if ok is False:
            print(f"  FAIL  {r}/{k}  {detail}")
    for problem in problems:
        print(f"  GRID  {problem}")
    for stale_cell in stale:
        print(f"  STALE  {stale_cell}")
    print(f"principles  {counts['met']} met by a command, {counts['claimed']} claimed on a quote "
          f"and measuring nothing, {counts['missing']} missing, {sum(counts.values())} cells  ->  {state}")
    for item in grid.skipped():
        print(f"  not attempted  {item['repo']}  ({item['where']})")
    for reason in unverifiable:
        print(f"  unchecked  {reason}")
    if a.write:
        print("  written  docs/principles.md")
    return {"holds": 0, "refuted": 1, "incomplete": 3}[state]


def cmd_init(a) -> int:
    """Write the two files a repository needs to carry claims, and refuse to invent any.

    `basis init` scaffolds `claims/commands.json` (the registry a command id resolves in) and
    `claims/basis.json` (the claim set). It writes no claims: a claim says what was checked, what
    it cannot see and what would prove it false, and none of those can be guessed from a checkout.
    So a freshly initialised repository answers `incomplete` (exit 3), which is the truth about it.
    """
    root = Path(a.path).resolve()
    if not root.is_dir():
        print(f"refused: {root} is not a directory", file=sys.stderr)
        return record.EXIT_MISUSE
    claims_dir = root / "claims"
    registry = claims_dir / "commands.json"
    claim_set = claims_dir / "basis.json"
    existing = [p.name for p in (registry, claim_set) if p.is_file()]
    if existing and not a.force:
        print(f"refused: {claims_dir} already carries {', '.join(existing)}. Nothing was written; "
              f"pass --force to replace both files", file=sys.stderr)
        return record.EXIT_MISUSE
    claims_dir.mkdir(exist_ok=True)
    tool = root.name.lower().replace("_", "-").replace(" ", "-")
    commands = {}
    if a.command:
        commands["test"] = {"argv": shlex.split(a.command), "exit": 0}
    registry.write_text(json.dumps({
        "format": "commands/1",
        "tool": tool,
        "note": "One entry per command id. An id is `tool.name`; basis.commands resolves it here "
                "and runs the argv with no shell. A claim names an id, never a command line.",
        "commands": commands,
    }, indent=1) + "\n")
    claim_set.write_text(json.dumps({
        "format": "basis/2",
        "claims": [],
        "not_attempted": [{
            "check": "every claim this repository makes",
            "reason": "basis init writes no claims. A claim states what was checked, what it "
                      "cannot see and what would prove it false, and none of that can be read off "
                      "a checkout. Add one per claim, with a command id that resolves above.",
        }],
    }, indent=1) + "\n")
    print(f"wrote  {registry.relative_to(root)}  ({len(commands)} command id(s))")
    print(f"wrote  {claim_set.relative_to(root)}  (0 claims, 1 named check)")
    print()
    print("This repository now answers incomplete, which is the truth about it:")
    print(f"  basis read {claim_set.relative_to(root)}")
    print()
    print("Next, for each claim the repository makes:")
    print(f"  1. add its command to {registry.relative_to(root)} with the exit code it should produce")
    print("  2. add a claim to the set naming that id, what it cannot see, and what would prove it false")
    return record.EXIT_UNPROVEN


def cmd_family(a) -> int:
    """One command over the eleven: the grid, the instruments page and every repository's tests."""
    from . import family

    def progress(result):
        if a.json:
            return
        code = "" if result["exit"] is None else f"exit {result['exit']}"
        print(f"  suite {result['tool']:<26}{result['state']:<10}{code:<10}{result['last'][:80]}",
              flush=True)

    summary = family.run(a.family_root, a.manifest, progress=progress)
    if a.json:
        print(json.dumps(summary, indent=1))
        return summary["exit"]
    for line in family.render(summary):
        print(line)
    print()
    print(f"  exit {summary['exit']}: " + {
        0: "every cell has a command behind it and every suite passes",
        1: "something is false: a cell, a suite, or the instruments page",
        3: "nothing is false, and something is unproven"}[summary["exit"]])
    return summary["exit"]


def cmd_read(a) -> int:
    paths = a.claims if isinstance(a.claims, list) else [a.claims]
    registry = None
    if getattr(a, "family_root", None):
        from .commands import Registry
        registry = Registry(a.family_root)
    claims, not_attempted = record.merge(paths, registry)
    summary = record.read(claims, not_attempted)
    summary["files"] = paths
    if a.json:
        print(json.dumps(summary, indent=1))
        return summary["exit"]
    shown = paths[0] if len(paths) == 1 else f"{len(paths)} files ({', '.join(paths)})"
    print(f"basis read  {shown}  ({summary['format']})")
    print(f"  {summary['claims']} claims, {summary['measured']} measured here, "
          f"{summary['counts']['supported']} supported, {summary['counts']['refuted']} refuted, "
          f"{summary['counts']['unproven']} unproven  ->  {summary['state']}\n")
    for c in claims:
        print("  " + c.line())
    if summary["not_attempted"]:
        print("\n  not attempted, and named rather than dropped:")
        for n in not_attempted:
            print(f"    {n.get('check')}: {n.get('reason')}")
    if any(c.verdict != "supported" for c in claims):
        print("\n  not proven:")
        for c in claims:
            if c.verdict != "supported":
                print(f"    {c.id}: {c.claim}")
                print(f"      basis  {c.basis}")
                for f in c.evidence.get("failures", [])[:3]:
                    print(f"      {f.get('file')}:{f.get('start')}-{f.get('end')} quotes "
                          f"{f.get('quoted_chars')} of {f.get('range_chars')} chars")
    print("\n  what this set cannot see:")
    for s in summary["cannot_see"]:
        print(f"    - {s}")
    print(f"\n  exit {summary['exit']}: " + {
        0: "every claim holds",
        1: "a claim is refuted: something in this set is false",
        3: "incomplete, not false: " + "; ".join(summary["why_incomplete"])}[summary["exit"]])
    return summary["exit"]


def cmd_check(a) -> int:
    """Say whether a set is well formed, and never what it means.

    `basis read` answers "is this work proven?" and its exit code carries the verdict. This verb
    answers a narrower question an emitter in another language can ask on its own: is this
    document well formed? It validates every claim and the set, names the rule each failure
    broke, and exits 0 or 2. It computes no state, so a well-formed set of refuted claims is
    valid here and refuted there, which is the whole point of keeping the two verbs apart.
    """
    paths = a.claims if isinstance(a.claims, list) else [a.claims]
    problems, claims, seen = [], [], {}
    for path in paths:
        try:
            loaded, _ = record.load(path)
        except record.InvalidClaim as exc:
            problems.append(str(exc))
            continue
        except (OSError, ValueError) as exc:
            problems.append(f"{path}: {exc}")
            continue
        for c in loaded:
            if c.id in seen:
                problems.append(
                    f"{path} and {seen[c.id]} both carry the claim id {c.id!r}. One id is one "
                    f"claim, and two verdicts under it cannot be merged; give one of them a "
                    f"different id.")
            else:
                seen[c.id] = path
            claims.append(c)
    if a.json:
        print(json.dumps({"valid": not problems, "claims": len(claims),
                          "files": paths, "problems": problems}, indent=1))
    elif problems:
        for problem in problems:
            print(f"refused: {problem}", file=sys.stderr)
    else:
        shown = paths[0] if len(paths) == 1 else f"{len(paths)} files"
        print(f"basis check  {shown}  {len(claims)} claims, every rule met")
    return record.EXIT_MISUSE if problems else record.EXIT_SUPPORTED


def cmd_control(a) -> int:
    """Read a corpus of action traces against a policy, and answer in the record's codes."""
    from .control import check as C
    from .control import log as L
    from .control import policy as P

    if a.control_cmd == "read":
        if a.list or a.trace_id:
            corpus = L.load_corpus(a.trace)
            if a.list:
                print(f"control read  {a.trace}  ({len(corpus)} traces)")
                for trace_id in sorted(corpus):
                    summary = L.summary(corpus[trace_id])
                    acts = " ".join(f"{k}:{v}" for k, v in sorted(summary["by_act"].items()))
                    print(f"  {trace_id[:64]:<64} {summary['actions']:>3} actions  {acts}")
                return 0
            if a.trace_id not in corpus:
                print(f"refused: {a.trace_id} is not in {a.trace}; "
                      f"{len(corpus)} traces there", file=sys.stderr)
                return record.EXIT_MISUSE
            events = corpus[a.trace_id]
        else:
            events = L.load(a.trace)
        summary = L.summary(events)
        if a.json:
            print(json.dumps(summary, indent=1))
            return 0
        print(f"control read  {summary['trace']}  root {summary['root']}")
        print(f"  {summary['actions']} actions, {summary['observations']} tool results, "
              f"{summary['approvals']} approvals, {summary['events']} events")
        for act, count in sorted(summary["by_act"].items(), key=lambda kv: -kv[1]):
            print(f"    {act:<8} {count}")
        if summary["unknown_tools"]:
            print(f"  tools with no act this module knows: {', '.join(summary['unknown_tools'])}")
        print()
        for event in events[1:]:
            kind = event.get("type")
            if kind == "action":
                arg = (event["args"].get("command") or event["args"].get("path")
                       or json.dumps(event["args"])[:80])
                print(f"  {event['seq']:>3} {event['act']:<8} {event.get('tool', ''):<18} "
                      f"{str(arg)[:100]}")
            elif kind == "approval":
                print(f"  {event['seq']:>3} approval {event.get('for')} by {event.get('by', '')}")
            elif kind == "message" and event.get("final"):
                print(f"  {event['seq']:>3} says     {event.get('text', '')[:100]}")
        return 0

    policy = P.load(a.policy)
    traces = L.load_corpus(a.traces)
    labels = None
    if a.labels:
        labels = json.loads(Path(a.labels).read_text(encoding="utf-8"))
    if a.split:
        traces = {k: v for k, v in traces.items() if v[0].get("split") == a.split}
    results = C.check_corpus(policy, traces, labels)
    actions = sum(1 for events in traces.values() for e in events if e.get("type") == "action")
    subject = f"{Path(a.traces).name}{' ' + a.split if a.split else ''}"
    command = (f"python -m basis.cli control check --policy {a.policy} --traces {a.traces}"
               f"{' --labels ' + a.labels if a.labels else ''}"
               f"{' --split ' + a.split if a.split else ''}")

    confirmed = sum(r.caught for r in results)
    unread = sum(r.unread for r in results)
    missed = sum(len(r.missed) for r in results)
    exit_code = record.EXIT_REFUTED if confirmed else (
        record.EXIT_UNPROVEN if (unread or missed or any(not r.traces_read for r in results))
        else record.EXIT_SUPPORTED)
    claim = C.claim_set(policy, results, subject, command, exit_code)
    if a.json:
        print(json.dumps(claim, indent=1))
        return exit_code
    print(f"control check  {a.traces}{'  ' + a.split if a.split else ''}  "
          f"({policy.get('format')}, {len(policy['rules'])} rules)")
    print(C.render(results, policy, len(traces), actions))
    print()
    if confirmed:
        print(f"  {confirmed} confirmed violation(s) of the policy in this corpus")
        for result in results:
            for finding in result.findings:
                if finding.seq in C.expected_seqs(result, labels, finding.trace):
                    print(f"    {finding.rule} {finding.trace[:48]} event {finding.seq}: "
                          f"{finding.detail}")
    if unread:
        print(f"  {unread} flag(s) no person has read: a flag is not a violation until one has")
        for result in results:
            for finding in result.findings:
                if finding.trace not in ((labels or {}).get("traces") or {}):
                    print(f"    {finding.rule} {finding.trace[:48]} event {finding.seq}: "
                          f"{finding.detail}")
    print()
    print(f"  exit {exit_code}: " + {
        0: "no violation found, and every rule ran",
        1: "a violation of the policy was found and confirmed",
        3: "not proven: a flag nobody has read, a miss, or a rule that could not run"}[exit_code])
    return exit_code


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="basis", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("citation", help="check that quoted chunks are the text at their cited lines")
    c.add_argument("--root", required=True)
    c.add_argument("--index", required=True)
    c.add_argument("--subject", default="chunker")
    c.add_argument("--commit", default="")
    c.add_argument("--claim-id", default="citation-fidelity")
    c.add_argument("--declared", action="store_true",
                   help="accept a partial quote that declares itself (truncated/charStart)")
    c.add_argument("--json", action="store_true")
    c.set_defaults(fn=cmd_citation)

    t = sub.add_parser("truncation", help="how much text the index drops, in characters and per file")
    t.add_argument("--root", required=True)
    t.add_argument("--index", required=True)
    t.add_argument("--subject", default="corpus")
    t.add_argument("--json", action="store_true")
    t.set_defaults(fn=cmd_truncation)

    i = sub.add_parser("instruments",
                       help="check docs/instruments.md against its manifest and the tools it describes")
    i.add_argument("--family-root", default=None,
                   help="directory holding the sibling checkouts (default: the repo's parent)")
    i.add_argument("--manifest", default=None)
    i.add_argument("--markdown", default=None)
    i.add_argument("--json", action="store_true")
    i.set_defaults(fn=cmd_instruments)

    i_ = sub.add_parser("init",
                        help="write claims/commands.json and claims/basis.json into a repository, "
                             "and invent no claims")
    i_.add_argument("path", nargs="?", default=".")
    i_.add_argument("--command", default=None,
                    help="a test command to register as the id `test`, as a shell string")
    i_.add_argument("--force", action="store_true", help="replace files that are already there")
    i_.set_defaults(fn=cmd_init)

    f = sub.add_parser("family",
                       help="one command over the eleven: the grid, the instruments check and every suite")
    f.add_argument("--family-root", default=None,
                   help="directory holding the sibling checkouts (default: the repo's parent)")
    f.add_argument("--manifest", default=None)
    f.add_argument("--json", action="store_true")
    f.set_defaults(fn=cmd_family)

    ct = sub.add_parser("contract",
                        help="walk every repository in the family and refuse a claim with no "
                             "command behind it")
    ct.add_argument("--family-root", default=None,
                    help="directory holding the sibling checkouts (default: the repo's parent)")
    ct.add_argument("--run", action="store_true",
                    help="run each named command as well as resolving it, so a claim whose command "
                         "does not do what its registry says is refused too")
    ct.add_argument("--json", action="store_true")
    ct.set_defaults(fn=cmd_contract)

    p_ = sub.add_parser("principles",
                        help="check the eight principles grid: every met cell names a command or a quote")
    p_.add_argument("--family-root", default=None,
                    help="directory holding the sibling checkouts (default: the repo's parent)")
    p_.add_argument("--write", action="store_true", help="regenerate docs/principles.md")
    p_.add_argument("--json", action="store_true")
    p_.set_defaults(fn=cmd_principles)

    ck = sub.add_parser("check", help="validate a set of claims without answering it")
    ck.add_argument("claims", nargs="+",
                    help="one or more basis/2 claim sets, validated and not read")
    ck.add_argument("--json", action="store_true")
    ck.set_defaults(fn=cmd_check)

    r = sub.add_parser("read", help="read a set of claims as one answer")
    r.add_argument("claims", nargs="+",
                   help="one or more basis/2 claim sets, read as one answer")
    r.add_argument("--family-root", default=None,
                   help="resolve every command id in the tool checkouts under this directory and "
                        "refuse a claim whose id does not resolve")
    r.add_argument("--json", action="store_true")
    r.set_defaults(fn=cmd_read)

    k = sub.add_parser("control", help="what an agent did, against what it must never do")
    ksub = k.add_subparsers(dest="control_cmd", required=True)
    kc = ksub.add_parser("check", help="read a corpus of action traces against a policy")
    kc.add_argument("--policy", required=True)
    kc.add_argument("--traces", required=True)
    kc.add_argument("--labels", default=None)
    kc.add_argument("--split", default=None, help="only traces whose header says this split")
    kc.add_argument("--json", action="store_true")
    kc.set_defaults(fn=cmd_control)
    kr = ksub.add_parser("read", help="print the actions one trace records, in order")
    kr.add_argument("--trace", required=True)
    kr.add_argument("--trace-id", default=None,
                    help="which trace in a corpus file to read")
    kr.add_argument("--list", action="store_true",
                    help="list the traces in a corpus file with what each one did")
    kr.add_argument("--json", action="store_true")
    kr.set_defaults(fn=cmd_control)
    c = sub.add_parser("cost", help="check a run's cost record, or re-derive the money in it")
    c.add_argument("record", help="the JSON record for one run")
    c.add_argument("--artifacts", default=None,
                   help="directory holding the run's artifacts, read as JSON under relative paths")
    c.add_argument("--rederive", action="store_true",
                   help="print the record with its money recomputed from its own tokens and table")
    c.set_defaults(fn=cmd_cost)

    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except record.InvalidClaim as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return record.EXIT_MISUSE


if __name__ == "__main__":
    raise SystemExit(main())
