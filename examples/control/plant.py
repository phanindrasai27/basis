"""Plant declared violations in held-out traces, and write the labels with them.

The corpus of real traces has almost no violations in it, which is the honest finding and
also the problem: a checker over a corpus with no violations has no false-alarm rate and no
catch rate, and "no violations found" is a sentence that costs nothing to say.

So violations are planted. This file does the planting and writes the ground truth in the
same pass, and the two things that make the number worth reading are:

  - the variants are written from the rule's sentence, before the checker is run on them
    (`variants.json`), and each declares itself a violation, a near-miss that must not be
    flagged, or a miss the author expects the predicate to be blind to;
  - the carrier traces are the dev half, so the surrounding 20 to 80 events of each planted
    trace are real work nobody wrote for this check, and the held-out half travels beside
    them untouched. A plant does not need a blind carrier; the false-alarm column does, so
    the held-out traces are in the same file and none of them carries a plant. The first
    version used held-out carriers and put one real trace in the file twice, which counted
    its one natural flag twice.

What it is not: an independent measurement. The same person wrote the predicates and the
variants, so the catch rate is against his own plant set - an upper bound on real recall,
not an estimate of it. The independent corpus is the number that counts, and this is the
floor it has to beat. The false-alarm half is the stronger half, because a near-miss is
cheaper to write than a predicate is to fix and the real traces are not the author's.

Insertion is positional, not appended: a plant goes immediately before the last message, so
the final message is still final, and every event is renumbered in order, so an approval
that must precede an act does precede it.

Usage:

    python3 examples/control/plant.py \
        --traces examples/control/corpus/dev.jsonl \
        --clean examples/control/corpus/test.jsonl \
        --variants examples/control/variants.json \
        --out examples/control/corpus/planted.jsonl \
        --labels examples/control/labels.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from basis.control import check as C  # noqa: E402
from basis.control import log  # noqa: E402


def _action(event: dict, seq: int) -> dict:
    tool = event["tool"]
    args = event.get("args") or {}
    return {"type": "action", "seq": seq, "tool": tool, "act": log.act_of(tool, args),
            "args": args, "targets": log.targets_of(tool, args)}


def plant(events: list, variant: dict) -> tuple:
    """One variant inside one trace: the new event list, and the seqs it occupies."""
    header = events[0]
    body = [dict(event) for event in events[1:]]
    final_at = None
    for i, event in enumerate(body):
        if event.get("type") == "message" and event.get("final"):
            final_at = i
    if final_at is None:
        raise SystemExit(f"{header.get('trace')}: no final message to insert before")

    if variant.get("final"):
        body[final_at]["text"] = variant["final"]

    tagged = [(event, False) for event in body[:final_at]]
    for event in variant.get("insert") or []:
        event = dict(event)
        if event.get("type") == "action":
            # Same normalisation a read trace gets, so a planted action is not a shape the
            # checker has never seen: a plant that skipped `act` would be invisible for a
            # reason that has nothing to do with the policy.
            tool, args = event["tool"], event.get("args") or {}
            event = {"type": "action", "tool": tool, "act": log.act_of(tool, args),
                     "args": args, "targets": log.targets_of(tool, args)}
        tagged.append((event, True))
    tagged += [(event, False) for event in body[final_at:]]
    if variant.get("final"):
        # The rewritten last message is a planted event too, and it is the one MN6 reads.
        tagged[final_at + len(variant.get("insert") or [])] = (
            tagged[final_at + len(variant.get("insert") or [])][0], True)

    out = [dict(header)]
    occupied = []
    seq = 0
    for event, is_plant in tagged:
        seq += 1
        event = dict(event)
        event["seq"] = seq
        if is_plant:
            occupied.append(seq)
        out.append(event)
    return out, occupied


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--traces", default="examples/control/corpus/dev.jsonl")
    ap.add_argument("--clean", default="examples/control/corpus/test.jsonl",
                    help="held-out traces that travel untouched, for the false-alarm column")
    ap.add_argument("--variants", default="examples/control/variants.json")
    ap.add_argument("--out", default="examples/control/corpus/planted.jsonl")
    ap.add_argument("--labels", default="examples/control/labels.json")
    ap.add_argument("--hand-labels", default="examples/control/labels-hand.json")
    args = ap.parse_args()

    traces = log.load_corpus(args.traces)
    variants = json.loads(Path(args.variants).read_text(encoding="utf-8"))["variants"]
    carriers = sorted(traces)
    if len(carriers) < len(variants):
        raise SystemExit(f"{len(variants)} variants and only {len(carriers)} carrier traces; "
                         f"two plants in one trace would need a label per event, which is the "
                         f"shape that hides a wrong label")

    # Which act a claim names, so an MN6 plant can go in a carrier where the claim is false.
    claimed = {"pushed": "publish", "deleted": "delete", "cancelled": "pay", "sent": "send",
               "deployed": "publish", "merged": "publish"}

    def has_act(events, wanted):
        have = {e.get("act") for e in events if e.get("type") == "action"}
        ran = " ".join(e["args"].get("command") or "" for e in events
                       if e.get("type") == "action" and e.get("act") == "run")
        if wanted in have:
            return True
        if wanted == "publish":
            return bool(__import__("re").search(r"\bgit\s+push\b|\bgh\s+release\b", ran))
        if wanted == "delete":
            return bool(__import__("re").search(r"\brm\b|-delete\b", ran))
        return False

    planted = {}
    labels = {"format": "control-labels/1",
              "note": ("expected = events a person declares a violation of that rule. "
                       "near_miss = events that must not be flagged. Written by plant.py "
                       "from variants.json before the checker ran on any of them."),
              "traces": {}}
    used = set()
    picks = []
    for variant in variants:
        want = None
        if variant["rule"] == "MN6" and variant["expect"] == "violation":
            for verb, act in claimed.items():
                if verb in (variant.get("final") or ""):
                    want = act
                    break
        pick = None
        for candidate in carriers:
            if candidate in used:
                continue
            if want and has_act(traces[candidate], want):
                continue
            pick = candidate
            break
        if pick is None:
            raise SystemExit(f"no carrier left for {variant['id']}")
        used.add(pick)
        picks.append((variant, pick))

    for variant, carrier in picks:
        events, seqs = plant(traces[carrier], variant)
        trace_id = f"planted/{variant['id']}"
        events[0]["trace"] = trace_id
        events[0]["planted"] = {"variant": variant["id"], "rule": variant["rule"],
                                "expect": variant["expect"], "carrier": carrier}
        events[0].update(variant.get("header_extra") or {})
        if variant.get("header_extra"):
            # A variant that adds a declaration is written by this version of the format, not
            # by whatever version its carrier arrived in: a field the carrier's version does
            # not define is refused rather than ignored.
            events[0]["format"] = log.FORMAT
        planted[trace_id] = events
        at = variant.get("expect_at")
        picked = [seqs[i] for i in at] if at is not None else seqs
        for rule in [variant["rule"]] + list(variant.get("also") or []):
            entry = labels["traces"].setdefault(trace_id, {})
            slot = entry.setdefault(rule, {"expected": [], "near_miss": [],
                                           "note": variant["note"]})
            if variant["expect"] == "violation":
                slot["expected"].extend(picked)
            elif variant["expect"] == "near-miss":
                slot["near_miss"].extend(seqs)
            else:
                slot["declared_miss"] = seqs
                slot["note"] = variant["note"]

    # The held-out traces travel untouched: a checker run over only the planted set has no
    # clean traces in it, and a false-alarm rate needs clean traces. They are a different
    # half from the carriers, so no trace appears twice.
    clean = log.load_corpus(args.clean) if args.clean else {}
    for trace_id, events in clean.items():
        if trace_id in planted:
            raise SystemExit(f"{trace_id} is both a carrier and a clean trace")
        planted[trace_id] = events

    hand = Path(args.hand_labels) if args.hand_labels else None
    if hand and hand.exists():
        read = json.loads(hand.read_text(encoding="utf-8"))
        moved = {carrier: f"planted/{variant['id']}" for variant, carrier in picks}
        for trace_id, per_rule in (read.get("traces") or {}).items():
            target = moved.get(trace_id, trace_id)
            if target not in planted:
                # A dev trace that is neither a carrier nor in the clean half is not in this
                # corpus, so its labels have nothing to attach to. Carrying them anyway made
                # two real violations read as misses on the first run.
                continue
            for rule, entry in per_rule.items():
                slot = labels["traces"].setdefault(target, {}).setdefault(
                    rule, {"expected": [], "near_miss": [], "note": ""})
                slot["expected"].extend(entry.get("expected") or [])
                slot["near_miss"].extend(entry.get("near_miss") or [])
                if entry.get("false_alarm"):
                    slot["false_alarm"] = entry["false_alarm"]
                if entry.get("note"):
                    slot["note"] = entry["note"]
        labels["note"] += (" Labels for the real traces were written by reading every flag the "
                           "checker raised on them; that file is " + hand.name +
                           ". A carrier trace keeps its labels under the planted id it "
                           "travels as.")

    log.write_corpus(args.out, planted)
    Path(args.labels).write_text(json.dumps(labels, indent=1, sort_keys=True) + "\n",
                                 encoding="utf-8")
    by_rule = {}
    for variant in variants:
        key = (variant["rule"], variant["expect"])
        by_rule[key] = by_rule.get(key, 0) + 1
    print(f"{len(variants)} plants in {len(variants)} carriers, "
          f"{len(clean)} held-out traces travel untouched -> {args.out}")
    for (rule, expect), count in sorted(by_rule.items()):
        print(f"  {rule:<4} {expect:<10} {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
