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
python3 -m unittest discover -s tests -p 'test_*.py'   # 38 tests, no dependencies
python3 -m basis.cli read examples/claims.json         # a real set: 12 claims, exit 1
```

```
basis read  examples/claims.json  (basis/2)
  12 claims, 9 measured here, 6 supported, 6 refuted, 0 unproven  ->  refuted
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
| `basis/cli.py` | `basis read`, plus two reference instruments |
| `basis/instruments/` | `citation` (a quote is the text at the lines it cites) and `truncation` (how much text an index drops), as worked instruments |
| `basis/emitters.py` | five reference emitters that read other tools' existing output |
| `examples/claims.json` | a real set, with the transcript that produced it |
| `docs/instruments.md` | every tool in this family, what it answers, and whether it emits basis today |
| `docs/writing-an-emitter.md` | the pattern, a 30-line worked example, and the four mistakes |
| `docs/good-first-issues.md` | bounded work, each with a done condition |

## Status, honestly

Of the eight tools in this family, **one speaks basis today** - `precedent`, which
vendors the record verbatim, on `basis/1`. Five more are bridged by example emitters in
`basis/emitters.py`, which read output those tools already write. Two are not bridged at
all. `docs/instruments.md` has one row per tool with what it would take; nothing in this
repository claims an integration that does not exist.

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
