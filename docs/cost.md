# Cost, and what makes a cost figure mean something

The Optimize question is "can a cheaper model do the same job", and the number behind it is
quality per dollar. Both halves are easy to print and hard to mean, so this repository carries the
guard for that figure: `basis/cost.py`, one record per run, five rules, and a command a stranger
can run to reproduce the money.

It is a guard, not an instrument. It does not call a model, count a token or fetch a price; it
reads a record someone else's run produced and says which rules the record breaks. The run, the
quantities and the prices are the emitter's job.

The shape below is the one a real emitter produced: trueline's `trueline-cost/1`, merged 28 December
2026, the first record this guard met that nobody wrote for it. That meeting changed the schema, and
the changes are marked where they happened rather than presented as the original design.

## The record

One JSON object per run, described in full in `basis/cost.py`'s docstring. The parts that carry the
honesty:

- `price_table.rows` - one row per thing a run consumes, each with its own `checked_on` date, its
  `source`, a `usd` price and the `per` quantity that price covers (one minute, a million tokens).
  Per-row dates, because a table assembled from several pages was not all read on one day.
- `priced_on` - the day the record says it priced the run. Required, never defaulted to today.
- `quantities` - keyed by name and unit, not tokens-in and tokens-out, because the first real
  record priced runner minutes and metered calls, not a chat completion. Each quantity carries a
  `provenance` and, when it is counted, what it is `about`.
- `quality`, and `ratios` that name their own `inputs`.

## Three provenances, never blurred

| provenance | means |
|---|---|
| `counted` | read from the record or from an artifact |
| `estimated` | supplied as an estimate, with `why` |
| `not_measured` | no number exists; the record says so with `why`, and a null is not a zero |

`not_measured` is the state the first real record was mostly made of, and the guard has to be able
to say it: a null dollar with a reason is the most honest thing in that record, and a guard that
calls it "the cost is not a number" is worse than the record.

## Counted: what it is about decides what can evidence it

This is the rule the first real record taught, and it is the one worth keeping:

- `about: "run"` is a claim about this run's own behaviour: how many calls the code made, how long
  the scoring took, which arm ran. It may trace to a field of the record (`in_record`, a dotted path
  whose value must equal the quantity's) or to an artifact.
- `about: "world"` is a claim about something outside the run: tokens a provider billed, dollars
  spent, minutes invoiced. It must trace to an artifact, never to the record. The record asserting
  a number about a provider is the constant-with-a-label this guard exists to refuse.

So trueline's counted zero, "no arm contacts a metered endpoint", is traceable to the record,
because it is a claim about the code path. The same shape of number, "120,000 tokens billed", is a
claim about a provider and needs a usage log or an invoice.

## The rules

| rule | refuses |
|---|---|
| `table-date` | a row with no `checked_on`, a row with no `source`, and a record with no `priced_on`. The two date-order refusals, a row checked after the day the record priced the run and a row checked after the run itself, apply to money the record claims as counted: a price read after the run cannot have priced it, so the cost is an estimate for that run and the record has to say so. When it says so, the estimate is the flag and the row is accepted; refusing it would refuse the record for being honest, and trueline's mirror rule now does exactly this. |
| `counted-traceable` | a counted quantity that does not say what it is about, a `world` quantity traced to the record, a `run` quantity traced to nothing, and any counted number the evidence contradicts. |
| `cost-provenance` | dollars counted over an estimated or unmeasured quantity, dollars marked not measured when the quantities behind them produce a figure, and a not-measured dollar with no reason. |
| `ratio-provenance` | a ratio that does not name its inputs, and a ratio marked counted over a side that is not. |
| `cost-reproduces` | a dollar figure that is not what the record's own quantities cost at its own rows, and a dollar claim whose price rows are refused, so it cannot be reproduced at all. |

`cost-reproduces` runs whether or not the price rows hold. That is deliberate: an earlier version
checked the money only inside `if the table is usable`, and a single refused row hid a dollar
figure that could not be reproduced. A guard that reports one problem and stops is a guard that
under-reports, and the tests hold both findings for one record.

## Reproducing the number

```console
$ python3 -m basis.cli cost run.json --artifacts artifacts/          # the rules it breaks, exit 1
$ python3 -m basis.cli cost run.json --artifacts artifacts/ --rederive  # the money, recomputed
```

`--rederive` reads nothing but the record and the artifacts, so a reader who does not trust the
dollars can recompute them. The module's own tests run it: an edited record stops reproducing, and
the difference is what shows the field was not derived from the evidence.

## Reading a record in an older format

`trueline-cost/1` is the only real cost record in this family, and it predates this schema, so
`basis/cost_adapters.py` carries the translation: `from_trueline(record, prices)`, tested in
`tests/test_cost_adapters.py`. It is a reference adapter, not how the guard reads a record - the
emitter is the side that conforms, and this exists so the translation is written down rather than
living in a scratch file. It copies every provenance instead of inferring one, converts nothing
across units, and uses only the price row the record names. Its own tests check that a dishonest
trueline record still fails after the translation, which is the only property that makes an
adapter safe to trust.

## What this cannot see

- **Whether the prices were right.** It checks that each row is dated, sourced and used for a run it
  could have priced; it cannot check that the vendor charged that. A wrong price in a well-dated
  table passes.
- **Whether the quality number is any good.** It reads quality's provenance and refuses a ratio that
  overstates it; it does not measure quality, and a badly chosen eval set is invisible here.
- **Review minutes.** They are the emitter's to count: a person's time is recorded by whoever
  watched the clock, and `not_measured` is the honest answer when nobody did.
- **What the run did not attempt.** `basis/2` claims carry `not_attempted` for that; this guard is
  about the arithmetic of one figure.
