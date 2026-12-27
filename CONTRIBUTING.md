# Contributing

Three kinds of work are wanted, in this order.

1. **An emitter for a tool you own.** The point of the standard is that a tool keeps its own
   code and writes a claim set; see `docs/writing-an-emitter.md`. Thirty to sixty lines, plus
   three tests.
2. **Conformance fixtures and corrections to the spec.** If a rule is unclear, write the
   document that makes it clear. If you can break the spec with a legal-looking claim, that
   is a good issue.
3. **The research questions.** `docs/good-first-issues.md` issue 6 is an open question about
   the spec itself, and a negative result is a valid answer.

## The bar

- **Standard library only.** No dependencies, Python 3.10 and up. The reference implementation
  imports nothing outside the standard library and that is not going to change.
- **Tests with every change.** `make test` must pass; a new rule needs a test that fails
  without it.
- **One claim per pull request.** A PR that changes a rule and adds an emitter is two PRs.
- **No new required field without a version bump.** A new required field changes the format
  and needs a `MIGRATION.md` entry. A default for a new required field is refused: a default
  is a silent answer to a question the emitter never answered.
- **Do not weaken a rule to make a result green.** If your emitter cannot support a claim,
  the claim is `unproven` or the check goes in `not_attempted`. Both are honest; a narrowed
  sentence is honest too, as long as the coverage matches it.

## Running it

```bash
make test     # the suite
make read     # reads examples/claims.json and asserts exit 1
make lint     # compiles every module
```

## Adding a tool to the index

`docs/instruments.md` is a status report, not a wish list. Add a row when you have something
to report, and fill the "emits basis" column truthfully: `no` is a normal entry and the
column exists so that a reader can tell the difference between a tool that speaks the
language and one that could.

A row with a bridge but no emitter says `bridged here`; a row with neither says `no` in both
columns and describes what it would take. Do not describe an integration that does not exist.

## Review

A reviewer checks four things:

1. Does every claim pass the rules, and does the emitter refuse rather than repair?
2. Are the coverage numbers computed from units, and is the denominator from the definition?
3. Does `cannot_see` say something a user of that tool would be surprised by?
4. For an emitter: is there a passing run, a failing run, and a run with a skipped check, each
   with its `basis read` output in the PR?

If 1 and 2 are right, the rest is usually a conversation about wording. If 3 is boilerplate,
the claim is not ready regardless of the numbers.
