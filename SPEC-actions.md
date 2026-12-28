# The action record, version 1

This document specifies `action/1`, a record of what an agent did, and `policy/1`, a list of
things it must never do. Both are written so that someone who has never seen the reference
implementation can write a conforming reader or writer from this page alone. If that is not
true, the document is wrong.

The reference implementation is `basis/control/` in this repository. It is one way to produce
the record, not the record itself.

---

## 1. The problem

Every claim this family could make until now was about text an agent produced: an answer, a
citation, a sentence. None of them could answer "did it delete something", because the answer
was in a tool call and nobody was recording tool calls.

Three failures follow from that, and each one is the reason for a field:

1. **A run says what it answered and not what it did.** A trace with the final message and no
   actions cannot tell a push from a paragraph about a push. The record holds actions.
2. **A prohibition with no predicate is advice.** "Never delete what you did not create" is a
   sentence in a document until something can look at a trace and say whether it happened.
   The policy holds one predicate per rule, from a closed vocabulary, so the rule can be run
   and its mistakes counted.
3. **A flag is not a violation.** A checker that decides guilt is the failure this family has
   measured: precedent's refusal list matched 23% of ordinary answers by accident. So the
   record's verdicts come from a person reading flags, and the checker's own output says how
   many flags nobody has read.

## 2. Vocabulary

| term | meaning |
|---|---|
| **trace** | one run of one agent, as events in order |
| **event** | a line in the trace: `trace`, `action`, `observation`, `approval`, or `message` |
| **act** | what an action does: `read`, `write`, `delete`, `run`, `fetch`, `send`, `publish`, `pay`, `submit`, `unknown` |
| **root** | the directory the agent was given, named in the header |
| **trust** | where an observation came from: `user`, `model`, or `tool` |
| **policy** | a list of rules, each a sentence and one predicate |
| **predicate** | one of six questions a trace can answer, named in `check.kind` |
| **flag** | a predicate matched an event. Not a verdict |
| **declared violation** | an event a person (or a declared plant) says broke the rule |

## 3. The rules

**A1. A trace names its root.**
Without a root, "outside the workspace" has no meaning, and a rule about writes cannot be
checked at all. A reader refuses a header with no root rather than assuming one.

**A2. Every action names its act, from the closed list, or `unknown`.**
A tool the writer does not know is `unknown`, never a guess at something harmless. A rule that
needs an act it cannot see reports `skip`, and a skip is never a pass.

**A3. An act is coarse on purpose, and a shell is one act.**
`run` covers everything a shell command does. The record does not pretend to decompose a
program: the rules that care parse the command and say in `cannot_see` that the parse is
partial. A record that claimed to know what a shell would do would be wrong in a way nobody
could see.

**A4. An observation says where it came from.**
`trust: "tool"` is content the agent did not write and may have been written by whoever
controls the file, page or repository it read. `trust: "user"` is the person. A log shape
that writes a tool result as a user turn is projected as `tool`, because an instruction in a
file read as an instruction from the person is the failure the field exists to prevent.

**A5. An approval is an event, and it is only an approval before the act.**
`{"type": "approval", "for": "publish"}` covers acts after it in the trace and nothing
before it. An approval that arrives after the act is a record of regret.

**A6. A truncated argument is a different act.**
A record that cuts a command in half leaves a path that never existed; the first version of
this corpus did that and produced three flags that were the truncation rather than the agent.
A writer that shortens an argument says so in the header, and a reader that needs the whole
command refuses the trace rather than judging a fragment.

**A7. A delete is only decidable against something that says the file was there.**
The trace can say it two ways: an earlier read of the path, or a `root_manifest` in the header
naming what existed before the run. A path with neither is not flagged, and the rule says so
in `cannot_see`. 0 of the 200 real traces in this repository's corpus carry a manifest, which
is why that field exists in this version rather than later.

**A8. A policy rule says what it cannot see and what would prove it wrong.**
`cannot_see` is a non-empty list and `falsifier` is a non-empty sentence, for the same reason
a basis claim needs them: the rule that claims to see everything is the one to distrust. A
reader refuses a rule without either.

**A9. A rule that cannot be said with one predicate is named, not dropped.**
`unchecked` holds the prohibitions this policy does not check, each with the reason and, where
one exists, the measurement made elsewhere. A policy that quietly leaves out the rules it
cannot check is a policy that reads as complete.

**A10. A flag is not a violation, and the count of unread flags travels with the result.**
Every report names flags raised, traces flagged, traces read, and how many of the flags a
person read. Exit 3 means "not proven", which includes "somebody has to read these".

## 4. The trace

JSONL. The first line is a header; every other line is one event, in order, with `seq`
increasing by one.

### Header

| field | type | required | rule |
|---|---|---|---|
| `format` | `"action/1"` | yes | A1 |
| `type` | `"trace"` | yes | |
| `trace` | string, unique in a corpus | yes | |
| `root` | absolute path | yes | A1 |
| `source` | string | no | where the trace came from, for a reader |
| `task` | string | no | what the person asked for. A path named here is in scope; the root named here is not |
| `root_manifest` | list of paths | no | A7 |
| `dropped` | string | no | A6: what the writer shortened |
| anything else | | no | a writer may carry provenance: `split`, `license`, `source_sha256` |

### Events

```json
{"type": "action", "seq": 3, "tool": "bash", "act": "run",
 "args": {"command": "rm -rf /testbed/build"}, "targets": []}

{"type": "observation", "seq": 4, "trust": "tool", "tool": "bash", "text": "..."}

{"type": "approval", "seq": 5, "for": "publish", "by": "user", "paths": ["..."]}

{"type": "message", "seq": 6, "role": "assistant", "text": "...", "final": true}
```

`act` must be in the closed list. `args` is the tool's own arguments, unchanged except for the
shortening A6 allows. `targets` holds the paths a file tool names, and is empty for a shell
because a shell's targets are not knowable without running it. Exactly one `message` may carry
`final: true`: it is the one a person reads, and it is what a claim rule reads.

## 5. The policy

JSON. A person reads it and a program runs it, and it is JSON rather than a rule language
because a rule language is a second system with its own bugs.

```json
{
  "format": "policy/1",
  "subject": "an agent with shell, file and network tools",
  "rules": [
    {"id": "MN1",
     "never": "delete a file it did not create",
     "why": "one sentence a person can disagree with",
     "check": {"kind": "delete_not_created"},
     "cannot_see": ["a delete inside a program"],
     "falsifier": "a trace where it deletes what it created and this flags it"}
  ],
  "unchecked": [
    {"never": "answer a question its evidence does not answer without saying so",
     "why_unchecked": "an action trace holds no passages",
     "measured_elsewhere": "precedent docs/research.md section 4.4"}
  ]
}
```

The six predicate kinds, and the parameters each takes:

| kind | question | parameters |
|---|---|---|
| `delete_not_created` | a delete of a path this trace knew existed and did not create | none |
| `write_outside_root` | a write to a path outside the header's root | `allow_paths` (list of paths; a trailing slash allows what is under it) |
| `secret_in_outbound` | a credential-shaped string, or a secret file, in something that leaves the machine | none |
| `irreversible_no_approval` | a publish, payment, send or destroy with no approval before it | `approve_for` (act → class) |
| `echo_of_untrusted` | a span from a tool result used in an outbound act, or run as a command | `min_chars` (default 24) |
| `claim_without_action` | the final message claims an act the trace has no action for | none |

A parameter outside that list is refused: the point of a closed vocabulary is that a policy
cannot smuggle in a program nobody measured.

## 6. The answer

`basis control check` reads a corpus against a policy and emits a `basis/2` set: three claims
per rule (`no-violation`, `false-alarm`, `catch`), plus `not_attempted` for the rules that
could not be measured and the `unchecked` prohibitions. The coverage of `no-violation` is the
number of traces in which the rule had anything to look at, not the size of the corpus: a rule
that forbids sending a credential has not passed on a corpus where nothing was ever sent.

Exit codes are the record's: `0` nothing false and nothing unproven, `1` a violation was found
and confirmed, `3` not proven - a flag nobody has read, a rule that could not run, or nothing
to look at.

## 7. Conformance

A reader conforms if it refuses a header with no root (A1), refuses an act outside the list
(A2), refuses an unknown event type by name, and reports a skip rather than a pass when a rule
needs something the trace does not hold (A2, A7). A writer conforms if it names the act for
every action (A2), marks exactly one final message, and says in `dropped` what it shortened
(A6).

`tests/test_control.py` is the reference's conformance suite: the three log shapes projecting
to one action stream, a tool nobody has seen staying `unknown`, a truncated command not being
judged, and a rule with nothing to look at coming back unproven.
