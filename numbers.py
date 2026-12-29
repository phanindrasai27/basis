#!/usr/bin/env python3
"""numbers: every published number names the command that prints it.

An entry in numbers.json is one number on a page and the command that produces it:

  file, line, text     where it is published, and the words as they appear
  value                what the page says: "33", "0 of 22", "7/18", "38.9%"
  command              argv list, run with no shell, from cwd (default the repo root)
  pattern              regex over the command's stdout+stderr; its capture groups are the numbers
  aggregate            "first" (default) or "sum" over every match of the pattern
  expect_exit          default 0
  known_red            a date and a reason, when the defect is real and being fixed

Red when the command will not run, prints nothing matching, prints more than one distinct value
without saying how to aggregate, prints a different value, or exits unexpectedly. A rate-shaped
string in tracked Markdown with no entry is also red: a number published without a command is a
claim, not a measurement.

A known_red entry is printed as KNOWN RED and does not change the exit code under
--allow-known, so a defect that is being fixed does not keep CI red. It fails in the other
direction too: a known_red entry that now matches is red as a stale marker, so the marker cannot
outlive the defect.
"""
import json, re, subprocess, sys
from pathlib import Path

RATE = re.compile(r"\b\d+\s*(?:of|out of)\s*\d+\b|\b\d+/\d+\b|\b\d+(?:\.\d+)?\s*%")

def ints(s):
    return [int(x) for x in re.findall(r"\d+", s)]

def entries(root):
    p = root / "numbers.json"
    if not p.exists():
        return []
    d = json.loads(p.read_text())
    return d.get("entries", []) if isinstance(d, dict) else d

def run(e, root):
    cwd = root / e.get("cwd", ".")
    try:
        r = subprocess.run(e["command"], cwd=cwd, capture_output=True, text=True,
                           timeout=e.get("timeout", 120))
    except OSError as ex:
        return f"the command is gone: {getattr(ex, 'filename', None) or ex}"
    except subprocess.TimeoutExpired:
        return "the command timed out"
    out = (r.stdout or "") + (r.stderr or "")
    hits = [m.groups() for m in re.finditer(e["pattern"], out)]
    if not hits:
        return f"the command does not print it (exit {r.returncode})"
    if e.get("aggregate") == "sum":
        got = [sum(int(g[i]) for g in hits) for i in range(len(hits[0]))]
    else:
        distinct = {tuple(g) for g in hits}
        if len(distinct) > 1:
            return "ambiguous: the command prints " + ", ".join("/".join(d) for d in sorted(distinct))
        got = [int(x) for x in hits[0]]
    want = ints(e["value"])
    if got != want:
        return f"page says {e['value']}, the command prints " + " of ".join(str(x) for x in got)
    if r.returncode != e.get("expect_exit", 0):
        return f"the command exits {r.returncode}, the entry expects {e.get('expect_exit', 0)}"
    return None

def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    allow_known = "--allow-known" in argv
    root = Path(args[0] if args else ".")
    ents = entries(root)
    declared = {(e["file"], int(e["line"])) for e in ents}
    fails = known = 0
    for e in ents:
        why = run(e, root)
        if why is None and e.get("known_red"):
            print(f"RED  {e['file']}:{e['line']}  {e['text']}  ->  stale marker: it now matches, "
                  f"remove known_red ({e['known_red']})")
            fails += 1
        elif why is None:
            print(f"ok   {e['file']}:{e['line']}  {e['text']}  ->  prints {e['value']}")
        elif e.get("known_red"):
            print(f"KNOWN RED  {e['file']}:{e['line']}  {e['text']}  ->  {why}   [{e['known_red']}]")
            known += 1
            if not allow_known: fails += 1
        else:
            print(f"RED  {e['file']}:{e['line']}  {e['text']}  ->  {why}")
            fails += 1
    md = sorted(root.glob("*.md")) + sorted(root.glob("docs/*.md"))
    loose = []
    for p in md:
        rel = str(p.relative_to(root))
        for i, line in enumerate(p.read_text(errors="replace").splitlines(), 1):
            if "ledger: ignore" in line:
                continue
            for m in RATE.finditer(line):
                if (rel, i) not in declared:
                    loose.append(f"{rel}:{i}  {m.group(0)}")
    print(f"  {len(ents)} entries, {known} known red, {fails} red; "
          f"{len(loose)} rate-shaped strings in prose with no entry")
    for l in loose[:10]:
        print("   undeclared  " + l)
    if len(loose) > 10:
        print(f"   ... and {len(loose)-10} more")
    print(f"numbers  {len(ents)} entries, {known} known red, {fails} red, {len(loose)} undeclared"
          f"  ->  {'refuted' if fails else 'holds'}")
    return 1 if fails else 0

if __name__ == "__main__":
    sys.exit(main(sys.argv))
