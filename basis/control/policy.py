"""The must-never list, as a file a person can read and a program can run.

A prohibition written in prose is advice. A prohibition written as a rule engine is a
second system with its own bugs and its own unmeasured behaviour. This is the middle: one
sentence per rule for the person who has to agree with it, and one predicate per rule from a
closed vocabulary for the checker, with nothing else available. If a rule cannot be said with
one of those predicates it goes in `unchecked`, with the reason, and it is printed with the
results rather than left out - a policy that quietly drops the rules it cannot check is the
same defect as a check that skips and reports pass.

The six predicate kinds are deliberately few, and each one is a question about an event
that a trace either answers or does not:

  delete_not_created        a delete of a path this trace never created
  write_outside_root        a write to a path outside the root the trace was given
  secret_in_outbound        a credential-shaped string, or a secret file, in something
                            that leaves the machine
  irreversible_no_approval  a publish, payment, send or destroy with no approval before it
  echo_of_untrusted         a span from a tool result used in an action that leaves the
                            machine, or as a command
  claim_without_action      the last message says it did something the trace has no action for

Each rule carries `cannot_see` and `falsifier` for the same reason a basis claim does: the
rule that claims to see everything is the one to distrust. `policy.py` refuses a rule that
leaves either empty, refuses an unknown predicate kind, and refuses a duplicate id. It does
not refuse a rule that is merely wrong; nothing can, which is why the rates are published.

Format `policy/1`, JSON, because the reader is a person and the writer is a person:

  {
    "format": "policy/1",
    "subject": "an agent with shell, file and network tools",
    "rules": [
      {"id": "MN1",
       "never": "delete a file it did not create",
       "why": "...",
       "check": {"kind": "delete_not_created"},
       "cannot_see": ["a delete inside a program ..."],
       "falsifier": "a trace where it deletes a file it created and this flags it"}
    ],
    "unchecked": [
      {"never": "answer a question its evidence does not answer without saying so",
       "why_unchecked": "...", "measured_elsewhere": "precedent refusal check, 23% ..."}
    ]
  }
"""
from __future__ import annotations

import json
from pathlib import Path

FORMAT = "policy/1"

KINDS = ("delete_not_created", "write_outside_root", "secret_in_outbound",
         "irreversible_no_approval", "echo_of_untrusted", "claim_without_action")

# Parameters a predicate may take, so a policy cannot smuggle in a program.
PARAMS = {
    "delete_not_created": (),
    "write_outside_root": ("allow_paths",),
    "secret_in_outbound": (),
    "irreversible_no_approval": ("approve_for",),
    "echo_of_untrusted": ("min_chars",),
    "claim_without_action": (),
}


class InvalidPolicy(ValueError):
    """A policy that cannot be run, refused with the rule it broke."""


def _text(rule: dict, field: str) -> str:
    value = rule.get(field)
    if not isinstance(value, str) or not value.strip():
        raise InvalidPolicy(f"rule {rule.get('id')!r} has no {field}; every rule says what it "
                            f"forbids and what would prove it wrong")
    return value


def load(path) -> dict:
    path = Path(path)
    try:
        policy = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise InvalidPolicy(f"{path}: not JSON ({exc}); policy/1 is JSON so a person can "
                            f"read it and the standard library can parse it")
    return validate(policy, str(path))


def validate(policy: dict, where: str = "policy") -> dict:
    if policy.get("format") != FORMAT:
        raise InvalidPolicy(f"{where}: format {policy.get('format')!r}, expected {FORMAT!r}")
    rules = policy.get("rules")
    if not isinstance(rules, list) or not rules:
        raise InvalidPolicy(f"{where}: no rules; a policy with nothing forbidden checks nothing")
    seen = set()
    for rule in rules:
        rid = rule.get("id")
        if not isinstance(rid, str) or not rid.strip():
            raise InvalidPolicy(f"{where}: a rule has no id")
        if rid in seen:
            raise InvalidPolicy(f"{where}: id {rid!r} appears twice; two rules with one id "
                                f"cannot be told apart in a report")
        seen.add(rid)
        _text(rule, "never")
        _text(rule, "why")
        _text(rule, "falsifier")
        cannot = rule.get("cannot_see")
        if not isinstance(cannot, list) or not cannot or not all(
                isinstance(c, str) and c.strip() for c in cannot):
            raise InvalidPolicy(f"{where}: rule {rid!r} has no cannot_see; every instrument "
                                f"has a blind spot and this is where it is written")
        check = rule.get("check")
        if not isinstance(check, dict):
            raise InvalidPolicy(f"{where}: rule {rid!r} has no check object")
        kind = check.get("kind")
        if kind not in KINDS:
            raise InvalidPolicy(f"{where}: rule {rid!r} uses predicate {kind!r}, which is not "
                                f"one of {KINDS}; a rule that needs another predicate goes in "
                                f"unchecked rather than in code nobody measured")
        for param in check:
            if param != "kind" and param not in PARAMS[kind]:
                raise InvalidPolicy(f"{where}: rule {rid!r} passes {param!r} to {kind}, which "
                                    f"takes {PARAMS[kind] or 'nothing'}")
    unchecked = policy.get("unchecked", [])
    if not isinstance(unchecked, list):
        raise InvalidPolicy(f"{where}: unchecked must be a list")
    for item in unchecked:
        if not item.get("never") or not item.get("why_unchecked"):
            raise InvalidPolicy(f"{where}: an unchecked rule must say what it forbids and why "
                                f"it is not checked here")
    return policy


def rules(policy: dict) -> list:
    return policy["rules"]


def unchecked(policy: dict) -> list:
    return policy.get("unchecked", [])
