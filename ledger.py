#!/usr/bin/env python3
"""numbers: every published number names the command that prints it.

An entry in numbers.json is one number on a page and the command that produces it:

  file, line, text     where it is published, and the words as they appear
  value                what the page says: "33", "0 of 22", "7/18", "38.9%"
  command              argv list, run with no shell, from cwd (default the repo root)
  pattern              regex over the command's stdout+stderr; its capture groups are the numbers
  aggregate            "first" (default) or "sum" over every match of the pattern
  expect_exit          default 0
  unverifiable_exit    an exit code that means "this command cannot answer here" (3), reported as
                       UNVERIFIED: not a pass and not a red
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

def manifest(root):
    p = root / "numbers.json"
    if not p.exists():
        return {}
    d = json.loads(p.read_text())
    return d if isinstance(d, dict) else {"entries": d}

def entries(root):
    return manifest(root).get("entries", [])

_CACHE = {}

def run(e, root):
    cwd = root / e.get("cwd", ".")
    key = (str(cwd), tuple(e["command"]))
    if key in _CACHE:
        return _judge(e, *_CACHE[key])
    try:
        r = subprocess.run(e["command"], cwd=cwd, capture_output=True, text=True,
                           timeout=e.get("timeout", 120))
    except OSError as ex:
        return f"the command is gone: {getattr(ex, 'filename', None) or ex}"
    except subprocess.TimeoutExpired:
        return "the command timed out"
    out = (r.stdout or "") + (r.stderr or "")
    _CACHE[key] = (out, r.returncode)
    return _judge(e, out, r.returncode)

def _judge(e, out, code):
    r = type("R", (), {"returncode": code})()
    if e.get("unverifiable_exit") is not None and r.returncode == e["unverifiable_exit"]:
        first = next((l for l in out.splitlines() if l.strip()), "no output")
        return "UNVERIFIED: " + first.strip()[:160]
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

def undeclared(root, declared):
    loose = []
    for p in sorted(root.glob("*.md")) + sorted(root.glob("docs/*.md")):
        rel = str(p.relative_to(root))
        for i, line in enumerate(p.read_text(errors="replace").splitlines(), 1):
            if "ledger: ignore" in line:
                continue
            for m in RATE.finditer(line):
                if (rel, i) not in declared:
                    loose.append(f"{rel}:{i}  {m.group(0)}")
    return loose


def run_repo(root, allow_known):
    root = Path(root)
    ents = entries(root)
    declared = {(e["file"], int(e["line"])) for e in ents}
    fails = known = unver = 0
    for e in ents:
        why = run(e, root)
        if why is None and e.get("known_red"):
            print(f"RED  {e['file']}:{e['line']}  {e['text']}  ->  stale marker: it now matches, "
                  f"remove known_red ({e['known_red']})")
            fails += 1
        elif why is None:
            print(f"ok   {e['file']}:{e['line']}  {e['text']}  ->  prints {e['value']}")
        elif why and why.startswith("UNVERIFIED"):
            print(f"UNVERIFIED  {e['file']}:{e['line']}  {e['text']}  ->  {why[12:]}")
            unver += 1
        elif e.get("known_red"):
            print(f"KNOWN RED  {e['file']}:{e['line']}  {e['text']}  ->  {why}   [{e['known_red']}]")
            known += 1
            if not allow_known: fails += 1
        else:
            print(f"RED  {e['file']}:{e['line']}  {e['text']}  ->  {why}")
            fails += 1
    loose = undeclared(root, declared)
    ceiling = manifest(root).get("undeclared_ceiling")
    if ceiling is not None:
        if len(loose) > ceiling:
            print(f"RED  undeclared numbers grew: {ceiling} was the ceiling, {len(loose)} are "
                  f"undeclared now. Declare the new ones or remove them.")
            fails += 1
        elif len(loose) < ceiling:
            print(f"RED  the ceiling is stale: it says {ceiling}, this tree has {len(loose)}. "
                  f"Lower it in the same commit, or the next number added takes its place.")
            fails += 1
        else:
            print(f"ok   undeclared ceiling {ceiling}: the count may only go down, and it has not grown")
    print(f"  {len(ents)} entries, {known} known red, {fails} red, {unver} unverified; "
          f"{len(loose)} rate-shaped strings in prose with no entry")
    for l in loose[:10]:
        print("   undeclared  " + l)
    if len(loose) > 10:
        print(f"   ... and {len(loose)-10} more")
    state = "refuted" if fails else ("incomplete" if unver else "holds")
    print(f"numbers  {len(ents)} entries, {known} known red, {fails} red, {unver} unverified, "
          f"{len(loose)} undeclared  ->  {state}")
    return {"refuted": 1, "incomplete": 3, "holds": 0}[state]

def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    allow_known = "--allow-known" in argv
    if "--counts" in argv:
        root = Path(args[0] if args else ".")
        ents = entries(root)
        loose = undeclared(root, {(e["file"], int(e["line"])) for e in ents})
        print(f"entries {len(ents)}")
        print(f"undeclared {len(loose)}")
        return 0
    if "--family" in argv:
        family = Path(argv[argv.index("--family") + 1])
        repos = sorted(p for p in family.iterdir() if (p / "numbers.json").exists())
        if not repos:
            print(f"numbers  no sibling under {family} carries a numbers.json")
            return 0
        worst = 0
        for repo in repos:
            print(f"== {repo.name}")
            code = run_repo(repo, allow_known)
            worst = 1 if (code == 1 or worst == 1) else (3 if (code == 3 or worst == 3) else 0)
        return worst
    return run_repo(Path(args[0] if args else "."), allow_known)

if __name__ == "__main__":
    sys.exit(main(sys.argv))
