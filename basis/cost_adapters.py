"""The documented translation from trueline's cost record into the record `basis.cost` reads.

This is a reference adapter, not the way the guard works. `basis.cost` reads one schema, and the
emitter is the side that conforms to it; this file exists because trueline's `trueline-cost/1`
record predates that schema and is still the only real cost record in this family. It is here so
the translation is written down, testable and reviewable, rather than living in a scratch file
somebody ran once.

    python3 -m basis.cli cost run.json      # a record in basis's schema
    basis.cost_adapters.from_trueline(record, prices)   # the same run, from trueline's

What it does, and what it refuses to do:

- every provenance is copied, never inferred: counted stays counted, estimated stays estimated,
  and not_measured stays not_measured with its reason;
- nothing is converted across units. A row priced per minute stays per minute, and a row priced
  per million tokens stays per million; the schema carries `per` for that;
- only the price row the record names is used. A table's other rows are not carried over, because
  a row a run did not use says nothing about that run;
- trueline's counted token count is a claim about its own code path ("no arm contacts a metered
  endpoint"), so it maps to `about: "run"` and traces to the record. A count that came from a
  provider would have to be mapped to `about: "world"` with an artifact, and this adapter cannot
  invent that.

What it cannot translate, and says so instead of guessing: the latency ratios in `per_unit` (they
are not cost ratios and the schema has no slot for them), the prose in each `basis` field beyond
the quantities' `why`, and anything the record did not capture at all.
"""
from __future__ import annotations

RATIOS = {
    "questions passing per dollar": ("per_dollar", ["quality", "dollars"]),
    "questions passing per review minute": ("per_review_minute", ["quality", "review_minutes"]),
}


def from_trueline(record: dict, prices: dict) -> dict:
    """One `trueline-cost/1` record and its `trueline-prices/1` table, as a basis cost record."""
    if record.get("format") != "trueline-cost/1":
        raise ValueError("this adapter reads trueline-cost/1, not %r" % record.get("format"))
    run = record.get("run") or {}
    quantities = record.get("quantities") or {}
    tokens = quantities.get("tokens") or {}
    dollars = quantities.get("dollars") or {}
    review = quantities.get("review_minutes") or {}

    row = None
    if dollars.get("price_row"):
        row = next((r for r in (prices.get("rows") or [])
                    if r.get("sku") == dollars["price_row"]), None)
    mapped = {
        "run": run.get("record"),
        "run_at": run.get("recorded_at"),
        "priced_on": run.get("priced_on") or dollars.get("price_checked_on"),
        "price_table": {"rows": []},
        "quantities": {
            "tokens": {"value": tokens.get("value"), "unit": "tokens", "sku": None,
                       "provenance": tokens.get("provenance"), "about": "run"},
            "dollars": {"value": dollars.get("value"),
                        "provenance": dollars.get("provenance"),
                        "why": dollars.get("why")},
            "review_minutes": {"value": review.get("value"),
                               "provenance": review.get("provenance"),
                               "why": review.get("why")},
        },
        "quality": {"value": (record.get("quality") or {}).get("recall"),
                    "provenance": (record.get("quality") or {}).get("provenance")},
        "ratios": {},
    }
    if tokens.get("provenance") == "counted":
        # a counted quantity has to say where the number is; trueline's is in the record
        mapped["quantities"]["tokens"]["in_record"] = "quantities.tokens.value"
    if row:
        mapped["price_table"]["rows"].append({
            "sku": row["sku"], "unit": row.get("unit"), "usd": row.get("usd"),
            "per": row.get("per", 1), "source": row.get("source"),
            "checked_on": row.get("checked_on")})
    if dollars.get("billed_minutes") is not None and row:
        mapped["quantities"]["wall_minutes"] = {
            "value": dollars["billed_minutes"], "unit": row.get("unit"), "sku": row["sku"],
            "provenance": "estimated",
            "why": "the billed minutes were supplied to the tool, not read from a bill artifact",
        }
    for item in record.get("not_measured") or []:
        target = RATIOS.get(item.get("ratio"))
        if target:
            mapped["ratios"][target[0]] = {"value": None, "provenance": "not_measured",
                                           "why": item.get("why"), "inputs": target[1]}
    return mapped
