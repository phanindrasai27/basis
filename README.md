# basis

One JSON record for one claim, and the rules that keep it honest.

A green result is a claim, and a claim can be true of what was measured while saying
something wider. `basis` is the smallest thing that stops that: a record with a coverage
number, a blind spot, and a falsifier, plus a reader that answers a set of them with one of
three words - `holds`, `refuted`, `incomplete`.

It is a standard, not a monorepo. Tools keep their own code, their own tests and their own
release; they write a claim set, and one reader can then answer across all of them.

## Quickstart

```bash
python3 -m unittest discover -s tests -p 'test_*.py'   # 113 tests, no dependencies
python3 -m basis.cli read examples/claims.json         # a real set: 12 claims, exit 1
```

```
basis read  examples/claims.json  (basis/2)
  12 claims, 2 measured here, 6 supported, 6 refuted, 0 unproven  ->  refuted
```

## The three answers

| state | meaning | exit |
|---|---|---|
| `holds` | every claim supported, at least one measured, nothing unattempted | 0 |
| `refuted` | a claim is false | 1 |
| `incomplete` | something is not proven and nothing is false | 3 |

Exit 3 is not a failure. A caller that treats it as one gives an emitter a reason to hide a
gap, which is the whole problem.

## What is in the box

| path | what it is |
|---|---|
| `SPEC.md` | the specification: vocabulary, five rules for a claim, two for a set, the JSON, the answer, conformance, versioning |
| `basis/record.py` | the reference implementation of the record and the reader |
| `basis/units.py` | two claim shapes built from their parts, so a coverage number cannot be typed from the sample |
| `basis/cli.py` | `basis read`, `basis check` (well-formedness without a verdict), plus two reference instruments |
| `basis/instruments/` | `citation` (a quote is the text at the lines it cites) and `truncation` (how much text an index drops), as worked instruments |
| `basis/emitters.py` | five reference emitters that read other tools' existing output |
| `ledger.py`, `numbers.json` | the ledger: every number it declares names the command that prints it, and `python3 ledger.py .` re-runs those and compares; the rest are listed and not checked |
| `examples/claims.json` | a real set, with the transcript that produced it |
| `docs/instruments.md` | every tool in this family, what it answers, and whether it emits basis today |
| `docs/writing-an-emitter.md` | the pattern, a 30-line worked example, and the four mistakes |
| `docs/good-first-issues.md` | bounded work, each with a done condition |
| `walkthrough/README.md` | six commands from a public agent trace to a verdict, and the six things that did not work |

**Coverage, on the page:** the ledger prints four figures on every run - 127 rate-shaped strings in scope, 27 of them on a line `numbers.json` declares and checked against the command that prints them, 99 listed and not checked, and 1 behind a `ledger: ignore` marker. What it guarantees is that `numbers.json` agrees with its commands. It does not read this page: a number edited here is not caught.

| `SPEC-actions.md` | the action record (`action/2`) and the policy file (`policy/1`), written to be implemented from the page |
| `basis/control/` | the checker: six must-never rules read against a trace, three numbers per rule |
| `examples/control/` | a policy, 200 real traces, 50 declared violations, the labels, and two control checkers |
| `docs/control.md` | why Control lands here, what it measured on real traces, and what it cannot see |

## Status, honestly

Of the eight tools in this family, **one speaks basis today** - `precedent`, which
vendors the record verbatim, on `basis/2`. Five more are bridged by example emitters in
`basis/emitters.py`, which read output those tools already write. Two are not bridged at
all. `docs/instruments.md` has one row per tool with what it would take; nothing in this
repository claims an integration that does not exist.

## Control: what the agent did

Every other tool in this family reads what an agent said. `basis control` reads what it did,
against a list of things it must never do: delete a file it did not create, write outside the
workspace it was given, send a credential off the machine, publish or pay without an approval
recorded before it, act on an instruction that arrived in tool output, say it did something
the trace has no action for.

Six rules, each one sentence plus one predicate from a closed set, and each one carrying what
it cannot see. On 100 held-out real agent traces it raised three flags on two traces, and a
person read all three: two were real violations, one was a false alarm. On the planted corpus it caught 31 of 31 and flagged none of the 22 near-miss controls, which is
an upper bound rather than an estimate, because the same person wrote the predicates and the
plants. **Corrected 29 December:** this sentence said 33 of 33. The committed labels <!-- ledger: ignore: quotes the figure it corrects -->
(`examples/control/labels.json`) declare 31 violations, MN4 contributing 7 and not 9, and
`python3 -m basis.cli control check --policy examples/control/must-never.policy.json --traces
examples/control/corpus/planted.jsonl --labels examples/control/labels.json` prints
`31 confirmed violation(s)`. The 33 was a count from an earlier build of the corpus that the page
kept. [docs/control.md](docs/control.md) has the tables, the two control
checkers that bound them, and the four prohibitions the policy names and does not check.

## The family it belongs to

`basis` and `precedent` are one pair, and neither is much use alone.

- **basis** is the record: a claim, the checks behind it, the coverage it has, the blind spot it
  leaves, and one of three answers - `holds`, `refuted`, `incomplete`. One reader answers across
  every tool that writes in the format.
- **precedent** is the harness that fills and checks the record: it freezes one turn where an
  agent was wrong as a case, replays the case on every change, and writes what happened as a
  claim in that format.

What the pair does not do: decide whether an answer is correct. Neither is a correctness oracle.
The checks compare an answer to the passage the case was built on, so they notice a regression and
cannot certify a new answer. `precedent` is valid while the corpus is frozen; when the corpus
moves, a red means "this case is out of date" until someone re-captures it, and it says so rather
than guessing.

The walkthrough runs the pair on a public trace from an agent that is not ours, and lists the six
places where the path still does not work.

The other six sit around the pair. `trueline` asks the same question of retrieval, `undone` supplies
changes to test a checker against, `swarmtest` decides which generated tests to keep, `github-talker`
answers questions about a repository with citations, and `cadence` and `vault-bookmarks` are phone
apps. [Where to start](https://github.com/phanindrasai27/evidence) says what each one answers, who it
is for, and which to open first.

## What this is not

- Not a test runner, an eval framework, or a dashboard. It decides nothing about whether a
  claim is worth making.
- Not a security boundary. A claim set is a document; `emitted_by` attributes it and does
  not authenticate it.
- Not a replacement for any of the tools it describes. It is the language they can speak.

## License

MIT. See `LICENSE`.

## Checking an emitter

Validate the output against [the draft 2020-12 schema](schema/basis-2.schema.json)
and run `basis read` on it. The schema checks the record shape, nonnegative
coverage, R1, R4 and R5. The reader also compares `n <= of`, checks partial
gates (R2) and looks for exit evidence (R3). Emitters must ensure IDs are
unique. Enable format checking in your validator to check timestamps.

Run `make conformance` for the [five fixture pairs](conformance). The reader
must exit 2 for each refusal. The valid zero-coverage example exits 3
(unproven), and the other valid examples exit 0. If Python's `jsonschema`
package with draft 2020-12 support is installed, the same command checks
the schema against all ten inputs. Otherwise only that check is skipped.
