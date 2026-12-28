#!/usr/bin/env python3
"""Turn one row of another project's eval run into a transcript precedent can read.

The eval we use (`marciopuga/cog`) stores, per question: the tool calls the agent made,
the answer it gave, and whether the project's own grader called it correct. It does not
store what the tools returned, so the evidence has to come from the corpus those tools
read - which that repository also publishes. The converter follows the citation in the
answer (`(Source: memory/work/entities.md)`) to find it, because that is the passage the
answer claims to rest on, and a case built on any other passage would be a different case.

Usage:
    python3 walkthrough/trace_to_messages.py /path/to/cog 1 > run.jsonl
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

CITE = re.compile(r"\(Source:\s*`?([^`)\s]+)`?[.,;]?\s*\)")


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    root, case_id = Path(argv[1]), int(argv[2])
    questions = {q["id"]: q for q in json.loads((root / "eval" / "questions.json").read_text())}
    rows = [json.loads(line) for line in
            (root / "eval" / "results-v2.jsonl").read_text().splitlines() if line.strip()]
    row = next((r for r in rows if r["id"] == case_id), None)
    if row is None:
        print(f"no row {case_id} in eval/results-v2.jsonl", file=sys.stderr)
        return 2
    question = questions[case_id]
    answer = row["answer"]

    cited = CITE.search(answer)
    if not cited:
        print("the answer names no source, so there is no passage to build the case on",
              file=sys.stderr)
        return 2
    # The eval reads a disposable copy of examples/memory, so `memory/x` is `examples/memory/x`.
    source = cited.group(1)
    path = root / "examples" / source
    if not path.exists():
        print(f"the answer cites {source}, which is not in the checkout at {path}", file=sys.stderr)
        return 2

    messages = [
        {"role": "user", "content": question["q"]},
        {"role": "tool", "name": source, "content": path.read_text()},
        {"role": "assistant", "content": answer},
    ]
    for message in messages:
        print(json.dumps(message))
    print(json.dumps({"role": "note", "content":
                      f"cog eval row {case_id}: {row.get('tool_calls')} tool calls, "
                      f"grader correct={row.get('correct')}"}), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
