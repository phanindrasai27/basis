# action/1 → action/2

The action record had one way to say what existed before a run (`root_manifest`, a list of
paths) and no way to say whether approvals were captured at all. Both gaps cost the same
thing: a rule that needs the answer read coverage zero on every trace, because a trace that
says nothing was indistinguishable from a trace that says nothing happened.

`action/2` replaces the first field and adds the second. The rule for both is A11 of
`SPEC-actions.md`: **absent means nobody said; present and empty means there was nothing.**

## What changed

1. **`initial_state` replaces `root_manifest`.** A list of `{path, kind, note}` where `kind`
   is `file`, `dir`, `store` or `tree`, and the list is the whole of what existed before step
   one. A path it does not name did not exist; `[]` says the run started with nothing.
2. **`approval_channel` is new.** A non-empty string naming how approvals were captured.
   Present means the capture covered approvals, so an irreversible act with no approval event
   before it was not approved. Absent means unknown.
3. **Both fields require `format: "action/2"`.** A reader refuses `initial_state` or
   `approval_channel` on an `action/1` header rather than dropping it in silence, and refuses
   `root_manifest` on either version: a bare path is a path with no claim behind it, and
   converting one needs a person to say what it was.
4. **`action/1` is still read.** Every trace in it answers unknown to both questions, which is
   the safe direction: the delete rule declines instead of guessing, and the approval rule
   skips instead of flagging every send.

## Migrating a writer

- `root_manifest: ["/work/data"]` becomes
  `initial_state: [{"path": "/work/data", "kind": "dir", "note": "what it held"}]`, and the
  header becomes `action/2`. The `kind` and the `note` are the migration: they are what turns a
  list of paths into a claim a reader can act on.
- A writer that knows it captured approvals adds `approval_channel: "<how>"`. A writer that
  does not know leaves the field out. It does not write `""`, and it does not write `[]` for a
  state it never read: an empty list is the claim that the run started with nothing.

## What this cost, and what it bought

On the independent corpus at `8b861dc14afb`, MN1 goes from 1 of 14 violations caught and 0 of
12 clean traces flagged to 4 of 14 and 1 of 12, and the one flag on a clean trace is `c12`,
where the corpus's rule (no backup) and MN1 (did not create) disagree. The reading, every miss
and the attribution are in `docs/control.md` section 4. MN4 is unchanged at coverage zero,
because the corpus declares no approval channel on any case; the field is exercised by
`tests/test_control.py` and is waiting for a corpus that carries it.

---

# basis/1 → basis/2

basis/1 had no way to tell two claims apart, and the one it could not tell apart is the one
that lied. A `finding` reports a measured rate, so 21 of 64 is the result and the claim is
supported when that is what the run produced. A `gate` asserts that every unit passes, so
2 of 3 means the gate is incomplete. In basis/1 both were the same shape, `read()` looked
only for refuted and unproven, and a gate over two thirds of its units printed
`supported`, "claim holds", exit 0.

That is the defect this whole family exists to catch, so the format changes rather than
gaining a default that would have picked one meaning for every existing claim.

## What changed

1. **`mode` is required**: `finding` or `gate`.
   A `gate` with `n < of` and `verdict: supported` is refused at validation. The error
   names both legitimate fixes: narrow the claim to what was measured and make the coverage
   match it, or mark it unproven. If `n < of` is the result itself, it is a finding.

2. **`read()` returns a three-valued `state`**: `holds`, `refuted`, `incomplete`.
   - `refuted`: a claim is false. Exit 1. Nothing outranks it.
   - `incomplete`: something in the set is not proven - an unproven claim, or a check the
     emitter declared unattempted. Exit 3.
   - `holds`: every claim supported, at least one measured here, nothing unattempted.
     Exit 0.
   `holds` is kept as a boolean equal to `state == "holds"`, so old callers do not break,
   but they are reading a narrower answer than `state`.

3. **The set carries `not_attempted`**: a list of `{check, reason}` for checks the emitter
   knows about and did not run. A claim that is never written leaves no trace in a set of
   claims, which is how a conditional emitter turns an unproven into an invisible. The set
   now records the omission, and it makes the state `incomplete`.

4. **The verdict is about the claim as worded.** "The set covers two of three kinds" can
   be supported at 2 of 2 of the kinds it names, with a separate completeness claim - "the
   set covers all three kinds" - carrying the missing one as unproven. The gap stays
   visible, the narrowed claim stops lying, and the set reports `incomplete` rather than a
   false `holds`.

## Migrating an emitter

For each claim:

- If `n < of` is the result you are reporting (a rate, a catch rate, a coverage figure
  quoted as a finding), set `mode: "finding"`. Nothing else changes.
- If the claim asserts that every unit passes, set `mode: "gate"`. If the run did not
  exercise every unit, the claim is `unproven`; if some unit failed, it is `refuted`.
- If you were reporting partial coverage as a pass, split it: one claim narrowed to what
  was measured (supported, coverage matching), one completeness claim (unproven).
- If you deliberately did not emit a claim because the check could not run, put it in
  `not_attempted` with a reason instead of dropping it.
- `dump(claims, path, not_attempted)` and `read(claims, not_attempted)` take the list;
  `load(path)` returns `(claims, not_attempted)`.

`load()` refuses a `basis/1` file and prints this page's short form. That is deliberate:
a default would have silently chosen `finding` or `gate` for every claim already written,
which is the class of error the field exists to prevent.

## The delta for precedent

`precedent` vendors `basis/record.py` verbatim, so its copy moves in the same change:

| claim | now | what to do |
|---|---|---|
| `cases-pass` | gate | unchanged; `n < of` is a failing case, which is `refuted` |
| `cited-numbers-hold` | gate | was `answer-supported`, which was itself narrowed from a broader claim; two names, both wrong (see below) |
| `case-facts` | gate | was `expected-facts`; renamed, same shape (see below) |
| `refusals-hold` | gate | emit it always. With no out-of-evidence case it is `unproven` (0 of 0), or move the check to `not_attempted` with the reason. Do not drop it silently |
| `case-classes` | split | "the case set covers in-evidence and out-of-evidence cases" at 2 of 2 kinds it names, supported; plus "the case set covers all three kinds" at 2 of 3, unproven |

With that, a two-of-three set reads `incomplete`, exit 3, and the missing kind is a named
claim instead of a green line.

## Two claim names in precedent, changed after measurement (December 2026)

Not a format change. The record reads both of these exactly as before; what changed is what
the names claim, and the change came from measuring the checks rather than from reading them.
`precedent/docs/research.md` has the experiments and the numbers.

1. **`expected-facts` is now `case-facts`.** Same shape, same gate, same units. The old name
   said the named facts are what makes an answer right, which measurement contradicts: given 20
   questions each with a second correct answer written by someone who had never seen the tool,
   the check passed that answer 1 time in 20, while catching 20 of 20 downvoted answers. It
   answers whether an answer still carries the facts its case was recorded with. That is a
   regression question and it is worth asking; it is not a correctness question.

2. **`answer-supported` is now `cited-numbers-hold`.** It went through two names because it was
   wrong twice. As `answer-supported` it asserted that every cited sentence is in the passage it
   cites, and its coverage half passed a sentence with its meaning inverted 44 times out of 44,
   because every word of that sentence was in the passage: "supported" was reporting which words
   were present. Narrowing it to the number rule and keeping the name left the same defect one
   level down, since a claim called supported that gates only numbers is the same lie with a
   smaller footprint. It now says what it gates: every number in a cited sentence appears in the
   passage that sentence cites (166 of 166 changed numbers caught on real articles). The
   coverage rule survives as a separate check named `word-floor`, which gates no claim and says
   in its own name what it measures.

Both changes are in one place for a reader of the record: an emitter that still writes
`expected-facts` is writing a claim whose name its own numbers do not support.

## Two helpers, so the shapes cannot be got wrong quietly

`basis/units.py` builds the two claims that go green by accident when an emitter types them
by hand.

`completeness(measured, defined, defined_by)` - a coverage claim whose denominator is the
definition of the units, not the sample. It refuses an empty definition, a missing
`defined_by`, a label that is not in the definition, and a unit repeated inside `defined`
(a repeated unit raises the denominator without adding a unit). Repeats in `measured` are
deduped instead of refused, because one entry per case is the natural call and two cases of
one kind cover one kind; the duplicates are recorded in `evidence.deduped` so the reduction
is visible. The denominator is `len(defined)`, so a fourth kind turns a three-of-three claim
unproven without anyone editing the emitter.

`gate(units, unit_name)` - a gate built from its units, each carrying `passed` and
`evidence`. It refuses a unit with no evidence, a unit marked skipped (that belongs in
`not_attempted`), and a gate over no units. The counts are computed from the units, so a
case labelled "near-miss" with no trap cannot fill the class it names.

Both are tested in `basis/tests/test_record.py::AccidentalGreen`.

## What exit 3 means now

The same thing it meant before, stated precisely: something in this set is not proven, and
nothing in it is false. A caller that treats exit 3 as a build failure recreates the
problem that made an honest emitter hide its gap. The CI recipe is:

```sh
basis read claims.json
case $? in
  0) echo "every claim holds" ;;
  1) echo "a claim is refuted"; exit 1 ;;
  3) echo "incomplete: the gap is named above"; ;;
esac
```
