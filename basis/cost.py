"""What a run cost, with its provenance, and the ways that stops being a measurement.

The Optimize question is "can a cheaper model do the same job", and the number a reader wants is
quality per dollar. Both halves are easy to report and hard to mean. A price table with no date is
a price that changes under the reader; a token count marked counted that nobody can find in the
run is a constant with a label on it; and a ratio between a measured quality and an estimated cost
is arithmetic, not a measurement, however many decimal places it is printed to.

This module is the guard for that figure, not the instrument that produces it. `check` reads one
record and returns the rules it breaks; `rederive` recomputes the money from the record's own
tokens and its dated table, so a reader who does not trust the field can reproduce it. Neither
writes anything, and neither knows how the run was made.

A record is one JSON object:

    {
      "run": "optimize-01",
      "run_at": "2026-12-28T09:00:00Z",
      "model": "gpt-x",
      "price_table": {
        "date": "2026-12-01",
        "source": "the vendor's pricing page, fetched 2026-12-01",
        "models": {"gpt-x": {"input_per_mtok": 2.5, "output_per_mtok": 10.0}}
      },
      "tokens": {
        "input": {"value": 120000, "provenance": "counted",
                  "artifact": "artifacts/usage.json", "path": "usage.input_tokens"},
        "output": {"value": 4000, "provenance": "counted",
                   "artifact": "artifacts/usage.json", "path": "usage.output_tokens"}
      },
      "cost_usd": {"value": 0.34, "provenance": "counted"},
      "quality": {"value": 0.82, "provenance": "measured"},
      "per_dollar": {"value": 2.41, "provenance": "counted"}
    }

`artifacts` is the run's artifact index: relative path -> the parsed artifact. A quantity marked
`counted` has to name the file it was read from and the path inside it, and the number there has to
be the number in the record, so a counted figure that is really a constant in the code is refused.
"""
from __future__ import annotations

import re

DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CENT = 0.005


def _dig(artifact, path):
    """The value at a dotted path inside an artifact, or None if it is not there."""
    node = artifact
    for step in path.split("."):
        if not isinstance(node, dict) or step not in node:
            return None
        node = node[step]
    return node


def price_table(record):
    """The record's dated price table, or a refusal. There is no default date.

    A table without a date is refused rather than dated today: prices move, and a figure whose
    price is whatever the clock said is a figure no reader can reproduce. A table dated after the
    run is refused for the same reason in the other direction - it cannot have priced work done
    before it existed.
    """
    table = record.get("price_table") or {}
    date = table.get("date")
    if not isinstance(date, str) or not DATE.match(date.strip()):
        raise ValueError(
            "%s: the price table carries no date (%r). A cost without the date of the prices it "
            "used cannot be compared with any other cost, and is not defaulted to today"
            % (record.get("run", "?"), date))
    if not (table.get("source") or "").strip():
        raise ValueError("%s: the price table does not say where the prices came from"
                         % record.get("run", "?"))
    run_at = (record.get("run_at") or "")[:10]
    if run_at and date > run_at:
        raise ValueError(
            "%s: the price table is dated %s, after the run on %s, so it cannot have priced it"
            % (record.get("run", "?"), date, run_at))
    model = record.get("model")
    prices = (table.get("models") or {}).get(model)
    if not prices:
        raise ValueError("%s: the price table has no row for the model %r the run names"
                         % (record.get("run", "?"), model))
    for side in ("input_per_mtok", "output_per_mtok"):
        if not isinstance(prices.get(side), (int, float)):
            raise ValueError("%s: the price table's %s is not a number for %r"
                             % (record.get("run", "?"), side, model))
    return table


def money(record, table=None):
    """The cost the record's own token counts and dated table produce, in dollars."""
    table = table or price_table(record)
    prices = table["models"][record["model"]]
    tokens = record.get("tokens") or {}
    total = 0.0
    for side, price in (("input", prices["input_per_mtok"]), ("output", prices["output_per_mtok"])):
        total += float((tokens.get(side) or {}).get("value") or 0) / 1e6 * float(price)
    return total


def check(record, artifacts):
    """Every rule this record breaks, as (rule, message). An empty list is a record that holds."""
    problems = []

    def refuse(rule, message):
        problems.append((rule, message))

    table = None
    try:
        table = price_table(record)
    except ValueError as e:
        refuse("table-date", str(e))

    for side in ("input", "output"):
        quantity = (record.get("tokens") or {}).get(side) or {}
        if quantity.get("provenance") != "counted":
            continue
        artifact, path = quantity.get("artifact"), quantity.get("path")
        if not artifact or not path:
            refuse("counted-traceable",
                   "%s: %s tokens are marked counted and name no artifact, so the number cannot "
                   "be found in the run" % (record.get("run", "?"), side))
            continue
        found = _dig(artifacts.get(artifact), path)
        if found is None:
            refuse("counted-traceable",
                   "%s: %s tokens are marked counted, and %s has nothing at %s"
                   % (record.get("run", "?"), side, artifact, path))
        elif found != quantity.get("value"):
            refuse("counted-traceable",
                   "%s: %s tokens say %r and %s holds %r at %s"
                   % (record.get("run", "?"), side, quantity.get("value"), artifact, found, path))

    cost = record.get("cost_usd") or {}
    counted_tokens = all((record.get("tokens") or {}).get(side, {}).get("provenance") == "counted"
                         for side in ("input", "output"))
    if cost.get("provenance") == "counted" and not counted_tokens:
        refuse("cost-provenance",
               "%s: the cost is marked counted and a token count behind it is not, so the money "
               "rests on an estimate" % record.get("run", "?"))
    if table is not None:
        expected = money(record, table)
        reported = cost.get("value")
        if not isinstance(reported, (int, float)):
            refuse("cost-reproduces", "%s: the cost is not a number (%r)"
                   % (record.get("run", "?"), reported))
        elif abs(float(reported) - expected) > CENT:
            refuse("cost-reproduces",
                   "%s: the record says $%.4f and its own tokens at the %s prices come to $%.4f"
                   % (record.get("run", "?"), float(reported), table["date"], expected))

    per_dollar = record.get("per_dollar") or {}
    quality = record.get("quality") or {}
    if per_dollar:
        counted_sides = (quality.get("provenance") == "counted"
                         and cost.get("provenance") == "counted")
        if per_dollar.get("provenance") == "counted" and not counted_sides:
            refuse("ratio-provenance",
                   "%s: quality per dollar is marked counted, and its quality (%s) or its cost "
                   "(%s) is not counted; a ratio is only as counted as its weakest side"
                   % (record.get("run", "?"), quality.get("provenance"), cost.get("provenance")))
        elif per_dollar.get("provenance") not in ("counted", "estimated"):
            refuse("ratio-provenance",
                   "%s: quality per dollar is marked %r; it is counted or estimated"
                   % (record.get("run", "?"), per_dollar.get("provenance")))
    return problems


def rederive(record, artifacts):
    """The record with its money recomputed from its tokens and dated table.

    This is the stranger's test: everything it reads is in the record or in the artifacts, so
    running it against a record someone else wrote reproduces the figure or shows that it cannot
    be reproduced. `per_dollar` is recomputed the same way when the record carries one.
    """
    table = price_table(record)
    rebuilt = dict(record)
    rebuilt["cost_usd"] = dict(record.get("cost_usd") or {}, value=round(money(record, table), 4))
    if record.get("per_dollar"):
        quality = (record.get("quality") or {}).get("value")
        cost = rebuilt["cost_usd"]["value"]
        rebuilt["per_dollar"] = dict(record["per_dollar"],
                                     value=round(float(quality) / cost, 4) if cost else None)
    return rebuilt
