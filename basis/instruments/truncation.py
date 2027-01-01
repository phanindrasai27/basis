"""How much text the chunker never indexes, and from which files.

A count of truncated chunks understates this. One chunk can be 97% of a file: a
generated JSON written on a single line is one chunk, the cap keeps the first 3000
characters, and the rest of the file is in no chunk at all - not misquoted, absent. So
the measurement is in characters and per file, not only in chunks.
"""
from __future__ import annotations

from pathlib import Path


def measure(root, index: dict) -> dict:
    root = Path(root)
    lines_cache: dict = {}
    size_cache: dict = {}
    offsets: dict = {}
    spans: dict = {}
    per_file: dict = {}
    total = exact = partial = 0
    chars_lost = 0
    for chunk in index.get("chunks", []):
        path = root / chunk["filePath"]
        if path not in lines_cache:
            try:
                raw = path.read_text(encoding="utf-8", errors="replace")
                lines_cache[path] = raw.split("\n")
                size_cache[path] = len(raw)
                starts, pos = [], 0
                for line in lines_cache[path]:
                    starts.append(pos)
                    pos += len(line) + 1
                offsets[path] = starts
            except OSError:
                lines_cache[path] = None
                size_cache[path] = 0
        lines = lines_cache[path]
        if lines is None:
            continue
        want = "\n".join(lines[chunk["startLine"] - 1:chunk["endLine"]])
        entry = per_file.setdefault(chunk["filePath"],
                                    {"file_chars": size_cache[path], "indexed_chars": 0,
                                     "lost_chars": 0, "chunks": 0})
        entry["chunks"] += 1
        starts = offsets[path]
        if chunk["startLine"] - 1 < len(starts):
            a = starts[chunk["startLine"] - 1]
            spans.setdefault(chunk["filePath"], []).append((a, a + len(chunk["content"])))
        total += 1
        if chunk["content"] == want:
            exact += 1
        elif want.startswith(chunk["content"]):
            partial += 1
            lost = len(want) - len(chunk["content"])
            chars_lost += lost
            entry["lost_chars"] += lost
        else:
            partial += 1
            chars_lost += max(0, len(want) - len(chunk["content"]))
            entry["lost_chars"] += max(0, len(want) - len(chunk["content"]))
    for name, e in per_file.items():
        # Chunks overlap by design, so the indexed characters are the union of the spans,
        # not their sum. Summing counts the overlap as coverage the reader does not get.
        covered, reach = 0, -1
        for a, b in sorted(spans.get(name, [])):
            a = max(a, reach)
            if b > a:
                covered += b - a
                reach = b
        e["indexed_chars"] = covered
        e["indexed_share"] = (covered / e["file_chars"]) if e["file_chars"] else 1.0
    worst = [{"file": k, **v} for k, v in per_file.items() if v["lost_chars"]]
    worst.sort(key=lambda e: -e["lost_chars"])
    return {"chunks": total, "exact": exact, "partial": partial, "chars_lost": chars_lost,
            "files_hit": len(worst), "worst": worst}


def claim_from(result: dict, subject: str, basis: str, claim_id: str = "no-text-is-dropped") -> dict:
    bad = result["partial"]
    return {
        "id": claim_id, "subject": subject,
        "claim": (f"the index carries every character it cites ({result['chars_lost']} characters "
                  f"in {bad} chunk(s) are in no chunk at all)"
                  if bad else "the index carries every character it cites"),
        "verdict": "supported" if bad == 0 else "refuted",
        "kind": "measured", "basis": f"basis.truncation: {basis}",
        "command": "basis.truncation", "emitted_by": "basis truncation",
        "coverage": {"n": result["exact"], "of": result["chunks"], "unit": "chunks"},
        "cannot_see": [
            "whether the dropped text was worth indexing: a minified bundle and a data file "
            "are dropped by the same rule",
            "what the model would have answered had it seen the rest",
        ],
        "falsifier": "a chunk whose quoted text is shorter than the range it names",
        "evidence": {"chars_lost": result["chars_lost"], "files_hit": result["files_hit"],
                     "worst": result["worst"][:10]},
    }
