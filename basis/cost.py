"""What a run cost, with its provenance, and the ways that stops being a measurement.

The Optimize question is "can a cheaper model do the same job", and the number a reader wants is
quality per dollar. Both halves are easy to report and hard to mean. A price row with no date is a
price that changes under the reader; a count marked counted that nobody can find is a constant with
a label on it; and a ratio between a measured quality and an estimated cost is arithmetic, not a
measurement, however many decimal places it is printed to.

This module is the guard for that figure, not the instrument that produces it. `check` reads one
record and returns the rules it breaks; `rederive` recomputes the money from the record's own
quantities and its dated rows, so a reader who does not trust the field can reproduce it. Neither
writes anything, and neither knows how the run was made.

The schema is shaped by the first real record it met (trueline's `trueline-cost/1`, December 2026),
which is why quantities are keyed by name and unit rather than being tokens-in and tokens-out, why
`not_measured` is a provenance rather than a missing field, and why the price table is rows with a
date each rather than one table with one date.

    {
      "run": "optimize-01",
      "run_at": "2026-12-18T16:25:03",
      "priced_on": "2026-12-18",
      "price_table": {"rows": [
        {"sku": "runner-minute", "unit": "minute", "usd": 0.006, "per": 1,
         "source": "https://example/pricing", "checked_on": "2026-12-01"}
      ]},
      "quantities": {
        "wall_minutes": {"value": 3, "unit": "minute", "sku": "runner-minute",
                         "provenance": "counted", "about": "run",
                         "in_record": "latency.wall_ms"},
        "tokens": {"value": 0, "unit": "tokens", "sku": null,
                   "provenance": "counted", "about": "run",
                   "in_record": "quantities.tokens.value"},
        "dollars": {"value": 0.018, "provenance": "counted"},
        "review_minutes": {"value": null, "provenance": "not_measured",
                           "why": "no run record can know the minutes a person spent reading it"}
      },
      "quality": {"value": 1.0, "provenance": "counted"},
      "ratios": {"per_dollar": {"value": 55.6, "provenance": "counted",
                                "inputs": ["quality", "dollars"]}}
    }

Three provenances, never blurred: `counted` (read from the record or from an artifact),
`estimated` (supplied as an estimate, with `why`), and `not_measured` (no number exists, and a null
is not a zero).

A counted quantity says what it is about, because that decides what can evidence it:

- `about: "run"` is a claim about this run's own behaviour - how many calls the code made, how long
  the scoring took. It may trace to a field of the record (`in_record`, a dotted path whose value
  must equal the quantity's) or to an artifact.
- `about: "world"` is a claim about something outside the run - tokens billed, dollars spent,
  minutes invoiced. It must trace to an artifact (`artifact` and `path`), never to the record: the
  record asserting a number about a provider is the constant-with-a-label this guard exists to
  refuse.

`artifacts` is the run's artifact index: relative path -> the parsed artifact.
"""
from __future__ import annotations

import re

DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CENT = 0.005
PROVENANCE = ("counted", "estimated", "not_measured")


def _dig(node, path):
    """The value at a dotted path, or None if it is not there."""
    for step in path.split("."):
        if not isinstance(node, dict) or step not in node:
            return None
        node = node[step]
    return node


def _date(value):
    return value.strip() if isinstance(value, str) and DATE.match(value.strip()) else None


def price_rows(record):
    """The record's price rows by sku, and the rules they break."""
    rows, problems = {}, []
    table = record.get("price_table") or {}
    for row in table.get("rows") or []:
        sku = row.get("sku")
        if not sku:
            problems.append(("table-date", "%s: a price row names no sku" % record.get("run", "?")))
            continue
        rows[sku] = row
        if not _date(row.get("checked_on")):
            problems.append(("table-date",
                             "%s: the row for %r carries no checked_on date (%r). A cost without "
                             "the date of the prices it used cannot be compared with any other "
                             "cost, and is not defaulted to today"
                             % (record.get("run", "?"), sku, row.get("checked_on"))))
        if not (row.get("source") or "").strip():
            problems.append(("table-date", "%s: the row for %r does not say where the price came "
                                           "from" % (record.get("run", "?"), sku)))
        if not isinstance(row.get("usd"), (int, float)):
            problems.append(("table-date", "%s: the row for %r has no numeric price"
                                           % (record.get("run", "?"), sku)))
    if not (record.get("priced_on") or "").strip():
        problems.append(("table-date",
                         "%s: the record does not say which day it priced the run (%r). It is not "
                         "defaulted to today, and a run priced by another day's prices is not a "
                         "counted cost" % (record.get("run", "?"), record.get("priced_on"))))
    elif not _date(record["priced_on"]):
        problems.append(("table-date", "%s: priced_on is not a date (%r)"
                                       % (record.get("run", "?"), record["priced_on"])))
    return rows, problems


def priced(record, rows):
    """The quantities a price row covers, as (name, quantity, row, dollars)."""
    out = []
    for name, quantity in (record.get("quantities") or {}).items():
        sku = quantity.get("sku")
        if not sku or sku not in rows:
            continue
        row = rows[sku]
        value = quantity.get("value")
        if quantity.get("provenance") != "counted" and quantity.get("provenance") != "estimated":
            out.append((name, quantity, row, None))
            continue
        if not isinstance(value, (int, float)):
            out.append((name, quantity, row, None))
            continue
        per = row.get("per") or 1
        out.append((name, quantity, row, float(value) / float(per) * float(row["usd"])))
    return out


def money(record, rows=None):
    """The record's own quantities at its own rows: (value or None, provenance)."""
    rows = rows if rows is not None else price_rows(record)[0]
    parts = priced(record, rows)
    if not parts:
        return None, "not_measured"
    states = [q.get("provenance") for _, q, _, _ in parts]
    if any(state == "not_measured" for state in states) or any(d is None for _, _, _, d in parts):
        return None, "not_measured"
    total = sum(d for _, _, _, d in parts)
    if any(state == "estimated" for state in states):
        return total, "estimated"
    return total, "counted"


def check(record, artifacts):
    """Every rule this record breaks, as (rule, message). An empty list is a record that holds."""
    problems = []
    name = record.get("run", "?")

    def refuse(rule, message):
        problems.append((rule, message))

    rows, table_problems = price_rows(record)
    problems.extend(table_problems)

    dollars_provenance = ((record.get("quantities") or {}).get("dollars") or {}).get("provenance")
    run_date = _date((record.get("run_at") or "")[:10])
    priced_on = _date(record.get("priced_on") or "")
    for sku, row in rows.items():
        checked = _date(row.get("checked_on"))
        if not checked or not priced_on:
            continue
        if checked > priced_on and dollars_provenance == "counted":
            refuse("table-date",
                   "%s: the row for %r was checked on %s, after the day the record priced the run "
                   "(%s), so it cannot have priced it" % (name, sku, checked, priced_on))
        elif run_date and checked > run_date and dollars_provenance == "counted":
            refuse("table-date",
                   "%s: the row for %r was checked on %s, after the run on %s, and the dollars are "
                   "marked %s. A price read after the run cannot have priced it: the cost is an "
                   "estimate for that run, and the record has to say so"
                   % (name, sku, checked, run_date, dollars_provenance or "unstated"))

    for quantity_name, quantity in (record.get("quantities") or {}).items():
        # `dollars` is the figure this record derives, not a quantity that was measured: the two
        # rules below are what check it, and asking it to name its own evidence would be circular
        if quantity_name == "dollars" or quantity.get("provenance") != "counted":
            continue
        about = quantity.get("about")
        where = "%s: %s is marked counted" % (name, quantity_name)
        if about not in ("run", "world"):
            refuse("counted-traceable",
                   "%s and does not say what it is about (run or world), which decides what can "
                   "evidence it" % where)
            continue
        artifact, path = quantity.get("artifact"), quantity.get("path")
        in_record = quantity.get("in_record")
        if about == "world":
            if in_record:
                refuse("counted-traceable",
                       "%s about the world and traces to %r in the record itself. A count of what a "
                       "provider billed is a claim outside this run, so it needs an artifact"
                       % (where, in_record))
            elif not artifact or not path:
                refuse("counted-traceable",
                       "%s about the world and names no artifact, so the number cannot be found "
                       "outside the run" % where)
            else:
                found = _dig(artifacts.get(artifact), path)
                if found is None:
                    refuse("counted-traceable", "%s, and %s has nothing at %s"
                           % (where, artifact, path))
                elif found != quantity.get("value"):
                    refuse("counted-traceable", "%s as %r, and %s holds %r at %s"
                           % (where, quantity.get("value"), artifact, found, path))
            continue
        if in_record:
            own = "quantities.%s" % quantity_name
            if in_record == own or in_record.startswith(own + "."):
                refuse("counted-traceable",
                       "%s and traces to %r, which is the quantity itself. A number cannot be its "
                       "own evidence: point at where it was read from, or mark it estimated"
                       % (where, in_record))
                continue
            found = _dig(record, in_record)
            if found is None:
                refuse("counted-traceable", "%s, and the record has nothing at %r"
                       % (where, in_record))
            elif found != quantity.get("value"):
                refuse("counted-traceable", "%s as %r, and the record holds %r at %s"
                       % (where, quantity.get("value"), found, in_record))
        elif artifact and path:
            found = _dig(artifacts.get(artifact), path)
            if found is None or found != quantity.get("value"):
                refuse("counted-traceable", "%s, and %s does not hold %r at %s"
                       % (where, artifact, quantity.get("value"), path))
        else:
            refuse("counted-traceable",
                   "%s and names neither an artifact nor a path into the record, so the number "
                   "cannot be found anywhere" % where)

    dollars = (record.get("quantities") or {}).get("dollars") or {}
    computed, computed_state = money(record, rows)
    if dollars.get("provenance") == "counted" and computed_state != "counted":
        refuse("cost-provenance",
               "%s: the dollars are marked counted and the quantities behind them are %s"
               % (name, computed_state if computed_state != "counted" else "incomplete"))
    if dollars.get("provenance") == "estimated" and computed_state == "not_measured":
        refuse("cost-provenance",
               "%s: the dollars are marked estimated and a quantity behind them is not measured, "
               "so there is no figure to estimate" % name)
    if dollars.get("provenance") not in (None,) + PROVENANCE:
        refuse("cost-provenance", "%s: dollars are marked %r, which is not one of %s"
               % (name, dollars.get("provenance"), ", ".join(PROVENANCE)))
    if dollars.get("provenance") == "not_measured" and computed is not None:
        refuse("cost-provenance",
               "%s: the dollars are marked not measured and the quantities behind them come to "
               "$%.4f, so the record is under-claiming what it knows" % (name, computed))
    if dollars.get("provenance") == "not_measured" and not (dollars.get("why") or "").strip():
        refuse("cost-provenance", "%s: the dollars are not measured and the record does not say why"
               % name)

    reported = dollars.get("value")
    if reported is not None:
        if table_problems:
            refuse("cost-reproduces",
                   "%s: the record claims $%.4f and its price rows are refused, so the figure "
                   "cannot be reproduced" % (name, float(reported)))
        elif computed is not None and abs(float(reported) - computed) > CENT:
            refuse("cost-reproduces",
                   "%s: the record says $%.4f and its own quantities at its own rows come to $%.4f"
                   % (name, float(reported), computed))
    elif table_problems and dollars.get("provenance") == "not_measured":
        refuse("cost-reproduces",
               "%s: the dollars are not measured and the rows that would price them are refused, "
               "so there is nothing to reproduce and nothing to check" % name)

    quality = record.get("quality") or {}
    for ratio_name, ratio in (record.get("ratios") or {}).items():
        if ratio.get("provenance") == "not_measured":
            if not (ratio.get("why") or "").strip():
                refuse("ratio-provenance", "%s: %s is not measured and the record does not say why"
                       % (name, ratio_name))
            continue
        inputs = ratio.get("inputs") or []
        if not inputs:
            refuse("ratio-provenance",
                   "%s: %s does not name the inputs under it, so its provenance cannot be checked"
                   % (name, ratio_name))
            continue
        states = {}
        for side in inputs:
            if side == "quality":
                states[side] = quality.get("provenance")
            elif side == "dollars":
                states[side] = dollars.get("provenance")
            else:
                states[side] = (record.get("quantities") or {}).get(side, {}).get("provenance")
        if ratio.get("provenance") == "counted" and any(s != "counted" for s in states.values()):
            refuse("ratio-provenance",
                   "%s: %s is marked counted and its inputs are %s; a ratio is only as counted as "
                   "its weakest side" % (name, ratio_name,
                                         ", ".join("%s=%s" % (k, v) for k, v in states.items())))
        if (ratio.get("provenance") == "counted" and sorted(inputs) == ["dollars", "quality"]
                and isinstance(quality.get("value"), (int, float)) and reported):
            expected = float(quality["value"]) / float(reported)
            if abs(float(ratio.get("value") or 0) - expected) > 0.01 * max(1.0, abs(expected)):
                refuse("ratio-provenance", "%s: %s says %r and %r per $%.4f is %r"
                       % (name, ratio_name, ratio.get("value"), quality["value"], float(reported),
                          round(expected, 4)))
    return problems


def rederive(record, artifacts):
    """The record with its money and its dollar ratios recomputed from its own evidence.

    This is the stranger's test: everything it reads is in the record or in the artifacts, so
    running it against a record someone else wrote reproduces the figure or shows that it cannot
    be reproduced.
    """
    rows, problems = price_rows(record)
    if problems:
        raise ValueError(problems[0][1])
    computed, state = money(record, rows)
    rebuilt = {key: (dict(value) if isinstance(value, dict) else value)
               for key, value in record.items()}
    rebuilt["quantities"] = {key: dict(value)
                             for key, value in (record.get("quantities") or {}).items()}
    if "dollars" in rebuilt["quantities"] or computed is not None:
        dollars = dict(rebuilt["quantities"].get("dollars") or {})
        dollars.update({"value": None if computed is None else round(computed, 4),
                        "provenance": state})
        rebuilt["quantities"]["dollars"] = dollars
    ratios = {}
    for ratio_name, ratio in (record.get("ratios") or {}).items():
        rebuilt_ratio = dict(ratio)
        if sorted(ratio.get("inputs") or []) == ["dollars", "quality"] and computed:
            rebuilt_ratio["value"] = round(float((record.get("quality") or {})["value"]) / computed, 4)
        ratios[ratio_name] = rebuilt_ratio
    rebuilt["ratios"] = ratios
    return rebuilt
