# The family contract

Eleven tools, one rule: **a claim a reader can meet names the command that prints it.** This page
is the rule, the two files that carry it, and the one command that enforces it across the eleven.

It is not a wrapper, a shared package or a twelfth repository. Each tool keeps its own code, its
own tests and its own release. What they share is a format for a claim and a runner that refuses a
claim with nothing behind it.

## What was broken

The eight principles grid (`docs/principles.json`) is checked by `python3 -m basis.cli principles`.
Before this contract it reported **101 met cells of 104**, and 64 of those 101 were met by a
sentence found in a file. A quote proves one thing: that the sentence is in the file it cites. A
grep proves that. It says nothing about whether the sentence is true, and a grid that counts the
two the same cannot be contradicted by a result.

So the same run now reports **44 met by a command and 60 claimed** (2 of the 44 are red, below).
The 60 are not hidden: every one is printed, with the sentence it rests on.

## The two files a tool carries

**`claims/commands.json`** - the tool's registry. One entry per command id:

```json
{"format": "commands/1", "tool": "trueline",
 "commands": {"demo-gate": {"argv": ["make", "demo-gate"], "cwd": ".", "exit": 0,
                            "contains": "the gate failed the corpus that moved"}}}
```

`argv` is a list and there is no shell. `exit` is the code the command is expected to produce.
`contains` is text it is expected to print. An id is `tool.name`, so a cell or a claim names
`trueline.demo-gate` and the runner knows which checkout to run it in.

**`claims/basis.json`** - the tool's claim set, in the record's format (`SPEC.md`). Each claim says
what was checked, what was missed and what would prove it wrong; a measured claim names a command
id that resolves. `precedent` writes its set this way today: `make claim`.

## The rule, in the record

R3 of `basis/2` used to be satisfied by a sentence: `basis` had to contain the word "exit" and a
digit. It now requires a `command` id, and `basis` has to name that id, so the sentence and the
evidence cannot describe different commands. `emitted_at` is gone because no rule read it.

The test that matters: a claim whose id does not resolve is refused by the loader, which is what a
build runs at merge. `basis/tests/test_commands.py` holds five such refusals, including a sentence
where an id belongs and an id whose command exits differently from what its registry entry says.

## The rule, in the grid

A cell that declares `met` must name a command id. A cell with a quote and no command is counted
as `claimed`, whatever it declares, and makes the run `incomplete` rather than green. A cell that
names a command line instead of an id is refused by the runner.

The grid also carries `not_attempted`: the five tools with no cells, each with the reason its own
README gives. They are named rather than dropped, which is R6 of the record applied to the grid
itself.

## What this contract does not do

- It does not decide whether a claim is worth making, or whether a command's output means what the
  claim says it means. A cell's `note` says what its command shows and what it does not; a reader
  still has to read it.
- It does not cover every number in the family. 60 cells still rest on a sentence, and three
  thousand-odd rate-shaped strings in the eleven READMEs are not behind a command. The grid prints
  the number that matters; it does not pretend the rest is checked.
- It cannot make a broken command work. Two cells are red today because `undone` no longer carries
  the `tests/` directory its own README cites. That is a finding, not a migration failure.
