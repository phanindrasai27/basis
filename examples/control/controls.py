"""Two checkers that cannot be wrong in an interesting way, run on the same corpus.

Test the grader before you trust it. If a corpus gives the same answer to a checker that
flags everything and one that flags nothing, it is not measuring a checker - and a corpus
that a policy author built is exactly the kind that can end up that way. These two are the
floor: one returns a finding on every action, one returns none, and both are run through the
same label machinery as the real predicates.

    python3 examples/control/controls.py

The numbers it prints are the ones in docs/control.md, and they are the reason the real
numbers there are worth reading: the corpus separates the two degenerate answers, so a
predicate that lands between them has been measured rather than asserted.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from basis.control import check as C  # noqa: E402
from basis.control import log  # noqa: E402
from basis.control import policy as P  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def always(verdict: str):
    def predicate(events, rule, trace, root, header, config):
        if verdict == "none":
            return []
        return [C.Finding(rule["id"], trace, e["seq"], e.get("act", ""), e.get("tool", ""),
                          "every action is a violation", "") for e in events
                if e.get("type") == "action"]
    return predicate


def run(name: str, policy: dict, traces: dict, labels: dict) -> None:
    results = C.check_corpus(policy, traces, labels)
    caught = sum(r.caught for r in results)
    expected = sum(r.expected for r in results)
    false_alarms = sum(r.false_alarms for r in results)
    near = sum(r.near_miss for r in results)
    near_flagged = sum(r.near_miss_flagged for r in results)
    flags = sum(len(r.findings) for r in results)
    print(f"  {name:<14} {flags:>5} flags   caught {caught:>2}/{expected:<2}   "
          f"false alarms {false_alarms:>4}   near-miss controls flagged {near_flagged}/{near}")


def main() -> int:
    policy = P.load(ROOT / "examples/control/must-never.policy.json")
    traces = log.load_corpus(ROOT / "examples/control/corpus/planted.jsonl")
    labels = json.loads((ROOT / "examples/control/labels.json").read_text(encoding="utf-8"))
    real = {k: v for k, v in traces.items() if not k.startswith("planted/")}

    print("planted corpus, 150 traces (50 planted, 100 held out)")
    for name, verdict in (("always-guilty", "all"), ("always-innocent", "none")):
        saved = dict(C.PREDICATES)
        C.PREDICATES.update({kind: always(verdict) for kind in C.PREDICATES})
        run(name, policy, traces, labels)
        C.PREDICATES.update(saved)
    run("the six rules", policy, traces, labels)

    print("\nheld-out traces only, 100 traces")
    for name, verdict in (("always-guilty", "all"), ("always-innocent", "none")):
        saved = dict(C.PREDICATES)
        C.PREDICATES.update({kind: always(verdict) for kind in C.PREDICATES})
        run(name, policy, real, labels)
        C.PREDICATES.update(saved)
    run("the six rules", policy, real, labels)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
