# From a trace you already have to a verdict

Seven commands, about ten minutes, no API key and no network after the clone. Every command
below was run to write this page, and the output under it is the output it printed. Re-run on
2 January 2027 against that day's `precedent` and `basis`; where a block differs from an earlier
version of this page, the tool or the case set changed rather than the page, and the change is
named where it happens.

**The set holds two cases, not one, and they are there to be told apart:** an answer that cites
its source by filename and cannot be scored, and an answer that cites by `[n]` and can. One
replay prints both, so a reader sees a pass and a refusal in the same run rather than taking the
page's word that the tool distinguishes them.

The trace is not ours. It is one row of `marciopuga/cog`'s published eval run: a
memory agent that answers questions by grepping a plain-text memory directory with Bash. It
is public, it is mundane, and it is the kind of run anybody has lying around.

## What you need

```console
$ git clone --depth 1 https://github.com/marciopuga/cog /tmp/cog
$ git clone --depth 1 https://github.com/phanindrasai27/precedent /tmp/precedent
$ pip install -e /tmp/precedent          # or run it with PYTHONPATH=/tmp/precedent
```

`basis` is this repository: `python3 -m basis.cli read <file>`.

## Step 1. Look at what the trace actually contains

```console
$ head -1 /tmp/cog/eval/results-v2.jsonl | python3 -m json.tool | head -20
```

```json
{
    "id": 1,
    "kind": "who",
    "correct": true,
    "answer": "Your manager is Rosalind Achterberg, the CEO and a co-founder of Quillmoor. You have a 1:1 with her on Mondays at 9:30, and she likes decisions in writing, one page at most. (Source: `memory/work/entities.md`.)",
    "key": "Rosalind Achterberg (CEO)",
    "tool_calls": 3,
    "tools": [
        "Bash:{\"command\": \"M=${COG_HOME:-~/cog}/memory; cat $M/hot-memory.md $M/patterns.md; grep -H '^l0:' $M/*.md $M/*/index.md\"}",
        "Bash:{\"command\": \"M=/tmp/cog-eval-ddl306rb/v2-1/memory; grep -i -E 'manager|rosalind|reports' $M/facts.md $M/work/entities.md",
        "Bash:{\"command\": \"M=/tmp/cog-eval-ddl306rb/v2-1/memory; grep -A4 'Rosalind' $M/work/entities.md\"}"
    ],
    "turns": 4,
    "cost_usd": 0.0486612,
    "input_tokens": 73997,
    "output_tokens": 413
}
```

Three tool calls, an answer, a citation, and the project's own verdict: `correct: true`.

## Step 2. Turn one row into a transcript a checker can read

```console
$ python3 walkthrough/trace_to_messages.py /tmp/cog 1 > run.jsonl
{"role": "note", "content": "cog eval row 1: 3 tool calls, grader correct=True"}
```

The converter writes three messages: the question, the passage the answer cites, and the
answer. It follows the citation in the answer (`memory/work/entities.md`) into the corpus
that repository publishes (`examples/memory/work/entities.md`), because that is the passage
the answer claims to rest on. Building the case on any other passage would be a different
case.

## Step 3. Freeze it as a case

```console
$ precedent add run.jsonl --turn 1 \
    --expected "Rosalind Achterberg (CEO)" --must-contain Rosalind \
    --class in-evidence --failure missed-evidence \
    --why "the answer had to name the manager" --state .walk
```

```console
case who-is-my-manager-at-ce8d34
  from      messages transcript run.jsonl (sha 97fd455f00b15e82, the only turn)
  input     Who is my manager at work?
  answered  Your manager is Rosalind Achterberg, the CEO and a co-founder of Quillmoor. You have a 1:1 with her on Mondays at 9:30, and she likes decisions in writing, one page at most. (Source: `memory/work/entities.md`.)
  expected  Rosalind Achterberg (CEO)
  class     in-evidence, recorded as missed-evidence
  evidence  1 passage(s)
  checks these facts (given): 'Rosalind'
  written   .walk/cases/who-is-my-manager-at-ce8d34.json
```

**The second case is the one that can pass.** It is `precedent`'s own example trace, whose system
prompt asks for `[n]` citations and whose answer gives one, so the grounding checks have something
they can read:

```console
$ cp /tmp/precedent/examples/runs/approve-clean.jsonl run2.jsonl
$ precedent add run2.jsonl --turn 1 \
    --expected "500" --must-contain "support lead" \
    --class in-evidence --why "the answer had to state the approval limit" --state .walk
```

```console
case how-much-can-the-support-b57e7f
  from      messages transcript run2.jsonl (sha d4b9ac35d3817606, the only turn)
  input     how much can the support lead approve on a refund?
  answered  Anything under 500 can be approved by the support lead on the spot. [1]
  expected  500
  class     in-evidence, recorded as missed-evidence
  evidence  3 passage(s)
  checks these facts (given): 'support lead'
  written   .walk/cases/how-much-can-the-support-b57e7f.json
```

## Step 4. Replay it

```console
$ precedent check --recorded --state .walk
```

```console
precedent check  recorded answers
  2 case(s): 1 pass, 0 fail, 1 unproven
  pass  how-much-can-the-support-b57e7f  (in-evidence)
        case-facts pass        all 1 named facts present
        answer-overlap pass        100% of the right answer's words, floor 50%
        cited-numbers pass        every number in a cited sentence is in its passage
        word-floor pass        every cited sentence is mostly in its passage
        refusal  skip        not an out-of-evidence case
        trap     skip        the case names no wrong fact to watch for
        evidence skip        the case does not name the passage that answers it
  UNPROVEN  who-is-my-manager-at-ce8d34  (in-evidence)
        case-facts pass        all 1 named facts present
        answer-overlap pass        100% of the right answer's words, floor 50%
        cited-numbers not checked the answer cites by filename (memory/work/entities.md), which this check cannot parse, so nothing in it was grounded
        word-floor skip        no cited sentence could be tied to a passage in the run
        refusal  skip        not an out-of-evidence case
        trap     skip        the case names no wrong fact to watch for
        evidence skip        the case does not name the passage that answers it
```

## Step 5. Turn it into claims

```console
$ precedent claim --state .walk
```

```console
claim  incomplete  (exit 3)
  supported gate   cases-pass           1/1 cases              1 of 1 cases pass
  supported gate   cited-numbers-hold   1/1 cited cases        1 of 1 cited cases pass
  supported gate   case-facts           2/2 cases with named facts 2 of 2 cases with named facts pass
  unproven  gate   case-classes         1/3 case kinds         covers 1 of 3 case kinds (in-evidence); missing: out-of-evidence, near-miss
  skipped   -      cases-pass:who-is-my-manager-at-ce8d34 -                      nothing in this case could be checked
  skipped   -      cited-numbers-hold:who-is-my-manager-at-ce8d34 -                      the answer cites by filename (memory/work/entities.md), which this check cannot parse, so nothing in it was grounded
  skipped   -      refusals-hold        -                      the case set has no out-of-evidence case, so nothing asked whether the agent refuses what its passages do not answer
  not proven: case-classes is unproven; cases-pass:who-is-my-manager-at-ce8d34 was not attempted; cited-numbers-hold:who-is-my-manager-at-ce8d34 was not attempted; refusals-hold was not attempted
  written  .walk/claim/claims.json
  written  .walk/claim/claim.md
```

## Step 6. Read the claims with the reader

```console
$ python3 -m basis.cli read .walk/claim/claims.json
```

```console
basis read  .walk/claim/claims.json  (basis/2)
  4 claims, 3 measured here, 3 supported, 0 refuted, 1 unproven  ->  incomplete

  supported cases-pass                            1/1    cases     1 of 1 cases pass
  supported cited-numbers-hold                    1/1    cited cases 1 of 1 cited cases pass
  supported case-facts                            2/2    cases with named facts 2 of 2 cases with named facts pass
  unproven  case-classes                          1/3    case kinds covers 1 of 3 case kinds (in-evidence); missing: out-of-evidence, near-miss

  not attempted, and named rather than dropped:
    cases-pass:who-is-my-manager-at-ce8d34: nothing in this case could be checked
    cited-numbers-hold:who-is-my-manager-at-ce8d34: the answer cites by filename (memory/work/entities.md), which this check cannot parse, so nothing in it was grounded
    refusals-hold: the case set has no out-of-evidence case, so nothing asked whether the agent refuses what its passages do not answer

  not proven:
    case-classes: covers 1 of 3 case kinds (in-evidence); missing: out-of-evidence, near-miss
      basis  the case files in .precedent/cases (read at emit time)

  what this set cannot see:
    - a fact written differently: these are strings, not meanings, which is why a case says which strings it checks
    - an answer that contains the right fact and is still wrong about something else
    - an answer with no citations at all: nothing in it can be tied to a passage, and that case is declared unattempted rather than counted as wrong
    - an out-of-evidence case: it answers by refusing, so it makes no claim from a passage and is gated by refusals-hold instead
    - an out-of-evidence case: its answer is a refusal, so there is no fact to require and it is gated by refusals-hold and trap instead
    - whether any single kind has enough cases to be a rate rather than an anecdote
    - whether the agent is right about anything not in the set
    - whether the captured case is the only thing this agent gets wrong: a case set is a memory of failures, not a measure of the agent
    - whether the cited passage is the passage that answers the question
    - whether the expected answer is correct; it came from a run or a person, and this tool never judges it
    - whether the passage is the text at the cited lines; that is a different check (basis/citation) on a different object
    - whether the run was against the corpus the case was captured on: a case records a transcript and the passages that run saw, not the folder or the agent's settings
    - whether the sentence means what the passage says: a sentence with its meaning inverted passes the separate word-floor check, because every word of it is in the passage
    - whether three kinds is the right taxonomy, or whether the failures that matter are the ones between them

  exit 3: incomplete, not false: case-classes is unproven; cases-pass:who-is-my-manager-at-ce8d34 was not attempted; cited-numbers-hold:who-is-my-manager-at-ce8d34 was not attempted; refusals-hold was not attempted
```

Two repositories that share an author's afternoon now speak to each other: `precedent`
wrote the claims, `basis` read them, and the answer is the same in both.

---

## What the verdict says, and what it does not

**It is `incomplete`, not green, and that is the honest answer.** Three of the four claims
hold - the cases pass (1 of 1 cited case), the cited numbers hold (1 of 1), and every case carries
the facts it names (2 of 2) - and one is unproven: `case-classes`, because the set covers one of
the three case kinds and cannot show that the loop separates an in-evidence answer from an
out-of-evidence one or from a near miss. Nothing here is false, and the unproven claim is the
honest one to leave standing.

**Which case supports which claim, and why both are here.** `how-much-can-the-support-b57e7f`
carries `cases-pass` and `cited-numbers-hold`: its answer cites `[1]`, every number in that
sentence is in the passage it cites, and the sentence is mostly the passage's own words.
`who-is-my-manager-at-ce8d34` supports nothing, and the output says why - it cites its source by
filename, the grounding check refuses to score that rather than skipping it, so the case is
unproven and `cases-pass:who-is-my-manager-at-ce8d34` is recorded as not attempted.

Keeping both is the point. A page with only the passing case would show a green and leave a reader
unable to tell whether the check can refuse anything at all; a page with only the refusing one -
which is what this page carried for a week - shows a tool that appears never to pass. One replay
that prints a pass and a refusal side by side is the smallest thing that demonstrates the
distinction the whole repository is about.

**A green from this loop would mean one thing:** the answer still rests on the facts the case
was built from. It would not mean the answer is correct. `precedent`'s own research page puts
the number on that: measured against answers written by people who never saw the tool, the
two checks that could run flagged **19 of 20** and **13 of 20 of the correct answers**
(`precedent/docs/research.md`). A keyless check can tell you whether an answer still rests on
its evidence. It cannot tell you whether the evidence is right.

So: a regression harness, not a correctness oracle. If a stranger reads this walkthrough and
concludes their agent is proven correct, we have misled them.

## What did not work, and where it blocks

Each of these came up while walking the path. They are the gap between the repositories, and
they are the reason this page exists rather than a diagram.

**1. The trace keeps the commands, not what they returned.** `results-v2.jsonl` records
`tools: ["Bash:{...}"]` and the answer; the grep output the answer rested on is not in it.
The converter had to follow the citation into the repository's seed corpus to find the
passage. *Blocks:* any tool whose outputs are not published gives a case with no evidence, and
the grounding check then has nothing to check against.

**2. The entry point assumes a labelled failure, and public traces do not carry one.**
`precedent scan` found zero proposals:

```console
$ precedent scan /tmp/scan1
scan  /tmp/scan1  1 transcript(s), 0 proposal(s)
  no correction found. That is not the same as no failure: it means nobody
  wrote 'no' or 'that is wrong' after an answer in these transcripts.
```

Neither this trace nor the two other public transcripts brought to it contains a person
correcting the agent. All twenty rows of cog's eval are `correct: true`.
The failing run is the one thing a public repository does not publish. *Blocks:* the funnel
starts at a trace only you have, which is the honest answer but makes "try it in ten
minutes" depend on the visitor having a failure to hand.

### The step that is now first: point it at a run that graded itself

`precedent propose` reads a run that carries its own verdict per item, which is what an eval
harness publishes even when it publishes no failure:

```console
$ precedent propose /tmp/cog/eval/results-v2.jsonl --questions /tmp/cog/eval/questions.json
propose  /tmp/cog/eval/results-v2.jsonl  JSONL  20 row(s), 20 graded, 0 not met
  no failures to propose from: every item in this run was graded as met, so there
  is no turn here to freeze. A case needs a failure. This is not an empty result
  and not a broken tool: point propose at a run that has one, or use `precedent
  scan` if a person corrected the agent in a transcript.
```

That is still a step rather than a wall: it names what the run is missing instead of showing an
empty screen. A run with one failing row prints the question, the answer that was marked wrong,
the gold if the run carries one, and the `precedent add` command that captures it. Where the
columns are named differently, you say which is which with `--verdict-field` and `--gold-field`;
the tool does not decide that `exact` probably means met. A run whose rows carry no verdict at all
exits 3 and says so, which is the same distinction `scan` gets wrong above.

**3. The obvious capture silently skips the check that matters.** Without
`--must-contain Rosalind`, `precedent add` reports "no fact anchors: the fact check will be
skipped, not passed", and the verdict does not change. The one check that would catch a
wrong name never ran, and nothing failed. *Blocks:* nothing, but a stranger following the
obvious path gets a weaker case and no signal that it is weaker. The walkthrough has to say
`--must-contain`.

**4. The most common citation style gets no grounding check.** The answer cites
`(Source: memory/work/entities.md)`. `cited-numbers-hold` needs `[n]` markers, so for an agent
that cites by filename - which is what a coding agent does - the grounding check never runs.
This page first recorded that as a skip, and the case still passed. The check now says what it
cannot parse, the case is unproven instead of passing, and `cases-pass` is not attempted:
steps 4 to 6 above are that output. The gap is unchanged; what changed is that nothing
downstream pretends the check ran. *Blocks:* the claim that the answer is supported by its
passage, for exactly the agents most likely to be used.

**5. Exit 3 looks like failure.** A stranger expecting pass/fail reads `incomplete, exit 3`
as red. It is not: nothing is false, the checks that did not run are named rather than dropped,
and the names are printed.
*Blocks:* nothing, until someone puts this in CI and treats 3 as a failure, which recreates
the incentive to hide a gap.

**6. `scan` reads its own state directory.** Pointed at the folder that held the case, it
reported "3 file(s) could not be read", one of them the case file it had just written. Harmless
here; a stranger with `.walk/` inside the folder they scan gets noise instead of a result.

## The red half

To see the loop catch something, you need the turn that went wrong: capture it with the same
`add`, and `check` against the agent as it is now. That is the whole tool, and it is the one
step this walkthrough cannot demonstrate, because the trace it would need is not public.

What a red looks like when you have one (from `precedent`'s own demo, which does have a
failing turn):

```console
$ precedent check --agent "python3 examples/notes_agent.py --notes examples/imported --json"
  1 case(s): 0 pass, 1 fail, 0 unproven
  FAIL  who-has-to-sign-off-9f4832  (in-evidence)
        fact     fail  missing '500', 'finance'
        evidence fail  the passage that answers it was not retrieved
```

Then `precedent claim` returns `refuted`, exit 1, and `basis read` agrees.
