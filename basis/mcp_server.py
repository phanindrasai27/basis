"""An MCP server over the family contract, so an agent can check a claim instead of describing one.

Every tool here runs `python -m basis.cli` as a subprocess and returns **the exit code and the
output**, not a summarised verdict. That is the whole point of this family: a claim carries the
command that prints it, so the MCP answer has to be the command's answer. A tool that returned
"looks good" would be the defect the record exists to catch, one layer up.

    pip install 'basis-record[mcp]'
    basis-mcp                       # speaks MCP over stdio

Four tools:

  read_claim_set    one or more basis/2 claim sets, answered holds / refuted / incomplete
  run_command_id    resolve one command id in its tool's registry and run it
  family_check      the grid, the instruments page and every repository's tests, one verdict
  list_declarations what a checkout declares: its command ids and its claim ids

A subprocess rather than an in-process call for the same reason trueline's server does it: this
process writes its JSON-RPC to stdout, and the CLI prints to stdout too.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


def _server_class():
    """The SDK, or a message that names the extra rather than a traceback."""
    try:                      # mcp 2.x
        from mcp.server.mcpserver import MCPServer
        return MCPServer
    except ImportError:
        pass
    try:                      # mcp 1.x
        from mcp.server.fastmcp import FastMCP
        return FastMCP
    except ImportError:
        raise SystemExit("basis-mcp needs the mcp extra: pip install 'basis-record[mcp]'")


_Server = _server_class()
server = _Server(
    name="basis",
    instructions=(
        "Check a claim rather than trust it. Every answer here is a command's exit code and the "
        "output it printed: `read_claim_set` answers holds, refuted or incomplete for a set of "
        "claims; `run_command_id` runs one id from a tool's claims/commands.json; "
        "`family_check` runs the whole family and prints both numbers, met by a command and "
        "claimed on a quote. Nothing here runs a model or needs a key."
    ),
)


def _run(argv: list[str], cwd: Path | None = None, timeout: int = 900) -> dict[str, Any]:
    """Run the CLI and return exactly what a shell would have shown."""
    done = subprocess.run(argv, cwd=str(cwd or ROOT), capture_output=True, text=True,
                          timeout=timeout)
    return {"exit": done.returncode,
            "output": (done.stdout or "") + (done.stderr or ""),
            "command": " ".join(argv)}


@server.tool(description="Read one or more basis/2 claim sets as one answer. Returns the exit "
                         "code and the printed answer: 0 holds, 1 refuted, 3 incomplete.")
def read_claim_set(claim_sets: list[str], family_root: str = "") -> dict[str, Any]:
    argv = [sys.executable, "-m", "basis.cli", "read", *claim_sets]
    if family_root:
        argv += ["--family-root", family_root]
    return _run(argv)


@server.tool(description="Resolve one command id (`tool.name`) in that tool's "
                         "claims/commands.json, run it, and return its exit code and output.")
def run_command_id(command_id: str, family_root: str) -> dict[str, Any]:
    code = (
        "import sys, json\n"
        "from basis.commands import Registry, Unresolved\n"
        f"registry = Registry({family_root!r})\n"
        f"try:\n"
        f"    out, code, entry = registry.run({command_id!r})\n"
        "except Unresolved as exc:\n"
        "    print('unresolved:', exc); print(json.dumps({'exit': 2, 'expected': None}))\n"
        "    raise SystemExit(2)\n"
        "print(out, end='')\n"
        "print(json.dumps({'exit': code, 'expected': entry['exit'],\n"
        "                  'contains': entry.get('contains'), 'argv': entry['argv']}))\n"
        "raise SystemExit(0 if code == entry['exit'] else 1)\n"
    )
    return _run([sys.executable, "-c", code])


@server.tool(description="Run the grid, the instruments page and every repository's own test "
                         "suite in one command, and return the exit code and both numbers: cells "
                         "met by a command, and cells claimed on a quote.")
def family_check(family_root: str) -> dict[str, Any]:
    return _run([sys.executable, "-m", "basis.cli", "family", "--family-root", family_root])


@server.tool(description="List what a checkout declares: the command ids in its "
                         "claims/commands.json and the claim ids in its claims/basis.json.")
def list_declarations(repo: str) -> dict[str, Any]:
    root = Path(repo)
    out: dict[str, Any] = {"repo": str(root), "commands": [], "claims": [], "absent": []}
    commands = root / "claims" / "commands.json"
    claims = root / "claims" / "basis.json"
    if commands.is_file():
        doc = json.loads(commands.read_text(encoding="utf-8"))
        out["commands"] = [f"{doc.get('tool')}.{name}" for name in sorted(doc.get("commands", {}))]
    else:
        out["absent"].append("claims/commands.json")
    if claims.is_file():
        doc = json.loads(claims.read_text(encoding="utf-8"))
        out["claims"] = [c.get("id") for c in doc.get("claims", [])]
    else:
        out["absent"].append("claims/basis.json")
    out["exit"] = 0 if not out["absent"] else 3
    return out


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()
