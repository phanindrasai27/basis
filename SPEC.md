# The basis record, version 2

This document specifies a small JSON record for one claim, and a set of those records. It is
written so that someone who has never seen the reference implementation can write a
conforming emitter from this page alone. If that is not true, the document is wrong.

The reference implementation is `basis/record.py` in this repository. It is one way to
produce the record, not the record itself.

---

## 1. The problem

A green result is a claim. A claim can be true of what was measured while saying something
wider, and the three ways that happens are common enough that they have their own shapes:

1. **A rate over nothing.** "0 of 0 cases pass" reads as a pass in a table. A check that
   read no input has not passed; it has not run.
2. **A denominator taken from the sample.** "Covers 2 of 2 kinds" is always true if the
   kinds are counted from the cases you happen to have. The number that matters is how many
   kinds exist.
3. **A gap that disappears.** An emitter that skips a check it could not run emits nothing
   for it, and a set of claims with nothing missing looks complete. Absence of evidence is
   invisible in a list of present claims.

Each of the three has been observed in a real tool in this family. The record exists to make
them hard to write without noticing, and the rules in section 3 are the mechanism.

## 2. Vocabulary

| term | meaning |
|---|---|
| **claim** | one sentence about one subject, with the evidence behind it |
| **subject** | what the claim is about: a repository at a commit, a corpus, a run |
| **verdict** | `supported`, `refuted`, or `unproven` |
| **kind** | how it was established: `measured`, `artifact`, `protocol`, `hypothesis`, `validated`, `unchecked` |
| **mode** | `finding` or `gate` (section 3, rule R2) |
| **basis** | the command and exit code, or the artifact path, that the claim rests on |
| **coverage** | `n` of `of`, in `unit`s: how much of the thing was checked |
| **cannot_see** | what this check does not look at |
| **falsifier** | the observation that would change the verdict |
| **evidence** | the detail behind the numbers, free-form |
| **set** | claims, plus the checks that were not attempted |
| **state** | the set's answer: `holds`, `refuted`, or `incomplete` |

`supported` means *this sentence is true of what was measured*. It does not mean the work is
good, finished, or proven. That is the set's question, answered in section 6.

## 3. The rules

Five rules apply to every claim, two to every set. A conforming implementation refuses a
claim or set that breaks one, and says which rule it broke.

**R1. A claim over nothing cannot be supported.**
If `coverage.of` is 0 the verdict is `unproven`. *Counter-example:* a set with no
out-of-evidence case emitting `refusals-hold`, supported, 0 of 0.

**R2. A gate over part of its units cannot be supported.**
`mode: "gate"` asserts that every unit passes, so `n < of` means the gate is incomplete and
the verdict is `unproven`; if a unit failed it is `refuted`. `mode: "finding"` reports a
measured rate, so `n < of` is the result and the verdict is `supported` when that is what
the run produced. *Counter-example:* "the case set covers 2 of 3 kinds", supported.
The two legitimate fixes are to narrow the claim to what was measured (and make the coverage
match it), or to mark it unproven. If `n < of` is the result itself, it is a finding.

**R3. A measured claim names a command id that resolves, and its exit code.**
`kind: "measured"` requires `command`, a command id `tool.name`, and `basis` has to contain that
id and the exit code (`exit 0`, `exit_code=1`). The id resolves in the tool's own
`claims/commands.json`, which holds the argv and the exit code the command is expected to produce;
`basis.commands.Registry` is the one runner. An entry may also declare a `setup` argv that runs
before the argv, for a command that cannot pass on a fresh clone until something is installed; a
setup that does not run is reported as `setup failed` and the command is recorded as never run,
which is a different fact from the command failing. A sentence describing what someone ran is not
evidence, and neither is a sentence that mentions an exit code. *Counter-examples:* "I ran the
tests and they passed"; and a `basis` of "python3 -m unittest; exit 0" with no `command`, which is
refused for having no id at all.

**R4. A claim says what it cannot see.**
`cannot_see` is a non-empty list. Every instrument has a blind spot; the one that claims none
is the one to distrust. *Counter-example:* `cannot_see: []` on a retrieval gate.

**R5. A claim says what would prove it false.**
`falsifier` is a non-empty sentence naming an observation. A claim with no falsifier cannot
be argued with. *Counter-example:* `falsifier: ""`.

**R6. A check that was not run is named, not dropped.**
A set's `not_attempted` lists `{check, reason}` for checks the emitter knows about and did
not run. This is what stops a gap from disappearing. An unproven claim and an unattempted
check are different facts: the first says the check ran and could not decide, the second says
it never ran.

**R7. Refuted outranks incomplete outranks holds.**
A set with one false claim and one unproven claim is `refuted`. A set with no false claim and
one unproven claim is `incomplete`. Only a set with nothing false, nothing unproven, nothing
unattempted, and at least one measured claim is `holds`.

## 4. The record

One claim is one JSON object.

| field | type | required | rule |
|---|---|---|---|
| `id` | string, `[a-z0-9][a-z0-9._-]*` | yes | unique in the set |
| `subject` | string | yes | what the claim is about |
| `claim` | string | yes | the sentence, with its numbers |
| `verdict` | `supported` \| `refuted` \| `unproven` | yes | R1, R2 |
| `kind` | `measured` \| `artifact` \| `protocol` \| `hypothesis` \| `validated` \| `unchecked` | yes | R3 when `measured` |
| `mode` | `finding` \| `gate` | yes | R2 |
| `basis` | string | yes | R3 |
| `coverage` | `{n: int, of: int, unit: string}` | yes | R1, R2; `0 <= n <= of` |
| `cannot_see` | list of non-empty strings | yes | R4 |
| `falsifier` | non-empty string | yes | R5 |
| `emitted_by` | string | yes | the emitter's name |
| `command` | string, `tool.name` | when `kind` is `measured` | R3: resolves in the tool's `claims/commands.json` |
| `evidence` | object | no | free-form detail; never a command |

`emitted_at` was removed in this revision: no rule read it, and a field that nothing checks is a
place to write something plausible. `command` was added because the old R3 could be satisfied by a
sentence: the check was a regular expression for the word "exit" and a digit, and nothing could
tell a claim with a command behind it from a claim that mentioned one.

There is no default for `mode`. A default would silently classify every existing claim as one
or the other, which is the error the field exists to prevent.

**`kind` says how a claim was established, and one distinction inside it is worth stating plainly.**
A claim about the repository's own behaviour - this command exits 0, this suite runs 24 tests, this
file has 122 rows - is an **artifact**: it is true of a tree, and the tree is the evidence. A claim
about the world outside the repository - 2 of 71 projects run their own documentation, this corpus
contains 68 reverted changes - is a **finding**: it is true of a sample, and the sample is the
evidence. Both belong in a claim set; `kind` exists to tell a reader which they are looking at, not
to exclude one. A claim that will not classify as either is usually two claims wearing one
sentence, and the fix is to split it rather than to pick a side.

`mode` is a different axis from that one, and the two are easy to confuse. `kind` says how the
claim was established; `mode` says what its coverage means once it was. `docs/research/finding-or-gate.md`
works the second question through the eight instruments in this family.

## 5. The set

```json
{
  "format": "basis/2",
  "claims": [ ... ],
  "not_attempted": [ {"check": "refusal", "reason": "no out-of-evidence case captured"} ]
}
```

`not_attempted` is optional and may be omitted when empty. `format` is required: a reader
refuses a document whose `format` it does not know, rather than guessing.

## 6. The answer

A reader computes one state and one exit code:

| state | when | exit |
|---|---|---|
| `refuted` | any claim is `refuted` | 1 |
| `incomplete` | no claim is refuted, and any claim is `unproven`, or `not_attempted` is non-empty, or no claim is `measured` | 3 |
| `holds` | every claim is `supported`, at least one is `measured`, and `not_attempted` is empty | 0 |
| — | the file is malformed or breaks a rule | 2 |

Exit 3 is not a failure. It means something here is not proven and nothing here is false, and
a caller that treats it as failure recreates the incentive to hide a gap. The reference CLI
prints the reasons (`why_incomplete`) with the code.

### The CI decision

This is a decision, not a suggestion: **exit 3 is not red.** A pipeline wires it like this,
and a pipeline that does otherwise is out of conformance with this section.

```sh
basis read claims.json
case $? in
  0) echo "holds" ;;
  1) echo "a claim is refuted"; exit 1 ;;
  3) echo "incomplete: the gap is named above" ;;   # green, with the gap in the log
  *) echo "misuse"; exit 2 ;;
esac
```

The reason is the same one that produced this record. A tool that can only report pass or
fail has to choose, and the cheap choice is to leave the unproven claim out so the set goes
green. Exit 3 exists so that the honest emitter has somewhere to put a gap: it is reported,
it is visible, and it does not stop the build. Wiring 3 to red makes the omission cheaper
than the disclosure, and the next person to hit it will drop the claim instead.

What a reader should take from a green-with-3 run: every claim in the set holds, and the
named checks did not run. What they should not take: that the thing being claimed is true.

## 7. Conformance

An emitter conforms to `basis/2` when all of the following hold. Nothing else is required;
nothing here constrains the language it is written in.

1. It writes `format: "basis/2"`.
2. Every claim passes R1–R5, and the emitter refuses rather than repairs a claim that does
   not. (Refusing loudly is the point; silently downgrading a verdict hides the bug in the
   emitter.)
3. It names the command and the exit code for every `measured` claim.
4. It states `cannot_see` and `falsifier` in its own words, not a boilerplate string.
5. It puts every check it did not run into `not_attempted` with a reason.
6. Its coverage numbers are computed from the units it checked, not typed.
7. A coverage denominator comes from the definition of the units, not from the sample.
8. `basis read` on its output returns the same state the emitter would defend.

Items 6 and 7 are the two that go wrong most often; `basis/units.py` exists so an emitter
does not have to get them right by hand.

## 8. Versioning

The format string changes when the meaning of an existing field changes, or when a field
becomes required. `basis/1` had no `mode`, so a gate over two thirds of its units printed as
a pass; `basis/2` requires it and refuses the old shape. `MIGRATION.md` is the note.

New optional fields do not change the format. New required fields do, and a reader refuses
the old version instead of defaulting the new field: a default is a silent answer to a
question the emitter never answered.

## 9. Worked examples

**A good claim.** A gate over twenty dev questions, one of which fails:

```json
{"id": "retrieval-regression", "subject": "notes corpus @ 4a1c", "mode": "gate",
 "verdict": "refuted", "kind": "measured",
 "claim": "the corpus change did not make retrieval worse (1 of 20 dev questions broke)",
 "basis": "trueline gate --folder notes; exit 1",
 "coverage": {"n": 19, "of": 20, "unit": "dev questions"},
 "cannot_see": ["whether an answer reads well: no model runs"],
 "falsifier": "a dev question that passed on the baseline and no longer reaches the gold note",
 "emitted_by": "trueline"}
```

**A refused claim.** The same numbers as a gate marked supported: refused under R2, because
a gate that lost a unit is not passing. The same numbers as a `finding` are accepted, because
"19 of 20 still pass" is then the result being reported rather than a gate being claimed.

**A gate that reports partial coverage, split correctly.** Two claims instead of one lie:

```json
{"id": "kinds-covered", "mode": "gate", "verdict": "supported",
 "claim": "covers 2 of 2 kinds it names (in-evidence, out-of-evidence)",
 "coverage": {"n": 2, "of": 2, "unit": "case kinds"}, ...}
{"id": "kinds-complete", "mode": "gate", "verdict": "unproven",
 "claim": "covers 3 of 3 kinds; missing: near-miss",
 "coverage": {"n": 2, "of": 3, "unit": "case kinds"}, ...}
```

The set is then `incomplete`, exit 3, and the missing kind is a sentence a reader can find.

## 10. What this does not decide

- **Whether a claim matters.** The record says what a claim rests on and what it does not
  cover. It cannot say whether the thing being claimed is worth claiming.
- **Whether a verdict is right.** It checks the shape of the evidence, not the judgement
  behind it: a well-formed claim can still be a bad call.
- **Severity.** There is no field for how bad a failure is. A refuted claim about a typo and
  a refuted claim about a payment are the same shape here, on purpose; triage belongs to the
  reader.
- **Who may write a claim.** A set is a document. It can be signed and attributed
  (`emitted_by`), not authenticated.
