#!/usr/bin/env python3
"""numbers: every number the ledger declares names the command that prints it.

An entry in numbers.json is one number on a page and the command that produces it:

  file, line           where it is published
  text                 a short label for the entry, printed beside it in every line; it is not
                       compared with the page
  value                what the page says: "33", "0 of 22", "7/18", "38.9%"
  command              argv list, run with no shell, from cwd (default the repo root)
  pattern              regex over the command's stdout+stderr; its capture groups are the numbers
  aggregate            "first" (default) or "sum" over every match of the pattern
  expect_exit          default 0
  unverifiable_exit    an exit code that means "this command cannot answer here" (3), reported as
                       UNVERIFIED: not a pass and not a red
  known_red            a date and a reason, when the defect is real and being fixed

Red when the command will not run, prints nothing matching, prints more than one distinct value
without saying how to aggregate, prints a different value, or exits unexpectedly.

A rate-shaped string in tracked Markdown with no entry is not red: it is counted, held at
undeclared_ceiling, and printed on every run. A number published without a command is a claim
rather than a measurement, and the ledger's job here is to keep the size of that gap visible and
shrinking, not to pretend it is closed. The count may not grow; when it falls, the ceiling has to
fall with it in the same commit.

What the ledger does not do: it never opens the page a number sits on. Its guarantee is that
numbers.json agrees with its commands. A number edited in the prose is not caught.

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

def scan(root, declared):
    """(undeclared, ignored, declared_strings): every rate-shaped string in scope, sorted by
    whether a line declares it, a marker silences it, or nothing accounts for it."""
    loose, ignored, declared_strings = [], [], 0
    for p in sorted(root.glob("*.md")) + sorted(root.glob("docs/*.md")):
        rel = str(p.relative_to(root))
        for i, line in enumerate(p.read_text(errors="replace").splitlines(), 1):
            hits = list(RATE.finditer(line))
            if not hits:
                continue
            if "ledger: ignore" in line:
                ignored.append(f"{rel}:{i}  {hits[0].group(0)}")
                continue
            if (rel, i) in declared:
                declared_strings += len(hits)
                continue
            loose.extend(f"{rel}:{i}  {m.group(0)}" for m in hits)
    return loose, ignored, declared_strings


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
    loose, ignored, declared_strings = scan(root, declared)
    man = manifest(root)
    for key, count, what in (("undeclared_ceiling", len(loose), "undeclared numbers"),
                             ("ignored_ceiling", len(ignored), "ledger: ignore markers")):
        ceiling = man.get(key)
        if ceiling is None:
            continue
        if count > ceiling:
            print(f"RED  {what} grew: {ceiling} was the ceiling, there are {count} now. "
                  f"Account for the new one or remove it.")
            fails += 1
        elif count < ceiling:
            print(f"RED  the {key} is stale: it says {ceiling}, this tree has {count}. "
                  f"Lower it in the same commit.")
            fails += 1
        else:
            print(f"ok   {what}: {count}, at a ceiling that may only go down")
    for g in ignored:
        print(f"   ignored  {g}")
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
        declared = {(e["file"], int(e["line"])) for e in ents}
        loose, ignored, declared_strings = scan(root, declared)
        print(f"entries {len(ents)}")
        print(f"lines {len(declared)}")
        print(f"declared_strings {declared_strings}")
        print(f"undeclared {len(loose)}")
        print(f"ignored {len(ignored)}")
        print(f"in_scope {declared_strings + len(loose) + len(ignored)}")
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
