"""The manual tool on a synthetic section index (the PDF itself is not in the repo)."""
from __future__ import annotations

import json

from dom_agent.manual import Manual, _number, _toc_entries


def make(tmp_path):
    idx = tmp_path / "sections.json"
    idx.write_text(json.dumps({"source": "x.pdf", "pages": 3, "sections": [
        {"num": "1", "title": "Introduction", "page": 1, "text": "Welcome to the game."},
        {"num": "2", "title": "Provinces", "page": 2, "text": "A province has supply. Supply limits armies.\nUnrest grows with pillaging."},
        {"num": "2.1", "title": "Supply", "page": 2, "text": "x" * 20000},
        {"num": "3", "title": "Magic", "page": 3, "text": "Rituals cost gems. Supply is not involved."},
    ]}), encoding="utf-8")
    return Manual(idx)


def test_toc_search_read(tmp_path):
    m = make(tmp_path)
    assert m.available and "2 Provinces" in m.toc() and "2.1 Supply" in m.toc(depth=2) and "2.1" not in m.toc(depth=1)
    out = m.search("supply armies")
    assert out.startswith("[2] Provinces") and "Supply limits armies" in out
    assert "no section contains any of ['dragons']" in m.search("dragons")
    out, err = m.tool("read", "2")
    assert not err and out.startswith("[2] Provinces")
    out, err = m.tool("read", "magic")
    assert not err and "Rituals cost gems" in out
    out, err = m.tool("read", "2.1", 1)
    assert "part 1/3" in out and "[continues: read with part=2]" in out
    out, err = m.tool("read", "2.1", 3)
    assert "part 3/3" in out and "continues" not in out
    assert m.tool("fly", "")[1] is True
    assert Manual(tmp_path / "missing.json").tool("toc")[1] is True


def test_search_without_a_full_match_ranks_partial_ones(tmp_path):
    """foxgame: natural queries got only "no section contains all of ...". The sections with the most of the words
    come back (ties: more occurrences), three at most, marked as a partial match."""
    m = make(tmp_path)
    lines = m.search("supply gems dragons").splitlines()
    assert lines[0].startswith("no section contains all of ['supply', 'gems', 'dragons']") and "partial match" in lines[0]
    heads = [l for l in lines if l.startswith("[")]
    assert heads == ["[3] Magic (p.3) - 2 of 3 words: supply, gems",            # most words first
                     "[2] Provinces (p.2) - 1 of 3 words: supply",              # then more occurrences (2 against 1)
                     "[2.1] Supply (p.2) - 1 of 3 words: supply"]
    assert "    Rituals cost gems. Supply is not involved." in lines
    assert len([l for l in m.search("welcome supply gems game").splitlines() if l.startswith("[")]) == 3


def test_toc_parsing_and_numbering():
    toc = "\n".join(["Introduction 6", "  History 6", "Units 37", "  Recruiting 38", "    Costs 39", "Magic 73"])
    pages = [(1, "Contents"), (2, toc), (3, "body")] + [(n, "") for n in range(4, 80)]
    entries = _toc_entries(pages)
    assert [(e["title"], e["page"], e["depth"]) for e in entries] == [
        ("Introduction", 6, 0), ("History", 6, 1), ("Units", 37, 0), ("Recruiting", 38, 1), ("Costs", 39, 2), ("Magic", 73, 0)]
    _number(entries)
    assert [e["num"] for e in entries] == ["1", "1.1", "2", "2.1", "2.1.1", "3"]
