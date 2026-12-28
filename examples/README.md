# A real set

`claims.json` is the output of a run on 27 December 2026, not a hand-written example.
`transcript.txt` is the run's own log.

**Subject.** `github-talker`'s chunker, before and after the pull request that fixed its line
boundaries (`723514e` → `c3b9e0d` → `261fdb2`), run over a corpus that is not that repository:
`undone`, 170 files.

**What it contains.** Twelve claims: two citation checks on the chunker (refuted, 10 of 600
and 2 of 461), two controls (supported, 92 of 92 and 106 of 106), two truncation checks
(refuted: `catalog.json` is 2.9% indexed, 100,232 characters in no chunk at all), the
project's own test suite (supported, 27 of 27), a retrieval gate (refuted, 6 of 46 dev
questions broke), a protocol-library validator (supported, 23 of 23), a mutation check
(refuted: one kept test killed 0 of 3 mutants), a reviewer catch rate (supported, 21 of 64 -
a finding), and an Android unit-test run (supported, 159 of 159). One check was not attempted
and is named: `mutation kill for toylib.normalize`.

**Reading it.**

```console
$ python3 -m basis.cli read examples/claims.json
  ... 6 supported, 6 refuted, 0 unproven  ->  refuted
$ echo $?
1
```

The set is `refuted` because six claims are false, not because the run failed. That is the
point of the record: the same run produced six green results and six red ones, and the red
ones name the line, the file and the count.

**Six refutations, five findings.** `citation-before` and `citation-after` are one chunker defect
before and after its fix: 10 of 600 chunks quoted less than the range they cited at `723514e`,
and 2 of 461 did at `c3b9e0d`. Both are correctly refuted as gates, and counting them as two
independent failures would overstate what this set found.

**This is a snapshot, and it has a date.** Every claim was measured on 27 December 2026, over the
commits named in its own `basis` line: github-talker's chunker at `723514e` and `c3b9e0d`, undone
at `66c17e2`, vault-bookmarks at `db71749`, the trueline demo corpus as it stood that day, and
swarmtest's checked-in demo. A refuted claim here is a fact about that commit, not a claim about
today; open the `basis` line before treating one as current. Where a claim has been re-measured
since, the new measurement belongs in the claim, not in this paragraph.
