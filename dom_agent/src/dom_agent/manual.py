"""The game manual as a tool: table of contents, full-text search, and reading a section.

`domplay manual build <pdf>` extracts the text once into `data/manual/` (one
JSON index of sections). The player tool `manual(action, query)` then works
offline: `toc`, `search <words>` (ranked sections with the matching lines),
`read <section number or title>` (the section text, long ones in parts).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "manual"
INDEX = DATA_DIR / "sections.json"
HEADING = re.compile(r"^(?P<num>\d{1,2}(?:\.\d{1,2}){0,2})\s+(?P<title>[A-Z][^\n]{2,80})$")
MAX_READ_CHARS = 9000


@dataclass
class Section:
    num: str
    title: str
    page: int
    text: str


TOC_LINE = re.compile(r"^(?P<indent>\s*)(?P<title>\S.*?\S)\s+(?P<page>\d{1,3})$")


def _toc_entries(pages: list[tuple[int, str]]) -> list[dict]:
    """(title, page, depth) from the contents pages: indentation gives the depth."""
    n = len(pages)
    entries = []
    last_page = 0
    for pno, text in pages[:12]:
        for line in text.splitlines():
            m = TOC_LINE.match(line.rstrip())
            if not m:
                continue
            page = int(m["page"])
            if page < last_page - 5 or page > n or page < 1:
                continue
            title = m["title"].strip()
            if len(title) < 3 or title.lower() in ("contents", "table of contents"):
                continue
            entries.append({"title": title, "page": page, "depth": len(m["indent"]) // 2})
            last_page = max(last_page, page)
    return entries


def _number(entries: list[dict]) -> None:
    counters = [0] * 8
    for e in entries:
        d = min(e["depth"], 7)
        counters[d] += 1
        for k in range(d + 1, 8):
            counters[k] = 0
        e["num"] = ".".join(str(c) for c in counters[: d + 1])


def build(pdf: Path, out: Path = INDEX) -> dict:
    """Extract the manual text; sections follow the table of contents, each one
    owning the pages from its start page to the next section's start page."""
    from pypdf import PdfReader
    reader = PdfReader(str(pdf))
    pages: list[tuple[int, str]] = []
    for i, page in enumerate(reader.pages, 1):
        try:
            pages.append((i, page.extract_text() or ""))
        except Exception:  # noqa: BLE001 - a page that will not extract is an empty page
            pages.append((i, ""))
    entries = _toc_entries(pages)
    if len(entries) < 10:
        raise ValueError(f"only {len(entries)} contents entries found; the table of contents was not recognised")
    _number(entries)
    text_of = dict(pages)
    sections = []
    for i, e in enumerate(entries):
        nxt = entries[i + 1] if i + 1 < len(entries) else None
        last = (nxt["page"] if nxt else len(pages))
        chunks = []
        for pno in range(e["page"], max(e["page"], last) + 1):
            t = text_of.get(pno, "")
            if pno == e["page"]:
                idx = t.find(e["title"])
                if idx >= 0:
                    t = t[idx:]
            if nxt and pno == nxt["page"]:
                idx = t.find(nxt["title"])
                if idx > 0:
                    t = t[:idx]
                elif pno != e["page"]:
                    t = ""  # the next section owns this page from its top
            chunks.append(t)
        sections.append({"num": e["num"], "title": e["title"], "page": e["page"], "depth": e["depth"], "text": "\n".join(chunks).strip()})
    out.parent.mkdir(parents=True, exist_ok=True)
    data = {"source": pdf.name, "pages": len(pages), "sections": sections}
    out.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return {"pages": len(pages), "sections": len(sections), "index": str(out)}


HEADING_LINE = re.compile(r"^[A-Z0-9][A-Z0-9 '’–&,.()\-ÀÈÉÅÆØ]{2,70}$")


def text_sections(path: Path, prefix: str) -> list[dict]:
    """A plain-text document (a mod's changelist) as manual sections, one per ALL-CAPS heading line."""
    out: list[dict] = []
    cur = None
    data = path.read_bytes()
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:          # a document saved from Windows (the Hellenika changelist is cp1252)
        text = data.decode("cp1252", errors="replace")
    for raw in text.splitlines():
        line = raw.strip()
        if line and HEADING_LINE.match(line) and any(c.isalpha() for c in line):
            cur = {"num": f"{prefix}{len(out) + 1}", "title": f"{path.stem}: {line}", "page": 0, "text": ""}
            out.append(cur)
        elif cur is not None:
            cur["text"] += raw + "\n"
        elif line:
            cur = {"num": f"{prefix}{len(out) + 1}", "title": f"{path.stem}: introduction", "page": 0, "text": raw + "\n"}
            out.append(cur)
    return out


def _hit(s: dict, lines: list[str], note: str = "") -> list[str]:
    """One search result: the section's heading, then up to three lines with the words."""
    return [f"[{s['num']}] {s['title']} (p.{s['page']}){note}", *(f"    {l[:160]}" for l in lines)]


class Manual:
    def __init__(self, index: Path = INDEX, extra=()):
        """`extra`: plain-text documents (a modded game's changelist) added as sections after the manual's."""
        self.index = Path(index)
        self.extra = [Path(p) for p in extra or ()]
        self._data: dict | None = None

    @property
    def available(self) -> bool:
        return self.index.exists() or bool(self.extra)

    @property
    def sections(self) -> list[dict]:
        if self._data is None:
            self._data = json.loads(self.index.read_text(encoding="utf-8")) if self.index.exists() else {"sections": []}
            for i, p in enumerate(self.extra):
                self._data["sections"] = self._data["sections"] + text_sections(p, f"M{i + 1}.")
        return self._data["sections"]

    def toc(self, depth: int = 2) -> str:
        lines = []
        for s in self.sections:
            if s["num"].count(".") < depth:
                pad = "  " * s["num"].count(".")
                lines.append(f"{pad}{s['num']} {s['title']} (p.{s['page']}, {len(s['text'])} chars)")
        return "\n".join(lines)

    def search(self, query: str, limit: int = 8, partial_limit: int = 3) -> str:
        """The sections that contain every word, best first. When none does, the `partial_limit` sections that
        contain the most of the words (ties: more occurrences), marked as a partial match: natural queries used to
        get only "no section contains all of ..." (foxgame)."""
        words = list(dict.fromkeys(w.lower() for w in re.findall(r"\w+", query) if len(w) > 2))
        if not words:
            return "give one or more words to search for"
        scored, partial = [], []
        for s in self.sections:
            low = (s["title"] + "\n" + s["text"]).lower()
            hits = [low.count(w) for w in words]
            found = [w for w, h in zip(words, hits) if h]
            if not found:
                continue
            lines = [l.strip() for l in s["text"].splitlines() if any(w in l.lower() for w in found)][:3]
            if len(found) == len(words):
                score = sum(hits) + (20 if all(w in s["title"].lower() for w in words) else 0)
                scored.append((score, s, lines))
            else:
                partial.append(((len(found), sum(hits)), s, lines, found))
        if scored:
            scored.sort(key=lambda t: -t[0])
            return "\n".join(line for _, s, lines in scored[:limit] for line in _hit(s, lines))
        if not partial:
            return f"no section contains any of {words}; try other words, or `toc`"
        partial.sort(key=lambda t: (-t[0][0], -t[0][1]))
        out = [f"no section contains all of {words}. A partial match: the {min(partial_limit, len(partial))} "
               "sections with the most of the words"]
        for (k, _), s, lines, found in partial[:partial_limit]:
            out += _hit(s, lines, f" - {k} of {len(words)} words: {', '.join(found)}")
        return "\n".join(out)

    def read(self, key: str, part: int = 1) -> str:
        key = key.strip()
        s = next((s for s in self.sections if s["num"] == key), None)
        if s is None:
            s = next((s for s in self.sections if s["title"].lower() == key.lower()), None)
        if s is None:
            cands = [s for s in self.sections if key.lower() in s["title"].lower()]
            if len(cands) == 1:
                s = cands[0]
            elif cands:
                return "which one? " + "; ".join(f"[{c['num']}] {c['title']}" for c in cands[:10])
            else:
                return f"no section {key!r}; use `toc` or `search`"
        text = s["text"]
        parts = max(1, -(-len(text) // MAX_READ_CHARS))
        part = min(max(1, part), parts)
        chunk = text[(part - 1) * MAX_READ_CHARS: part * MAX_READ_CHARS]
        head = f"[{s['num']}] {s['title']} (p.{s['page']}){f' part {part}/{parts}' if parts > 1 else ''}\n"
        tail = f"\n[continues: read with part={part + 1}]" if part < parts else ""
        return head + chunk + tail

    def tool(self, action: str, query: str = "", part: int = 1) -> tuple[str, bool]:
        if not self.available:
            return "the manual is not installed in this harness", True
        if action == "toc":
            return self.toc(), False
        if action == "search":
            return self.search(query), False
        if action == "read":
            return self.read(query, part), False
        return f"unknown action {action!r}: toc | search | read", True
