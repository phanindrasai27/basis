# Finding or gate: classifying the claims this family makes

Rule R2 decides what a claim's coverage means: a **gate** asserts that every unit passes, so
`n < of` is an incomplete gate and the verdict is `unproven`; a **finding** reports the rate the
run produced, so `n < of` is the result and the verdict is `supported` when that is what happened.
The rule was written because one tool printed "covers 2 of 3 kinds" as a pass. This is the
question that rule left open: for the eight instruments in `docs/instruments.md`, which are
findings and which are gates.

## The test that decides it

Ask what the number *is*.

- If the number is the answer - a rate over the things that were read, and a smaller denominator
  is a smaller study rather than a failure - the claim is a **finding**.
- If the number is a count of units that all had to pass, and one that did not is a failure of
  the thing being claimed - the claim is a **gate**.

A sentence that reads as a pass with a denominator smaller than its subject is the failure R2
exists to catch, and it is almost always a gate wearing a finding's clothes: "the suite passes,
24 of 24 tests" is a gate, "the suite passes, 24 of 31 tests" is not a weaker gate, it is a
sentence that should have been a finding about coverage or not written at all.

## The eight, classified

| tool | the claim it makes or would make | mode | the sentence that decides it |
|---|---|---|---|
| **precedent** | a captured agent failure still fails when replayed | gate | every replayed fixture must still fail; a fixture that now passes is the thing the tool exists to catch |
| **twice** | a published repeat-run count agrees with its reruns | finding | the pooled rate over repeats is the answer, and 4 of 5 repeats inside the interval is a result rather than a broken gate |
| **trueline** | a corpus change did not make retrieval worse | gate | every dev question must still be answered; a regression on one question is a failure, not a rate |
| **undone** | a reviewer would have stopped a reverted change | finding | 21 of 64 caught is the measurement; the corpus cannot be "all caught" and asking for it would be asking the model to be perfect |
| **swarmtest** | the generated tests are worth keeping | finding | the mutant-kill rate per ticket is the answer; a ticket whose mutants survive is data, not a broken gate |
| **cadence** | the protocol library is well formed | gate | the validator accepts every document or refuses; a partial pass is a malformed library |
| **vault-bookmarks** | the app builds and its unit tests pass | gate | every test must pass; one failure is a red build, not a lower pass rate |
| **github-talker** | (none of its own: it is the subject of `basis.instruments.citation`) | gate | every quoted chunk must be the text at its cited lines; a single drifted quote makes the citation false |

Three of the eight are findings and five are gates, and the split does not follow the tool's
size or its subject. What it follows is whether the tool's subject can be perfect: a corpus of
reverted changes cannot be fully caught, a suite can be fully green.

## Two worked examples

### `twice`, both ways

A bundle claims 16 of 20 tasks pass. Five reruns pool 11 of 20, with an interval of 9.93 to
12.07 - so the claim is outside the interval and the verdict is `refuted` either way. The
classification only matters when the repeats disagree with each other:

- Four of five repeats sit inside the claimed interval, one does not.
- **As a gate:** `n = 4, of = 5` is an incomplete gate, so the verdict is `unproven` - the tool
  would report that it could not decide, when it did decide: it read five repeats and one
  disagreed.
- **As a finding:** the claim is "the repeat-run count agrees", coverage is `4 of 5 repeats`, and
  the verdict is `supported` with the disagreement visible in the coverage.

The finding is right because the reruns are a sample of the tool's behaviour, not units that must
all pass. This is why the emitter in `twice` maps `underpowered` to `unproven` and leaves
`reproduced`/`not-reproduced` to carry the verdict: the tool's own three-way answer already
distinguishes "measured and agreed", "measured and disagreed", and "not enough repeats to say".

### `undone`, both ways

The blind run caught 21 of 64 reverted changes that were defects, and false-alarmed on 18 of 54
clean ones.

- **As a finding:** `21 of 64` is the measurement. Verdict `supported`, and the interval travels
  with it.
- **As a gate:** `21 of 64` is an incomplete gate, so the verdict would be `unproven` - a
  measurement of a real run reported as nothing having been established.

The gate reading also gets the direction wrong. A gate over a corpus of reverted changes would be
asserting that every reverted change is caught, which is a claim about the reviewer being perfect.
The tool's own report says the opposite in as many words: the sample cannot see an effect smaller
than about 26 points.

## Recommendation

R2 is right and needs no change: the two readings above show it separates the cases it was written
for. Two things are worth adding around it rather than in it.

1. **A rate over a corpus is never a gate.** The rule implies this; it is worth stating, because
   both worked examples are corpora and both would be misreported by the gate reading.
2. **The `kind` question is a different axis and is now documented in `SPEC.md` section 4.** `kind`
   says how a claim was established - `measured`, `artifact`, `protocol`, `hypothesis`,
   `validated`, `unchecked` - and the distinction a reader needs most is artifact against finding:
   a claim about the repository's own behaviour is an artifact, a claim about the world outside it
   is a finding. A claim that will not classify as one of those is usually two claims in one
   sentence, and the fix is to split it rather than to pick a side.

Negative result, for the record: no claim among the eight changes verdict under the classification
above, because none of them is currently written as a partial gate. The classification matters for
what each tool emits next, which is why it belongs in the instruments page rather than in a
footnote.
