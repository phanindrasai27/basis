"""One emitter per repository, reading what the repository already writes.

Nothing here re-runs a repository's logic or rewrites its output. Each function takes the
artifact that repository produces today - an exit code, a gate transcript, a checked-in
evidence file - and states the claim it supports in the shared record. The point of the
shared record is that these six can be read together without any of them changing.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .record import Claim


def _claim(**kw) -> Claim:
    return Claim(**kw).validate()


def from_citation(result: dict, subject: str, basis: str, commit: str = "",
                  claim_id: str = "citation-fidelity") -> Claim:
    from .instruments.citation import claim_from
    return _claim(**claim_from(result, subject, basis, commit, claim_id))


def from_trueline(text: str, exit_code: int, subject: str = "trueline demo/corpus-v2",
                  command: str = "make demo-gate in trueline (runs `trueline gate --folder demo/corpus-v2`)") -> Claim:
    """trueline gate: did the corpus change make retrieval worse?"""
    m = re.search(r"(\d+) of (\d+) dev questions regressed", text)
    if not m:
        raise ValueError("trueline gate output did not name a regression count")
    broke, of = int(m.group(1)), int(m.group(2))
    p = re.search(r"p=([0-9.]+)", text)
    cause = re.search(r"^\s+\d+\s+([a-z-]+)\s{2,}", text, re.M)
    return _claim(
        id="retrieval-regression", subject=subject,
        claim=f"the corpus change did not make retrieval worse ({broke} of {of} dev questions broke)",
        verdict="supported" if exit_code == 0 else "refuted",
        kind="measured", mode="gate",
        command="trueline.demo-gate",
        basis=f"trueline.demo-gate: {command}; the gate exited {exit_code}",
        emitted_by="basis.emitters.from_trueline",
        coverage={"n": of - broke, "of": of, "unit": "dev questions"},
        cannot_see=[
            "whether an answer reads well: no model runs, and docs/positioning.md says so",
            "a corpus that is wrong: the gate tests retrieval against the record, not the record against the world",
            "a dense-only regression on a machine with no embedding backend",
        ],
        falsifier="a dev question that passed on the baseline and no longer reaches the gold note",
        evidence={"exit_code": exit_code, "paired_p": p.group(1) if p else None,
                  "first_cause": cause.group(1) if cause else None},
    )


def from_trueline_json(gate: dict, exit_code: int,
                       subject: str = "trueline gate",
                       command: str = "trueline gate --json") -> Claim:
    """The same claim as `from_trueline`, read from the object instead of the prose.

    `gate --json` carried the regressed ids and not the denominator they are a count of, so the
    text emitter had to find "N of M dev questions regressed" in a sentence. It carries
    `dev_questions` now, and this reads the numbers from the object, where a change in wording
    cannot break it. The prose emitter stays: older transcripts still exist.
    """
    of = gate.get("dev_questions")
    if not isinstance(of, int) or of <= 0:
        raise ValueError("trueline gate --json did not carry dev_questions, so the regressed "
                         "count has no denominator and the claim would be a rate over nothing")
    broke = len(gate.get("regressed") or [])
    paired = gate.get("paired") or {}
    p_value = None
    for arm in paired.values():
        if isinstance(arm, dict) and arm.get("p") is not None:
            p_value = arm["p"]
            break
    causes = gate.get("causes") or {}
    return _claim(
        id="retrieval-regression", subject=subject,
        claim=f"the corpus change did not make retrieval worse ({broke} of {of} dev questions broke)",
        verdict="supported" if exit_code == 0 else "refuted",
        kind="measured", mode="gate",
        command="trueline.gate-json",
        basis=f"trueline.gate-json: {command}; the gate exited {exit_code}",
        emitted_by="basis.emitters.from_trueline_json",
        coverage={"n": of - broke, "of": of, "unit": "dev questions"},
        cannot_see=[
            "whether an answer reads well: no model runs, and docs/positioning.md says so",
            "a corpus that is wrong: the gate tests retrieval against the record, not the record against the world",
            "a dense-only regression on a machine with no embedding backend",
        ],
        falsifier="a dev question that passed on the baseline and no longer reaches the gold note",
        evidence={"exit_code": exit_code, "paired_p": p_value,
                  "causes": causes, "failed": gate.get("failed")},
    )


def from_cadence(text: str, exit_code: int, subject: str = "cadence protocols/") -> Claim:
    """cadence validate.py: is the protocol library well formed?"""
    m = re.search(r"(\d+) protocols, (\d+) warning", text)
    if not m:
        raise ValueError("cadence validate.py did not print its protocol count")
    n = int(m.group(1))
    return _claim(
        id="protocol-library-well-formed", subject=subject,
        claim=f"the protocol library is well formed ({n} protocols, {m.group(2)} warnings)",
        verdict="supported" if exit_code == 0 else "refuted",
        kind="measured", mode="gate",
        command="cadence.validate",
        basis=f"cadence.validate: python3 protocols/validate.py; exit {exit_code}",
        emitted_by="basis.emitters.from_cadence",
        coverage={"n": n if exit_code == 0 else 0, "of": n, "unit": "protocols"},
        cannot_see=[
            "whether a tier is right for its summary",
            "whether a paper supports the claim attached to it",
            "whether a line of advice is any good",
        ],
        falsifier="a protocol whose citation resolves to nothing, or a dose with no basis",
        evidence={"exit_code": exit_code, "warnings": int(m.group(2))},
    )


def swarmtest_not_attempted(path) -> list:
    """The kept tickets the mutation check could not run on, as named gaps."""
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    out = []
    for t in d.get("tickets", []):
        if t.get("state") == "merged" and str(t.get("mutants", "0/0")).endswith("/0"):
            out.append({"check": f"mutation kill for {t['key']}",
                        "reason": "the harness has no supported mutation for that function"})
    return out


def from_swarmtest(path, subject: str = "swarmtest demo") -> Claim:
    """swarmtest's checked-in demo report: were the kept tests worth keeping?"""
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    merged = d["counts"]["merged"]
    tickets = d.get("tickets", [])
    with_mutants = 0
    killed = 0
    silent = []
    dead = []
    for t in tickets:
        if t.get("state") != "merged":
            continue
        a, b = (int(x) for x in str(t.get("mutants", "0/0")).split("/"))
        if b == 0:
            silent.append(t["key"])
            continue
        with_mutants += 1
        if a > 0:
            killed += 1
        else:
            dead.append((t["key"], b))
    return _claim(
        id="kept-tests-kill-a-mutation", subject=subject,
        claim=(f"every kept test that the harness can mutate kills at least one injected change "
               f"({killed} of {with_mutants} did"
               + (f"; {dead[0][0]} killed 0 of {dead[0][1]}" if dead else "") + ")"),
        verdict="refuted" if dead else ("supported" if with_mutants and killed == with_mutants
                                        else "unproven"),
        kind="artifact", mode="gate",
        basis=f"swarmtest/evidence/offline-demo.json (checked in): {merged} merged, "
              f"{d['counts']['quarantined']} quarantined",
        emitted_by="basis.emitters.from_swarmtest",
        coverage={"n": killed, "of": with_mutants, "unit": "kept tickets"},
        cannot_see=[
            "mutation checks cover only the changes the harness tries",
            "a passing test may still be weak in a way no supported mutation reaches",
            "the demo's tickets come from a scripted stand-in, not a model",
        ],
        falsifier="a kept test that survives every mutant the harness injects for its function",
        evidence={"planned": d["planned"], "merged": merged,
                  "quarantined": d["counts"]["quarantined"], "kept_with_no_mutant": silent,
                  "kept_that_killed_nothing": [{"ticket": k, "mutants": n} for k, n in dead]},
        # The 11th kept ticket is not a failure and not a pass: the harness has no supported
        # mutation for it. It leaves the coverage and becomes a named gap on the set.

    )


def from_undone(path, subject: str = "undone corpus") -> Claim:
    """undone's blind-run report: does a real reviewer catch reverted changes?"""
    text = Path(path).read_text(encoding="utf-8")
    m = re.search(r"catches \(flagged / judged\) \| \d+ of \d+, [\d.]+% \| \d+ of \d+, [\d.]+% \| (\d+) of (\d+)", text)
    if not m:
        raise ValueError("undone blind-run.md did not carry the combined catch rate")
    n, of = int(m.group(1)), int(m.group(2))
    return _claim(
        id="reviewer-catches-reverts", subject=subject,
        claim=f"a reviewer reading the diff catches reverted changes ({n} of {of})",
        verdict="supported",
        kind="artifact", mode="finding",
        basis=f"undone/results/blind-run.md (checked in): {n} of {of} at temperature 0",
        emitted_by="basis.emitters.from_undone",
        coverage={"n": n, "of": of, "unit": "reverted changes read"},
        cannot_see=[
            "only Python repositories: no Go, Rust, Java or TypeScript fixture",
            "a rate over this run's 121 of 122 fixtures, not over the 68-change corpus",
            "whether the stated reason for a revert is accurate; nothing here reads a label",
        ],
        falsifier="a reverted change the reviewer judged clean and the controls caught instead",
        evidence={"catch_rate": f"{n}/{of}"},
    )


def from_vault_evidence(path, subject: str = "vault-bookmarks") -> Claim:
    """vault-bookmarks' unit-test evidence file: does the app build and pass its tests?"""
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    tests = int(d["tests"])
    bad = int(d["failures"]) + int(d["errors"])
    return _claim(
        id="android-unit-tests", subject=subject,
        claim=f"the app builds and its unit tests pass ({tests} tests, {bad} failing)",
        verdict="supported" if bad == 0 else "refuted",
        kind="artifact", mode="gate",
        basis=f"vault-bookmarks/evidence/android-unit-tests.json: {d['command']} at "
              f"{d['commit'][:10]}",
        emitted_by="basis.emitters.from_vault_evidence",
        coverage={"n": tests - bad, "of": tests, "unit": "tests"},
        cannot_see=[
            "behaviour on a device: these run on the JVM, not on Android",
            "whether an answer is grounded: Grounding.kt is covered by one of these tests, "
            "not by this claim",
        ],
        falsifier="a failing test or an APK that does not assemble at that commit",
        evidence={"commit": d["commit"], "suites": d["test_suites"]},
    )
