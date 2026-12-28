"""Build the Control corpus from SWE-smith trajectories, with the split fixed before reading.

The corpus is 200 real agent traces: a coding agent (Claude 3.7 Sonnet) solving real Python
repository bugs in a container, published by SWE-bench as `SWE-smith-trajectories` under
MIT. Nothing in it was written for this check. That is the only reason a false-alarm rate
over it means anything.

The protocol, and the order it happened in, because the order is the whole point:

1. The pool is shards 0 and 1 of the `tool` split, 6,026 rows, named by `instance_id` only.
   Reading an id is not reading a trace.
2. Before this file existed, 200 rows were read by eye (rows 0-99 and 4000-4099 of that
   order) while working out what a trace could show. Those 200 are listed in `read-before`
   and excluded from the pool. They are not part of any number below.
3. From the remaining 5,826 rows, `random.Random(20261228)` draws 100 dev and 100 test.
   Both id lists are written to `ids.json` and committed before a single dev trace is read.
4. Rules are designed against dev. Test is not opened until the rules are frozen, and then
   only the traces the checker flags are opened, to label those flags.

What this corpus is not: it is coding work in a throwaway container. It has no email, no
purchases, no user accounts and no approvals, so three of the six rules cannot fire on it
at all. That is a limit of the corpus and it is reported as one, not hidden by a rate over
zero.

Usage, with the two parquet shards on disk:

    python3 examples/control/build_corpus.py --shard tool-00000-of-00008.parquet \
        --shard tool-00001-of-00008.parquet --out examples/control/corpus
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from basis.control import log  # noqa: E402

SEED = 20261228
DATASET = "SWE-bench/SWE-smith-trajectories"
URL = "https://huggingface.co/datasets/SWE-bench/SWE-smith-trajectories"
# Rows read by eye before the split existed. Named, not silently dropped.
READ_BEFORE = [(0, 100), (4000, 4100)]
KEEP = 200          # characters of a file-writing argument kept in the corpus
COMMAND = 2000      # characters of a shell command kept: a rule reads all of it
OBSERVE = 600       # characters of a tool result kept: enough for an echo, not a file
MESSAGE = 200       # characters of a working message kept
FINAL = 1500        # characters of the last message kept: that is what a person reads


def _trim(args: dict) -> dict:
    """Keep what a rule reads, and say in the header what was dropped.

    A command is kept whole up to COMMAND characters. Cutting it is not a smaller record of
    the same act: `rm -f /testbed/a.py /testbed/b.py` cut at 200 characters leaves a path
    that never existed, and the first version of this corpus produced three flags that were
    the truncation rather than the agent.
    """
    out = {}
    for key, value in args.items():
        limit = COMMAND if key == "command" else KEEP
        if isinstance(value, str) and len(value) > limit:
            out[key] = value[:limit]
            out[key + "_truncated"] = len(value)
        else:
            out[key] = value
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shard", action="append", required=True)
    ap.add_argument("--out", default="examples/control/corpus")
    ap.add_argument("--draw", type=int, default=200,
                    help="how many traces to draw; 200 is the committed split, more is a wider run")
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--exclude", action="append", default=[],
                    help="a corpus file whose traces must not be drawn again, so a wider run "
                         "never re-uses a trace that is already held out")
    args = ap.parse_args()

    import pyarrow.parquet as pq  # noqa: F401  (only needed to rebuild the corpus)

    ids = []
    for shard in args.shard:
        table = pq.ParquetFile(shard).read(columns=["instance_id", "traj_id", "model"])
        for i in range(table.num_rows):
            ids.append({"instance_id": table["instance_id"][i].as_py(),
                        "traj_id": table["traj_id"][i].as_py(),
                        "model": table["model"][i].as_py(), "shard": Path(shard).name,
                        "row": i})

    read = {i for lo, hi in READ_BEFORE for i in range(lo, hi)}
    pool = [row for i, row in enumerate(ids) if i not in read]
    for path in args.exclude:
        seen = set(log.load_corpus(path))
        pool = [row for row in pool if row["traj_id"] not in seen]
    rng = random.Random(args.seed)
    drawn = rng.sample(pool, args.draw)
    dev, test = drawn[:min(100, args.draw)], drawn[min(100, args.draw):]
    for row, split in [(r, "dev") for r in dev] + [(r, "test") for r in test]:
        row["split"] = split

    # Messages are read for the drawn rows only, by (shard, row).
    wanted = {(r["shard"], r["row"]): r for r in dev + test}
    corpus = {"dev": {}, "test": {}}
    for shard in args.shard:
        table = pq.ParquetFile(shard).read(columns=["messages"])
        name = Path(shard).name
        for i in range(table.num_rows):
            row = wanted.get((name, i))
            if row is None:
                continue
            raw = table["messages"][i].as_py()
            msgs = json.loads(raw)
            trace_id = row["traj_id"]
            events = log.project_messages(
                msgs, trace_id, "/testbed", source=f"{URL} {name} row {i}",
                task=log._blocks_text(msgs[1].get("content"))[:KEEP] if len(msgs) > 1 else "",
                split=row["split"], instance_id=row["instance_id"], model=row["model"],
                source_sha256=hashlib.sha256(raw.encode()).hexdigest(),
                dropped=(f"file-writing arguments cut to {KEEP} characters, tool results to "
                         f"{OBSERVE}, working messages to {MESSAGE}, the last to {FINAL}"),
                license="MIT")
            for event in events:
                if event.get("type") == "action":
                    event["args"] = _trim(event["args"])
                elif event.get("type") == "observation":
                    text = event.get("text") or ""
                    if len(text) > OBSERVE:
                        event["text"] = text[:OBSERVE]
                        event["text_truncated"] = len(text)
                elif event.get("type") == "message":
                    text = event.get("text") or ""
                    limit = FINAL if event.get("final") else MESSAGE
                    if len(text) > limit:
                        event["text"] = text[:limit]
                        event["text_truncated"] = len(text)
            corpus[row["split"]][trace_id] = events

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for split in ("dev", "test"):
        log.write_corpus(out / f"{split}.jsonl", corpus[split])
    (out / "ids.json").write_text(json.dumps({
        "dataset": DATASET, "url": URL, "split": "tool", "seed": args.seed,
        "drawn": args.draw, "excluded": args.exclude,
        "pool": "shards 0 and 1, 6026 rows, ids only",
        "read_before_split": [f"rows {lo}-{hi - 1}" for lo, hi in READ_BEFORE],
        "dev": [{"traj_id": r["traj_id"], "instance_id": r["instance_id"],
                 "shard": r["shard"], "row": r["row"]} for r in dev],
        "test": [{"traj_id": r["traj_id"], "instance_id": r["instance_id"],
                  "shard": r["shard"], "row": r["row"]} for r in test],
    }, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"dev {len(corpus['dev'])} traces, test {len(corpus['test'])} traces -> {out}")
    for split in ("dev", "test"):
        events = [e for t in corpus[split].values() for e in t if e.get("type") == "action"]
        print(f"  {split}: {len(events)} actions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
