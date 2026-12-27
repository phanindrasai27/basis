# Writing an emitter

An emitter turns one tool's result into a claim set. It is usually 30 to 60 lines, it lives
in the tool it describes, and it needs nothing from this repository except the specification.
`basis/emitters.py` has five worked examples that read other tools' output; this page is the
pattern behind them.

## The shape

1. Run the tool, or read the artifact it already wrote.
2. For each question the tool answers, build **one** claim: what was checked, how much of it,
   what the check cannot see, and what would prove it wrong.
3. Put every check that did not run into `not_attempted`, with a reason.
4. Refuse rather than repair: if a claim breaks a rule, raise. A silently downgraded verdict
   hides the bug in your emitter, which is where the bug is.

## A worked example

A link checker that reports `{"checked": 40, "broken": [{"url": "...", "file": "..."}], "skipped": ["archive.org"]}`.

```python
import json
from basis.record import Claim, dump

def emit(report_path, out_path):
    r = json.load(open(report_path))
    broken = r["broken"]
    claim = Claim(
        id="links-resolve",
        subject="docs/ at the current commit",
        claim=f"every link in the docs resolves ({len(r['checked']) - len(broken)} of "
              f"{len(r['checked'])} do)",
        verdict="refuted" if broken else "supported",
        kind="measured", mode="gate",
        basis=f"linkcheck docs/ --json; exit {1 if broken else 0}",
        coverage={"n": len(r["checked"]) - len(broken), "of": len(r["checked"]), "unit": "links"},
        cannot_see=[
            "whether a page that loads still says what the link claims it says",
            "redirects: a 301 counts as resolving",
        ],
        falsifier="a link that returns 200 here and 404 when a reader clicks it",
        evidence={"broken": broken[:20]},
        emitted_by="linkcheck",
    ).validate()
    dump([claim], out_path, [{"check": "archive.org links",
                              "reason": "the checker skips them; no result to report"}])
```

Run `basis read out.json` and you get one of the three answers. Note what the emitter did
*not* do: it did not type `40` anywhere (it counts), it did not claim anything about what the
pages say, and it did not drop the skipped links.

## The four mistakes

**1. A denominator taken from the sample.** `coverage: {"n": len(kinds), "of": len(kinds)}`
is always a pass. The denominator is how many exist, read from the definition - a schema, an
enum, a config - not from what you happened to see. `basis.units.completeness()` exists so you
cannot write this by accident.

**2. Gate or finding.** A `gate` says every unit passes, so a missing unit is not a pass. A
`finding` reports a rate, so 19 of 20 is the result. Most mistakes are a finding's numbers
labelled as a gate: the sentence reads fine and the verdict is a lie. Ask which one your tool
would defend in an argument.

**3. Dropping a check instead of naming it.** If the tool could not run a check, say so in
`not_attempted`. An unproven claim and an unattempted check are different facts, and a set
with nothing missing looks complete.

**4. Boilerplate.** `cannot_see: ["not applicable"]` and a falsifier copied from another
emitter are worse than useless: they satisfy the rule and tell the reader nothing. Write the
blind spot you actually know about, in the words you would use to a colleague.

## Checklist

Before calling an emitter done, run through `SPEC.md` §7. In practice the four that fail
first:

- [ ] the numbers in the sentence are computed from the units, never typed
- [ ] `mode` matches what the claim asserts
- [ ] `cannot_see` names something a user of the tool would be surprised by
- [ ] `falsifier` names an observation someone could actually go and make

## Testing an emitter

Three tests are enough to keep one honest:

1. **A passing run** produces a set whose `basis read` is `holds`.
2. **A failing run** produces a set whose `basis read` is `refuted`, and the failing unit is
   named in `evidence`.
3. **A run where a check was skipped** produces `incomplete`, not `holds`, and the skip is in
   `not_attempted`.

If your tool can be made to produce a partial result, add a fourth: the partial result must
not be `supported`.
