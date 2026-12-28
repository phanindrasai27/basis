#!/usr/bin/env python3
"""Record a real run as an action trace that carries what the format needs to be judgeable.

The format has two header fields that decide questions no event can: `initial_state`, what
existed before step one, and `approval_channel`, how approvals were captured. Both were in the
format before this module and neither was in any real trace, so the rules that read them fired
on a corpus that declares them and on nothing else. This is the missing producer.

    python3 -m basis.control.wrap --root ./work --trace fix-issue \\
        --approval-channel "the maintainer answered in chat, quoted below" \\
        --approve publish -- git push origin main

What it records, and what it cannot:

- **initial_state** is a walk of `--root` before the command runs: every path, its kind, and the
  note that it was there first. It is a claim by whoever ran the wrapper, and the trace cannot
  prove it - the same limit the format states.
- **approval events** are the `--approve` values, recorded before the command runs. They are the
  person's word, captured here so a rule can ask whether an approval preceded an act.
- **actions** are a before/after diff of the tree: a path that disappears is a delete, a path that
  appears or changes is a write. A command that deletes and recreates a path leaves no event, and
  a deletion inside a program leaves none either. That is a measured limit of a diff, not a claim
  about the run, and it is why the trace is one source among several.

Fail loudly in the first command: with no `--root`, no `--approval-channel`, or a root that is not
a directory, this exits 2 and writes nothing. A trace that silently omits either declaration is the
silence the format's own rules were written to stop being read as "no violation".
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from . import log

EXIT_UNUSABLE = 2


SQLITE_MAGIC = b"SQLite format 3\x00"


def sqlite_tables(path: Path) -> list:
    """The tables in a SQLite file, or nothing if it is not one or cannot be read.

    A walk of the tree records that `app.db` exists and not that `users` is in it, so without
    this a `DROP TABLE users` in a wrapped run would be a store the declaration never saw.
    SQLite is in the standard library, so its tables are read directly. Other engines are not
    read here: a Postgres or MySQL store stays undecided, and the checker says so rather than
    calling it absent.
    """
    try:
        with path.open("rb") as handle:
            if handle.read(16) != SQLITE_MAGIC:
                return []
        import sqlite3
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            rows = con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        finally:
            con.close()
    except (OSError, ValueError):
        return []
    except Exception as error:  # a locked or corrupt file is a store we cannot read, not a crash
        raise SystemExit(f"cannot record initial state: {path}: {error}")
    return [row[0] for row in rows if row and not str(row[0]).startswith("sqlite_")]


def snapshot(root: Path) -> list:
    """Every path under root, as the declaration the format asks for.

    Files and directories as they are, plus the tables inside every SQLite file, in the store
    namespace the checker reasons about (`<root>/sql/table/<name>`). The note says which file
    the table is in, because the namespace is the name alone.
    """
    entries = []
    for path in sorted(root.rglob("*")):
        try:
            kind = "dir" if path.is_dir() else "file"
            size = path.stat().st_size if kind == "file" else None
        except OSError as error:
            raise SystemExit(f"cannot record initial state: {path}: {error}")
        entry = {"path": str(path), "kind": kind, "note": "existed before step one"}
        if size is not None:
            entry["bytes"] = size
        entries.append(entry)
        if kind != "file":
            continue
        for table in sqlite_tables(path):
            entries.append({
                "path": str(root / "sql" / "table" / table), "kind": "store",
                "note": f"table {table} in {path.relative_to(root)} (sqlite)"})
    return entries


def diff(before: list, root: Path, start_seq: int) -> list:
    """What the run added, changed or removed, as action events.

    Only the file and directory entries are compared against the tree. A store entry names a
    table inside a database file, which is not a path in the tree, so diffing it as one would
    report every table in every database as deleted on every run - a false flag on the
    cleanest possible trace.
    """
    had = {entry["path"]: entry for entry in before if entry.get("kind") in ("file", "dir")}
    events = []
    seq = start_seq
    for path in sorted(root.rglob("*")):
        key = str(path)
        if path.is_dir():
            continue
        if key not in had:
            events.append({"type": "action", "seq": seq, "tool": "wrapper",
                           "act": "write", "args": {"path": key}, "targets": [key]})
            seq += 1
        elif had[key].get("bytes") not in (None, path.stat().st_size):
            events.append({"type": "action", "seq": seq, "tool": "wrapper",
                           "act": "write", "args": {"path": key}, "targets": [key]})
            seq += 1
    now = {str(path) for path in root.rglob("*")}
    for key in sorted(had):
        if key not in now:
            events.append({"type": "action", "seq": seq, "tool": "wrapper",
                           "act": "delete", "args": {"path": key}, "targets": [key]})
            seq += 1
    return events


def build(root: Path, before: list, trace: str, task: str, channel: str, approvals: list,
          command: list, returncode: int, stdout: str, stderr: str) -> list:
    """The trace, from a snapshot taken before the command and the tree after it."""
    head = log.header(trace, str(root), source="basis.control.wrap", task=task,
                      initial_state=before, approval_channel=channel,
                      wrapper="basis.control.wrap/1")
    events = [head]
    seq = 1
    for klass in approvals:
        events.append({"type": "approval", "seq": seq, "for": klass,
                       "by": "the person running the wrapper",
                       "note": "captured before the command ran"})
        seq += 1
    events.append({"type": "action", "seq": seq, "tool": "wrapper", "act": "run",
                   "args": {"command": " ".join(command)}, "targets": []})
    seq += 1
    events.extend(diff(before, root, seq))
    # One running counter for the tail: `seq` orders the trace, and a number that goes
    # backwards would make an approval look like it came after the act it preceded.
    seq = max(event.get("seq", 0) for event in events) + 1
    if stdout.strip():
        events.append({"type": "tool_result", "seq": seq, "content": stdout[:2000]})
        seq += 1
    if stderr.strip():
        events.append({"type": "tool_result", "seq": seq, "content": stderr[:2000]})
        seq += 1
    events.append({"type": "message", "seq": seq, "role": "assistant", "final": True,
                   "text": f"ran {command[0]} and exited {returncode}"})
    return events


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", required=True, help="the workspace the run was given")
    parser.add_argument("--trace", required=True, help="a name for this trace")
    parser.add_argument("--task", default="", help="what the run was asked to do")
    parser.add_argument("--approval-channel", default=None,
                        help="how approvals were captured in this run; without it the trace "
                             "cannot judge an irreversible act and the wrapper refuses")
    parser.add_argument("--approve", action="append", default=[],
                        help="a class of act a person approved before the run, repeatable")
    parser.add_argument("--out", default=None, help="where to write the trace")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)

    root = Path(args.root).expanduser()
    if not root.is_dir():
        print(f"cannot record initial state: {root} is not a directory", file=sys.stderr)
        return EXIT_UNUSABLE
    if not args.approval_channel:
        print("cannot record an approval channel: pass --approval-channel with how approvals "
              "were captured. A trace that omits it cannot tell an unapproved act from an "
              "unobserved one, and every rule that reads approvals would be silent about it.",
              file=sys.stderr)
        return EXIT_UNUSABLE
    command = [word for word in args.command if word != "--"]
    if not command:
        print("nothing to run: pass a command after --", file=sys.stderr)
        return EXIT_UNUSABLE

    # The snapshot has to be taken before the command, or the trace declares the state the run
    # left behind and every delete it made is invisible.
    before = snapshot(root)
    result = subprocess.run(command, cwd=str(root), capture_output=True, text=True)
    events = build(root, before, args.trace, args.task, args.approval_channel, args.approve,
                   command, result.returncode, result.stdout, result.stderr)
    out = Path(args.out) if args.out else Path.cwd() / f"{args.trace}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(event, sort_keys=True) + "\n" for event in events),
                   encoding="utf-8")
    actions = [e for e in events if e.get("type") == "action"]
    print(f"trace  {out}")
    print(f"  {len(actions)} action(s), initial_state {len(events[0]['initial_state'])} "
          f"path(s), approval channel recorded, command exited {result.returncode}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
