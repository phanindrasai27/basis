# Instruments

One row per tool in this family: eight tools are listed here, and seven of them are
instruments. The eighth, `github-talker`, is listed because it is the subject of a check
rather than one itself - it answers questions with citations and had no check of its own, so
`basis.instruments.citation` runs over its chunker output. The point of this page is to be
readable as a status report, not as a roadmap: a table that implies more integrations than
exist would be the exact defect this record was built to catch.

Columns:

- **answers** - the question the tool answers
- **emits basis** - does the tool itself write a `basis/2` claim set today?
- **bridged here** - is there an emitter in `basis/emitters.py` that reads its existing output?
- **what it would take** - the concrete change, in the tool, to move from bridged to native

| tool | answers | emits basis | bridged here | what it would take |
|---|---|---|---|---|
| **precedent** | does a captured agent failure still fail | **yes, `basis/1`** | n/a | move the vendored copy to `basis/2`: `mode` on five claims, `case-classes` split into covered + complete, `refusals-hold` emitted always or moved to `not_attempted` (`MIGRATION.md`) |
| **twice** | does a published repeat-run count agree with its reruns | no | no | its report already carries `verdict` (`reproduced` / `not-reproduced` / `underpowered`) and a `verdict_reason`; an emitter is a mapping, not a redesign: finding mode, `underpowered` → unproven, exit 2 → incomplete |
| **trueline** | did a corpus change make retrieval worse | no | yes | `gate --json` has the regressed ids but not the dev-question denominator; add that one field, then the emitter stops parsing prose |
| **undone** | would a reviewer or grader have stopped a reverted change | no | yes | `results/blind-run.md` is a table; a JSON summary from the same run would let the emitter stop parsing markdown |
| **swarmtest** | are the generated tests worth keeping | no | yes | its checked-in `evidence/offline-demo.json` is already per-ticket with mutant counts; an emitter is ~30 lines and the claim must say the tickets come from a scripted stand-in |
| **cadence** | is the protocol library well formed | no | yes | the smallest of the seven: the validator prints a count and an exit code; a JSON line would make it native in one function |
| **vault-bookmarks** | does the app build and do its unit tests pass; is an answer grounded | no | partly | `evidence/android-unit-tests.json` is one claim; the grounding check (`Grounding.kt`) runs inside a JVM test and writes nothing a reader can pick up |
| **github-talker** | (nothing - it answers questions with citations and had no check) | no | no | it is the subject of a check, not an instrument: `basis.instruments.citation` runs over its chunker output |

## What "bridged" means, and what it does not

A bridge is an emitter that lives in this repository and reads what the tool already writes:
an exit code, a gate transcript, a checked-in evidence file. It produces a real claim set
from a real run - `examples/claims.json` is one - and it is honest about being outside the
tool.

A bridge is not an integration. The tool does not know its result is being read, nobody in
that repository maintains the emitter, and if the output format changes the bridge breaks
without a failing test in the tool that changed it. That is the difference the "what it would
take" column prices.

## Reading the table

Two rows are load-bearing for the claim that this is a standard rather than a wrapper:

- **precedent** is native because it was built after the record existed and vendors it. It is
  also on `basis/1`, which is the version this repository's own rules replaced - so the one
  native emitter is one migration behind, and this page says so.
- **twice** is the closest to native of the seven that are not, because it already decided
  the same three things: a verdict, a reason, and an exit code. It is the recommended next
  emitter (`docs/good-first-issues.md`, issue 1).
