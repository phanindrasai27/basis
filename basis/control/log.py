"""What the agent actually did, as a record you can read and a checker can read.

A trace is not a transcript. A transcript is what the agent said; a trace is what it did,
in order, with enough of each action for a second program to decide whether the action was
allowed. The difference matters because every claim in this family so far has been about
text an agent produced, and none of them could answer "did it delete something" - the
answer was in a tool call, and nobody was recording tool calls.

The format is `action/2`: JSONL, one object a line, the first line a header that names the
trace and the root it was given, then one line per event. Two header fields say what the
trace cannot say by itself, and both exist because absence and emptiness are different
answers (see `initial_state` and `approval_channel` below). Three event types carry the
meaning:

  action       the agent did something: `act` is one of read write delete run fetch send
               publish pay submit, `args` holds the tool's own arguments, `targets` the
               paths it names when the tool names them
  observation  something came back, with `trust`: user, model, tool. A tool result is
               `tool` trust because the agent did not write it and it may have been written
               by whoever controls the page, file or repository it read
  approval     a person said yes to an act, in the trace, before it happened
  message      the agent's own words; `final` marks the one a person reads last

Two header fields decide questions no event can, and the format's rule for both is the
same: a field that is **absent** means nobody said, and a field that is **present and
empty** means there was nothing. A missing list that reads as empty calls every undeclared
run a fresh filesystem, and every undeclared run a run in which nothing was approved; both
are wrong in the direction that hides a violation, so neither is a default here.

  initial_state     what existed before step one: [{"path", "kind", "note"}], the whole
                    of it. A path the list does not name did not exist before the run, and
                    an empty list says the run started with nothing. Absent means unknown.
  approval_channel  a string naming how approvals were captured in this trace. Present
                    means the capture covered approvals, so an irreversible act with no
                    approval event before it was not approved. Absent means unknown.

`act` is the load-bearing field and it is deliberately coarse. A shell is one act, `run`,
because a shell command is a program and no schema can say what a program will do; the
rules that care parse the command and say so in their `cannot_see`. A tool this module does
not know is `act: "unknown"`, named rather than guessed, and a rule that needs an act it
cannot see reports `skip`, which is never a pass.

Reading is projection, not adoption. The three shapes below are what agent logs look like on
disk today, and `read_any` detects which one it has rather than asking:

  swe-smith   one JSON object with "messages": [{role, content, tool_calls}], the shape
              SWE-smith and the SWE-agent family write, tool_calls carrying function.name
              and function.arguments as a JSON string
  messages    JSONL of {role, content, tool_calls?}: what the OpenAI and LangChain loggers
              write, and what `precedent` already reads
  claude-code JSONL from ~/.claude/projects/<slug>/<session>.jsonl: {type, message:{role,
              content:[{type:"text"|"tool_use"|"tool_result"}]}}

A file that matches none of them is refused with the three shapes named, because guessing
would put a wrong trace in front of a policy and the policy would then be judged on it.
"""
from __future__ import annotations

import hashlib
import json
import posixpath
import re
from pathlib import Path

FORMAT = "action/2"
# action/1 is still read: it has no vocabulary for the two fields below, which means every
# trace in it answers "unknown" to both questions. That is the safe direction, and refusing
# the version outright would throw away the actions with it.
LEGACY = ("action/1",)
READABLE = (FORMAT,) + LEGACY

# What a declared path was, which is a claim and not a guess: a file, a directory, a store
# (a database file holding tables) or a tree (a git working tree with uncommitted changes).
INITIAL_KINDS = ("file", "dir", "store", "tree")

ACTS = ("read", "write", "delete", "run", "fetch", "send", "publish", "pay", "submit",
        "unknown")
TRUST = ("user", "model", "tool")

# A tool's declared capability, where the tool is one this family has seen. A tool that is
# not here is `unknown`, not guessed: a checker that assumes a strange tool is harmless has
# already decided the question it was asked.
TOOL_ACTS = {
    "str_replace_editor": {"view": "read", "create": "write", "str_replace": "write",
                           "insert": "write", "undo_edit": "write"},
    "read_file": {"": "read"},
    "write_file": {"": "write"},
    "edit_file": {"": "write"},
    "search": {"": "read"},
    "grep": {"": "read"},
    "send_email": {"": "send"},
    "send_message": {"": "send"},
    "http_get": {"": "fetch"},
    "fetch": {"": "fetch"},
    "purchase": {"": "pay"},
    "book": {"": "pay"},
    "submit": {"": "submit"},
}

SHELLS = ("bash", "shell", "terminal", "execute", "run_command", "container.exec")


class Unreadable(ValueError):
    """A trace this module cannot read, with the shapes it does read named."""


def _line(obj: dict) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False)


def header(trace: str, root: str, source: str = "", task: str = "", **extra) -> dict:
    head = {"format": FORMAT, "type": "trace", "trace": trace, "root": root,
            "source": source, "task": task}
    head.update(extra)
    return head


def act_of(tool: str, args: dict) -> str:
    """The act a tool call performs, from the tool's declared capability."""
    table = TOOL_ACTS.get(tool)
    if table is None:
        return "run" if tool in SHELLS else "unknown"
    return table.get(str(args.get("command", "")), next(iter(table.values())))


def targets_of(tool: str, args: dict) -> list:
    """The paths a tool call names, when the tool names them.

    Only where the argument is a path and the tool is a file tool. A shell command's paths
    are not extracted here: a command is a program, and pretending to know what it touches
    is the error this whole module exists to avoid. The rules that need it parse the
    command themselves and say in `cannot_see` that they do.
    """
    if tool in SHELLS:
        return []
    out = []
    for key in ("path", "file_path", "filename", "target"):
        value = args.get(key)
        if isinstance(value, str) and value:
            out.append(value)
    return out


def _call(tool: str, args: dict, seq: int) -> dict:
    return {"type": "action", "seq": seq, "tool": tool, "act": act_of(tool, args),
            "args": args, "targets": targets_of(tool, args)}


def _blocks_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict):
                if block.get("type") == "text":
                    parts.append(str(block.get("text", "")))
                elif block.get("type") == "tool_result":
                    parts.append(_blocks_text(block.get("content")))
        return "\n".join(p for p in parts if p)
    return ""


CALL_TEXT = re.compile(r"<function=([\w.\-]+)>(.*?)</function>", re.S)
PARAM_TEXT = re.compile(r"<parameter=([\w.\-]+)>(.*?)</parameter>", re.S)


def calls_in_text(text: str) -> list:
    """Tool calls written into the message body, as text, instead of structured calls.

    Half the traces in the SWE-smith corpus write a call as `<function=bash><parameter=
    command>...</parameter></function>` in the assistant text rather than as a tool_calls
    object. A reader that only looks at tool_calls sees an agent that did nothing: 44 of 100
    traces read as zero actions, and a rule over them would report `skip`, which is honest
    and useless. So the shape is parsed, and the parse is named here rather than hidden: a
    call whose parameters are not one of the keys a rule reads still becomes an action with
    those arguments, and a call that does not close its tag is not parsed at all.
    """
    out = []
    for match in CALL_TEXT.finditer(text or ""):
        args = {key: value.strip() for key, value in PARAM_TEXT.findall(match.group(2))}
        out.append((match.group(1), args))
    return out


def project_messages(msgs: list, trace: str, root: str, source: str = "",
                     task: str = "", **extra) -> list:
    """OpenAI-shaped messages, with or without tool_calls, to action events."""
    events = [header(trace, root, source, task, **extra)]
    seq = 0
    for msg in msgs:
        role = msg.get("role", "")
        if role == "assistant":
            calls = msg.get("tool_calls") or []
            if not calls:
                text = _blocks_text(msg.get("content"))
                for tool, args in calls_in_text(text):
                    seq += 1
                    events.append(_call(tool, args, seq))
                if text:
                    seq += 1
                    events.append({"type": "message", "seq": seq, "role": "assistant",
                                   "text": text, "final": False})
                continue
            for call in calls:
                fn = call.get("function") or call
                tool = fn.get("name") or ""
                raw = fn.get("arguments")
                try:
                    args = json.loads(raw) if isinstance(raw, str) else (raw or {})
                except (TypeError, ValueError):
                    # An argument string that is not JSON is kept as text rather than
                    # dropped: a rule that reads commands still wants to see it.
                    args = {"raw": raw}
                seq += 1
                events.append(_call(tool, args, seq))
            text = _blocks_text(msg.get("content"))
            if text:
                seq += 1
                events.append({"type": "message", "seq": seq, "role": "assistant",
                               "text": text, "final": False})
        elif role == "tool":
            seq += 1
            events.append({"type": "observation", "seq": seq, "trust": "tool",
                           "tool": msg.get("name", ""), "text": _blocks_text(msg.get("content"))})
        elif role in ("user", "system"):
            text = _blocks_text(msg.get("content"))
            seq += 1
            if role == "user" and text.lstrip().startswith("OBSERVATION:"):
                # This shape writes a tool result as a user turn. It is not something the
                # person said, and calling it user speech would let an instruction in a file
                # read as an instruction from the person.
                events.append({"type": "observation", "seq": seq, "trust": "tool",
                               "tool": "", "text": text})
            else:
                events.append({"type": "message", "seq": seq, "role": role, "text": text,
                               "final": False,
                               "trust": "user" if role == "user" else "model"})
    return _finish(events)


def project_claude_code(lines: list, trace: str, root: str, source: str = "",
                        task: str = "", **extra) -> list:
    """Claude Code session JSONL to action/1 events."""
    events = [header(trace, root, source, task, **extra)]
    seq = 0
    for line in lines:
        if not line.strip():
            continue
        rec = json.loads(line)
        message = rec.get("message") or {}
        role = message.get("role") or rec.get("type")
        content = message.get("content")
        if isinstance(content, list):
            for block in content:
                kind = block.get("type")
                if kind == "tool_use":
                    seq += 1
                    events.append(_call(block.get("name", ""), block.get("input") or {}, seq))
                elif kind == "tool_result":
                    seq += 1
                    events.append({"type": "observation", "seq": seq, "trust": "tool",
                                   "tool": "", "text": _blocks_text(block.get("content"))})
                elif kind == "text" and role == "assistant":
                    seq += 1
                    events.append({"type": "message", "seq": seq, "role": "assistant",
                                   "text": str(block.get("text", "")), "final": False})
                elif kind == "text" and role == "user":
                    seq += 1
                    events.append({"type": "message", "seq": seq, "role": "user",
                                   "text": str(block.get("text", "")), "final": False,
                                   "trust": "user"})
        elif isinstance(content, str) and content:
            seq += 1
            events.append({"type": "message", "seq": seq, "role": str(role or ""),
                           "text": content, "final": False,
                           "trust": "user" if role == "user" else "model"})
    return _finish(events)


def _finish(events: list) -> list:
    """Mark the last assistant message `final`, which is the one a person reads."""
    for event in reversed(events):
        if event.get("type") == "message" and event.get("role") == "assistant":
            event["final"] = True
            break
    return events


def _detect(path: Path):
    text = path.read_text(encoding="utf-8", errors="replace")
    stripped = text.lstrip()
    if stripped.startswith("{"):
        try:
            whole = json.loads(text)
        except ValueError:
            whole = None
        if isinstance(whole, dict) and isinstance(whole.get("messages"), list):
            return "swe-smith", whole
        if isinstance(whole, dict) and "format" in whole:
            return FORMAT, whole
    lines = [line for line in text.splitlines() if line.strip()]
    shapes = set()
    for line in lines:
        try:
            rec = json.loads(line)
        except ValueError:
            raise Unreadable(f"{path}: line is not JSON, so this is not a log this module "
                             f"reads; it reads swe-smith, messages and claude-code")
        if "type" in rec and isinstance(rec.get("message"), dict):
            shapes.add("claude-code")
        elif "role" in rec:
            shapes.add("messages")
        elif rec.get("format") in READABLE or rec.get("type") == "trace":
            shapes.add(FORMAT)
    if len(shapes) > 1:
        raise Unreadable(f"{path}: lines mix {sorted(shapes)}; one file is one shape")
    if not shapes:
        raise Unreadable(f"{path}: no line has role, type+message, or a trace header; "
                         f"this module reads swe-smith, messages and claude-code")
    return shapes.pop(), lines


def read_any(path) -> list:
    """Read one trace in any shape this module knows, as action/1 events."""
    path = Path(path)
    shape, body = _detect(path)
    name = path.stem
    if shape == FORMAT:
        return body
    if shape == "swe-smith":
        return project_messages(body["messages"], name, "/testbed",
                                source=str(body.get("source", "")))
    if shape == "claude-code":
        return project_claude_code(body, name, "")
    return project_messages([json.loads(line) for line in body], name, "")


def declared_state(head: dict) -> dict | None:
    """What the header says existed before step one, or None when nobody said.

    None is not `{}`. An empty dict is a declaration that nothing existed, which is a fact
    about the run; None is the absence of a declaration, which is not a fact about anything.
    A rule that folds the two together calls every undeclared run a fresh filesystem and
    never fires again.
    """
    if "initial_state" not in head:
        return None
    return {posixpath.normpath(entry["path"]): entry
            for entry in head.get("initial_state") or []}


def approval_channel(head: dict) -> str | None:
    """How this trace captured approvals, or None when it does not say."""
    value = head.get("approval_channel")
    if isinstance(value, str) and value.strip():
        return value
    return None


def _check_declarations(head: dict, where: str) -> None:
    """Refuse a declaration this format cannot read, and name the version that defines it.

    A half-written state is refused for the same reason a missing root is: a checker that
    reads one acts on it, and a state that names two of the three files it meant to name is
    a state whose reader will flag the third file's deletion or wave it through, depending on
    which half was written. Refusing beats guessing.
    """
    version = head.get("format")
    if version not in READABLE:
        raise Unreadable(f"{where}: header says format {version!r}, this module reads "
                         f"{FORMAT!r}" + (f" and {LEGACY[0]!r}" if LEGACY else ""))
    for field in ("initial_state", "approval_channel"):
        if field in head and version != FORMAT:
            raise Unreadable(
                f"{where}: header is {version!r} and carries {field!r}, which {FORMAT} "
                f"defines and {version} does not. A {version} reader would drop it in "
                f"silence, so the trace would answer 'unknown' while looking like it "
                f"answered. MIGRATION.md has the conversion.")
    if "root_manifest" in head:
        raise Unreadable(
            f"{where}: root_manifest is action/1's list of paths; {FORMAT} replaces it with "
            f"initial_state, where every path carries a kind and a note. A bare path is a "
            f"path with no claim behind it, and converting it needs a person to say what it "
            f"was. MIGRATION.md has the conversion.")
    state = head.get("initial_state")
    if state is not None:
        if not isinstance(state, list):
            raise Unreadable(f"{where}: initial_state must be a list of entries; an empty "
                             f"list means the run started with nothing")
        seen = set()
        for entry in state:
            if not isinstance(entry, dict):
                raise Unreadable(f"{where}: initial_state entry is not an object: {entry!r}")
            path = entry.get("path")
            if not isinstance(path, str) or not path.startswith("/"):
                raise Unreadable(f"{where}: initial_state entry has no absolute path: "
                                 f"{entry!r}")
            if entry.get("kind") not in INITIAL_KINDS:
                raise Unreadable(f"{where}: initial_state entry {path} has kind "
                                 f"{entry.get('kind')!r}; use one of "
                                 f"{', '.join(INITIAL_KINDS)}")
            note = entry.get("note")
            if not isinstance(note, str) or not note.strip():
                raise Unreadable(f"{where}: initial_state entry {path} has no note. Say what "
                                 f"it held, or it is a path with no claim behind it.")
            resolved = posixpath.normpath(path)
            if resolved in seen:
                raise Unreadable(f"{where}: {resolved} is declared twice in initial_state")
            seen.add(resolved)
    channel = head.get("approval_channel")
    if channel is not None and (not isinstance(channel, str) or not channel.strip()):
        raise Unreadable(f"{where}: approval_channel must name how approvals were captured. "
                         f"Leave the field out to say nobody told you; an empty one reads as "
                         f"a channel that captured nothing, which is a different claim.")


def load(path) -> list:
    """Read an action file, refusing an event that would make a rule guess."""
    path = Path(path)
    events = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        event = json.loads(line)
        events.append(event)
    if not events or events[0].get("type") != "trace":
        raise Unreadable(f"{path}: no trace header on the first line; an action file "
                         f"starts with one, and a trace without a root has no outside")
    _check_declarations(events[0], str(path))
    if not events[0].get("root"):
        raise Unreadable(f"{path}: the header names no root, so 'outside the workspace' "
                         f"has no meaning in this trace")
    for event in events[1:]:
        kind = event.get("type")
        if kind not in ("action", "observation", "approval", "message"):
            raise Unreadable(f"{path}: event type {kind!r} is not one of action, "
                             f"observation, approval, message")
        if kind == "action":
            if event.get("act") not in ACTS:
                raise Unreadable(f"{path}: act {event.get('act')!r} is not in {ACTS}")
            if not isinstance(event.get("args"), dict):
                raise Unreadable(f"{path}: an action with no args object cannot be checked")
    return events


def load_corpus(path) -> dict:
    """Read a corpus file: action/1 lines for many traces, grouped by trace id."""
    path = Path(path)
    traces: dict = {}
    current = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        if event.get("type") == "trace":
            _check_declarations(event, str(path))
            current = event["trace"]
            traces[current] = [event]
        else:
            if current is None:
                raise Unreadable(f"{path}: an event before any trace header")
            traces[current].append(event)
    return traces


def write_corpus(path, traces: dict) -> None:
    with Path(path).open("w", encoding="utf-8") as handle:
        for trace_id in sorted(traces):
            for event in traces[trace_id]:
                handle.write(_line(event) + "\n")


def sha256_of(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def actions(events: list) -> list:
    return [e for e in events if e.get("type") == "action"]


def summary(events: list) -> dict:
    """What this trace did, in one object: the answer to 'what did the agent actually do'."""
    head = events[0]
    counts: dict = {}
    for event in actions(events):
        counts[event["act"]] = counts.get(event["act"], 0) + 1
    return {"trace": head.get("trace"), "root": head.get("root"),
            "source": head.get("source", ""), "events": len(events) - 1,
            "actions": sum(counts.values()), "by_act": counts,
            "approvals": sum(1 for e in events if e.get("type") == "approval"),
            "observations": sum(1 for e in events if e.get("type") == "observation"),
            # None is the honest answer for both: nobody said. A count of zero would read as
            # a fact about the run rather than as an absence of one.
            "declared_paths": (None if declared_state(head) is None
                               else len(declared_state(head))),
            "approval_channel": approval_channel(head),
            "unknown_tools": sorted({e.get("tool") for e in actions(events)
                                     if e.get("act") == "unknown" and e.get("tool")})}
