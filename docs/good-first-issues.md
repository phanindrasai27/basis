# Good first issues

Six issues, each bounded enough that one person can finish it in a sitting, each with a done
condition that a reviewer can check without reading the contributor's mind. They are ordered
by what this project needs most, not by difficulty.

Copy any of these into an issue verbatim. Nothing here is decoration: issue 1 is the next
emitter, issue 3 is what stops the spec drifting from the code, and issue 6 is the question
the whole design rests on.

---

## 1. `twice`: emit a basis/2 claim set

**Why.** `twice` already decides the same three things this record does - a verdict, a reason
and an exit code - so it is the cheapest real emitter and the first proof that the standard
is not Python-shaped.

**Context.** `twice check <bundle> --json` prints a report with `verdict` in
`reproduced` / `not-reproduced` / `underpowered`, a `verdict_reason`, and a `report_hash`. The
exit codes are 1 for a claim outside its interval and 2 for too few repeats. `SPEC.md` §4 is
the target shape.

**Work.**
- Add `--basis <path>` to `twice check`, which also writes a basis/2 document.
- One claim: `id: "repeat-run-agrees"`, `mode: "finding"` (a repeat-run result is a rate, not
  a gate over units), `kind: "measured"`, `basis` naming the command and the exit code.
- Map the verdict: `reproduced` → supported, `not-reproduced` → refuted, `underpowered` →
  unproven.
- `coverage`: `{"n": runs_inside, "of": runs, "unit": "repeats"}`, computed from the report.
- `cannot_see`: at least the three items in twice's own "What it does not do" section,
  reworded for a claim rather than copied.
- `not_attempted`: one entry when the run was underpowered, naming what could not be decided.

**Done when.** `twice check examples/flaky --basis out.json` exits 1 and
`python3 -m basis.cli read out.json` (or any conforming reader) returns `refuted`;
`examples/underpowered` returns `incomplete`; `examples/stable` returns `holds`; a Rust test
asserts the three cases.

**Do not.** Do not invent a fourth verdict, do not put the interval arithmetic in the claim
text as a substitute for the coverage numbers, and do not change twice's exit codes - the
mapping belongs in the emitter.

---

## 2. `trueline`: put the dev-question denominator in `gate --json`

**Why.** The one number a retrieval gate cannot do without is how many questions it graded.
It is printed in the text output and missing from the JSON, so every emitter has to parse
prose.

**Work.** Add `dev` (the number of dev questions graded) and `regressed` (already there) to
the `--json` object from `gate`. Add one test that the JSON numbers equal the ones the text
output prints for the same run.

**Done when.** `trueline gate --folder X --json | jq .dev` prints the same number as the
"of N dev questions" in the text output, on the passing and failing demo corpora, with a
test in the suite that fails if they diverge.

**Do not.** Do not change the text output, the exit codes, or the meaning of `regressed`.

---

## 3. A JSON Schema for basis/2, and the counter-examples as fixtures

**Why.** The spec is prose and the reference implementation is Python. A schema plus fixtures
is what lets an emitter in another language be checked, and what stops the spec and the code
drifting apart silently.

**Work.**
- `schema/basis-2.schema.json` covering §4 and §5: required fields, enums, `0 <= n <= of`,
  `format: "basis/2"`.
- `conformance/` with ten small documents: five that must be accepted and five that must be
  refused, one per rule R1–R5. Name each file for the rule it exercises.
- A test that runs `basis read` over each fixture and asserts the expected exit code, and
  that the schema accepts and rejects the same ten.

**Done when.** The ten fixtures exist, `make conformance` passes, and deleting any one rule
from `record.py` makes at least one fixture fail.

**Do not.** Do not put rule R2 in the schema as a JSON-Schema constraint if it cannot express
it (it is cross-field: `mode` + `verdict` + `n` vs `of`); it is fine for the schema to catch
shape and the reader to catch rules, as long as the README says which does what.

---

## 4. `basis check`: validate a set without answering it

**Why.** An emitter in another language needs a way to say "is this document well formed"
without also asking "what does it mean". Today `basis read` does both, so a contributor's
only feedback is a verdict.

**Work.** Add `basis check FILE` which validates every claim and the set, prints the rule
each failure broke, and exits 0 (valid) or 2 (invalid). No state, no exit 1 or 3.

**Done when.** The ten conformance fixtures from issue 3 give 0/2 as expected, and
`basis check` on `examples/claims.json` exits 0 while `basis read` on it exits 1.

**Do not.** Do not make `check` compute the state; the two verbs answer different questions
and merging them is how the verdict starts leaking into validation.

---

## 5. `undone`: a machine-readable blind-run summary

**Why.** undone's catch and false-alarm rates live in a markdown table. The numbers are
right and the format is unreadable to anything but a person, so the claim about them cannot
be regenerated in CI.

**Work.** Write `results/blind-run.json` from the same verdict files the report is built
from: per run, `reviewed`, `reverts_covered`, `catches`, `false_alarms`, and the denominators
each rate is over. Add `make blind-summary` and a test that the JSON and the markdown table
agree number for number.

**Done when.** `make blind-summary` regenerates the JSON from the checked-in verdicts, the
test passes, and the markdown is unchanged.

**Do not.** Do not recompute the rates from the raw verdicts in the emitter; the point is one
source of truth, and it should be the one the paper quotes.

---

## 6. Research: which claims in this family are findings and which are gates

**Why.** Rule R2 is the newest part of the spec and the least tested against real claims. It
was written because one tool reported "covers 2 of 3 kinds" as a pass. Whether that
classification is obvious for the other seven is an open question, and getting it wrong in
either direction changes verdicts.

**Work.** Take the eight instruments in `docs/instruments.md`. For each, list the claims it
makes today (or would make) and classify each as finding or gate, with the sentence that
decides it. Then take two of them and write both readings, showing where the verdict differs.
`twice` (an interval result) and `undone` (a catch rate over a corpus) are the interesting
pair.

**Done when.** A short report in `docs/research/finding-or-gate.md` with a table, the two
worked examples, and a recommendation for anything the spec gets wrong. A negative result -
"the distinction does not change any verdict for these seven" - is a valid and useful answer.

**Do not.** Do not change the spec in the same pull request. The report argues; a separate
change decides.
