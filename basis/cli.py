"""basis: emit one claim, or read a set of them as one answer."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import record
from .instruments import citation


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


def cmd_read(a) -> int:
    paths = a.claims if isinstance(a.claims, list) else [a.claims]
    claims, not_attempted = record.merge(paths)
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

    r = sub.add_parser("read", help="read a set of claims as one answer")
    r.add_argument("claims", nargs="+",
                   help="one or more basis/2 claim sets, read as one answer")
    r.add_argument("--json", action="store_true")
    r.set_defaults(fn=cmd_read)

    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except record.InvalidClaim as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return record.EXIT_MISUSE


if __name__ == "__main__":
    raise SystemExit(main())
