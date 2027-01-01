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

| tool | answers | emits basis | bridged here | what it would take | command |
|---|---|---|---|---|---|
| **precedent** | does a captured agent failure still fail | **yes, `basis/2`** | n/a | nothing: it is native, and it vendors `record.py` and `units.py` byte for byte, which `make instruments` checks rather than takes on trust | `precedent.check` |
| **twice** | does a published repeat-run count agree with its reruns | no | no | its report already carries `verdict` (`reproduced` / `not-reproduced` / `underpowered`) and a `verdict_reason`; an emitter is a mapping, not a redesign: finding mode, `underpowered` → unproven, exit 2 → incomplete | — |
| **trueline** | did a corpus change make retrieval worse | no | yes | `gate --json` carries `dev_questions` and `basis.emitters.from_trueline_json` reads the object, so the bridge no longer parses prose; what is left is an emitter inside trueline that writes the claim set itself | `trueline.demo-gate` |
| **undone** | would a reviewer or grader have stopped a reverted change | no | yes | `results/blind-run.md` is a table; a JSON summary from the same run would let the emitter stop parsing markdown | `undone.verify-undone-p4` |
| **swarmtest** | are the generated tests worth keeping | no | yes | its checked-in `evidence/offline-demo.json` is already per-ticket with mutant counts; an emitter is ~30 lines and the claim must say the tickets come from a scripted stand-in | — |
| **cadence** | is the protocol library well formed | no | yes | the smallest of the seven: the validator prints a count and an exit code; a JSON line would make it native in one function | — |
| **vault-bookmarks** | does the app build and do its unit tests pass; is an answer grounded | no | partly | `evidence/android-unit-tests.json` is one claim; the grounding check (`Grounding.kt`) runs inside a JVM test and writes nothing a reader can pick up | — |
| **github-talker** | (nothing - it answers questions with citations and had no check) | no | no | it is the subject of a check, not an instrument: `basis.instruments.citation` runs over its chunker output | `github-talker.app-github-talker-p4` |

The **command** column is the one line a reader can copy: a command id, `tool.name`, that
`basis.commands` resolves in that tool's own `claims/commands.json` and runs with no shell. A row
with an em dash has no registry, and `command_why` in `docs/instruments.json` says why rather than
leaving the cell to imply the tool was checked. The check below resolves every id, so a row whose
command stops existing fails here rather than in a stranger's terminal.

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

- **precedent** is native because it was built after the record existed and vendors it, and the
  copy is `basis/2`: `record.py` and `units.py` are byte-identical to this repository's, which
  `make instruments` compares rather than takes on trust. This row said `basis/1` until
  28 December 2026, when the tool had already moved; that is the drift the check below exists
  to catch, and it had been on the page for as long as the migration.
- **twice** is the closest to native of the seven that are not, because it already decided
  the same three things: a verdict, a reason, and an exit code. It is the recommended next
  emitter (`docs/good-first-issues.md`, issue 1).

## How this page stays true

The table is written by hand and then checked. `docs/instruments.json` is its machine-readable
half, and one command compares the two and the tools:

```console
$ python3 -m basis.cli instruments --family-root ..    # or: make instruments
instruments check  docs/instruments.md against docs/instruments.json
  precedent        basis/2    ok: precedent/_vendor/basis/record.py
  twice            states no format
  ...
  8 row(s), 1 declaration(s) read, 0 unverifiable  ->  holds
```

It checks two links, and both are needed:

1. **each row's `emits basis` cell against the manifest**, cell by cell. A row-wide search is not
   enough: the precedent row said `basis/1` in that cell and named `basis/2` in the cell about
   how to get there, so a search over the whole row found the version it was looking for in the
   sentence describing the fix.
2. **each manifest entry that names a `declares` file against the tool's own source**, read from
   a checkout of that repository, plus every `vendors` pair byte for byte. A version on this page
   is read out of the tool and compared, never typed and trusted.

Exit codes are the record's: `0` every stated version was read and agreed, `1` one disagrees (both
values are printed), `3` a sibling checkout is absent, which is incomplete and never green. A page
whose only check was skipped looks exactly like a page that was checked.

What it does not catch: a tool that starts emitting a record while this page says it emits none.
The check verifies a version that is stated, and cannot see one that is missing. It also reads one
declaration per tool from a named path, so a tool that moves its declaration fails loudly rather
than passing quietly, and a tool whose declaration is written in a second place is only checked
where the manifest says to look.
