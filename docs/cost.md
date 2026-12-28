# Cost, and what makes a cost figure mean something

The Optimize question is "can a cheaper model do the same job", and the number behind it is
quality per dollar. Both halves are easy to print and hard to mean, so this repository carries the
guard for that figure: `basis/cost.py`, one record per run, four rules, and a command a stranger
can run to reproduce the money.

It is a guard, not an instrument. It does not call a model, count a token or fetch a price; it
reads a record someone else's run produced and says which rules the record breaks. The run, the
tokens and the prices are the emitter's job.

## The record

One JSON object per run, described in full in `basis/cost.py`'s docstring. The parts that carry
the honesty:

- `price_table.date` and `price_table.source` - the day the prices were true, and where they came
  from;
- `tokens.{input,output}` - a value, a `provenance` (`counted` or `estimated`), and, when counted,
  the artifact and the dotted path inside it the number was read from;
- `cost_usd`, `quality`, `per_dollar` - each with its own provenance.

## The four rules

| rule | refuses |
|---|---|
| `table-date` | a price table with no date, a date that is not a date (`today`), a table dated after the run, or no row for the model the run names. There is no default date: a cost whose prices are whatever the clock said cannot be compared with any other cost. |
| `counted-traceable` | a quantity marked `counted` that names no artifact, names one that does not hold it, or holds a different number. This is the constant-in-the-code case: a number with a label on it. |
| `cost-provenance` | a cost marked `counted` whose token counts are not both counted. |
| `ratio-provenance` | quality per dollar marked `counted` when either side is not counted. A ratio is only as counted as its weakest side. |

`cost-reproduces` is the arithmetic check behind the second and third: the recorded dollars have to
be what the record's own tokens cost at the table's own prices, to the cent. A record whose money
does not follow from its evidence is refused whatever its provenance says.

## Reproducing the number

```console
$ python3 -m basis.cli cost run.json --artifacts artifacts/          # the rules it breaks, exit 1
$ python3 -m basis.cli cost run.json --artifacts artifacts/ --rederive  # the money, recomputed
```

`--rederive` reads nothing but the record and the artifacts, so a reader who does not trust the
`cost_usd` field can recompute it. That is the test the module's own tests run: an edited record
stops reproducing, and the difference is what shows the field was not derived from the evidence.

## What this cannot see

- **Whether the prices were right.** It checks that the table is dated and that the arithmetic uses
  it; it cannot check that the vendor charged that. A wrong price in a dated table passes.
- **Whether the quality number is any good.** It reads quality's provenance and refuses a ratio
  that overstates it; it does not measure quality, and a badly chosen eval set is invisible here.
- **Review minutes.** They are a cost the record can carry as another quantity with the same
  provenance rules, but nothing here counts them: a person's time is recorded by whoever watched
  the clock.
- **What the run did not attempt.** `basis/2` claims carry `not_attempted` for that; this guard is
  about the arithmetic of one figure.
