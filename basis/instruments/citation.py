"""Does the pointer match the quote?

A retrieval system shows a person a snippet and a line range. The snippet is what the
model read; the range is what the person is told to open. If the two differ, every claim
built on that snippet is unverifiable at the place it points: the reader opens the lines,
sees something else, and has no way to know whether the answer was wrong or the pointer
was.

Nothing in this family checked that. trueline scores whether the right document reaches
the top of the list and says in its own positioning page that answer quality is out of
scope. vault-bookmarks' Grounding.kt checks whether a sentence's words are in the passage
it names, which assumes the passage is what it says it is. github-talker renders the
citation to a person and had no check at all.

So this is the missing half, and it is mechanical: the quoted text has to be the text at
the cited lines.
"""
from __future__ import annotations

from pathlib import Path


def _read(path: Path) -> list:
    return path.read_text(encoding="utf-8", errors="replace").split("\n")


def fidelity(root, index: dict, allow_declared: bool = False) -> dict:
    """Every chunk's content against the file text at its own startLine..endLine.

    With allow_declared, a chunk that quotes part of its range is counted as `declared`
    rather than wrong, but only when the chunk says so: `truncated: true`, or a
    `charStart`/`charEnd` pair naming the part it does quote. A partial quote that says
    nothing is the defect; a partial quote that announces itself is a smaller claim.
    """
    root = Path(root)
    cache: dict = {}
    total = exact = prefix = other = declared = 0
    failures = []
    for chunk in index.get("chunks", []):
        path = root / chunk["filePath"]
        if path not in cache:
            try:
                cache[path] = _read(path)
            except OSError as exc:
                cache[path] = None
                failures.append({"id": chunk["id"], "kind": "unreadable", "detail": str(exc)})
                total += 1
                other += 1
                continue
        lines = cache[path]
        if lines is None:
            continue
        start, end = chunk["startLine"], chunk["endLine"]
        content = chunk["content"]
        total += 1
        # A chunk that names the characters it holds is claiming that slice of the line, not the
        # whole line. A chunker that splits an over-cap line into windows says startLine ==
        # endLine with charStart..charEnd, and its content is exactly that slice; comparing it
        # with the whole line is what made an honest declaration look like a quote that points
        # somewhere else, which is worse than not seeing it at all: it teaches the next person to
        # stop declaring.
        char_start, char_end = chunk.get("charStart"), chunk.get("charEnd")
        if isinstance(char_start, int) and start == end:
            line = lines[start - 1]
            want = line[char_start:char_end] if isinstance(char_end, int) else line[char_start:]
        else:
            want = "\n".join(lines[start - 1:end])
        if content == want:
            exact += 1
            continue
        # A quote that stops inside the range is the one shape this defect takes: the
        # chunker capped the text at 3000 characters and kept the range it had planned.
        says_so = bool(chunk.get("truncated")) or char_start is not None
        if want.startswith(content):
            if allow_declared and says_so:
                declared += 1
                continue
            prefix += 1
            kind = "prefix"
        else:
            other += 1
            kind = "other"
        failures.append({
            "id": chunk["id"], "kind": kind, "file": chunk["filePath"],
            "start": start, "end": end,
            "quoted_chars": len(content), "range_chars": len(want),
        })
    return {
        "total": total, "exact": exact, "prefix": prefix, "other": other, "declared": declared,
        "failures": failures,
        "by_file": _by_file(failures),
    }


def _by_file(failures: list) -> dict:
    out: dict = {}
    for f in failures:
        out[f.get("file", "?")] = out.get(f.get("file", "?"), 0) + 1
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


def claim_from(result: dict, subject: str, basis: str, commit: str = "",
               claim_id: str = "citation-fidelity") -> dict:
    """Turn the measurement into a claim record (see basis.record for the rules)."""
    bad = result["total"] - result["exact"]
    return {
        "id": claim_id,
        "subject": subject,
        "claim": ("every quoted chunk is the text at the lines it cites"
                  if bad == 0 else
                  f"every quoted chunk is the text at the lines it cites ({bad} of "
                  f"{result['total']} are not)"),
        "verdict": "supported" if bad == 0 else "refuted",
        "kind": "measured",
        "basis": f"basis.citation: {basis}",
        "command": "basis.citation",
        "emitted_by": "basis citation",
        "coverage": {"n": result["exact"], "of": result["total"], "unit": "chunks"},
        "cannot_see": [
            "whether the chunk contains the answer to the question it was retrieved for",
            "whether the file on disk is the file at the commit the citation points at",
            "whether a truncation is marked in the interface that shows it",
        ],
        "falsifier": "a chunk whose content differs from the text at its cited lines",
        "evidence": {"commit": commit, "prefix": result["prefix"], "other": result["other"],
                     "by_file": result["by_file"], "failures": result["failures"][:25]},
    }
