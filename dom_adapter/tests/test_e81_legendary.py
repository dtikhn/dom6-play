"""RE_LOG E81: level 9 (legendary) research, the research cost table, the variable research block."""
from __future__ import annotations

import struct

from dom_adapter.binio.cursor import Reader
from dom_adapter.fileformat.nation import parse_nation_block
from dom_adapter.model import research as R
from dom_adapter.report.research import queue_leavers, queue_runs_out, simulate

LEVELS = {"conjuration": 8, "alteration": 8, "evocation": 8, "construction": 7, "enchantment": 7, "thaumaturgy": 7,
          "blood": 0}


def _block(legendary: list[int]) -> bytes:
    """A .2h nation block: known spells, levels, progress, queue, then the legendary header and list (E81)."""
    b = struct.pack("<3h", 5, 6, -1)
    b += struct.pack("<8h", 8, 8, 8, 7, 7, 7, 0, 0)
    b += struct.pack("<8i", 0, 0, 4661, 0, 0, 0, 0, 0)
    b += struct.pack("<20h", 757, *([-1] * 19))
    b += bytes([2, len(legendary) + 1]) + struct.pack(f"<{len(legendary) + 1}h", *legendary, -1) + b"\xff" * 4
    return b + b"\x08\x00"                        # the next section's first bytes must stay unread


def test_research_block_with_legendary_spells():
    for leg in ([], [748], [748, 1076]):
        raw = _block(leg)
        r = Reader(raw)
        rec = parse_nation_block(r, with_nation_id=False)
        assert r.pos == len(raw) - 2, leg
        research = rec.child("research")
        assert [v for k, v in research.child("legendary").fields().items() if k != "end"] == leg
        assert research.get("legendary_n") == len(leg) + 1
        assert rec.encode() == raw[:-2]


def test_cost_table():
    assert [R.cost(i) for i in range(10)] == [50, 100, 200, 400, 700, 1300, 2400, 4400, 8100, None]
    assert R.cost(None) is None and R.cost(0, 0) == 20


def test_walk_outcomes():
    known = {748}
    w = R.walk(LEVELS, known, ["evocation", 757, 757, 748, 1245, "enchantment", 1245, 600, "construction", "construction", "construction"])
    assert [x["outcome"] for x in w] == ["wasted", "spell", "known", "known", "too_early", "level", "spell",
                                         "not_legendary", "level", "level", "max"]
    assert not R.school_at_cap("construction", 8) and R.school_at_cap("evocation", 8)
    assert [x["outcome"] for x in R.walk(LEVELS, set(), ["evocation"], restrict=False)] == ["level"]


def test_resolve_entry():
    from dom_adapter.fileformat.nation import SCHOOLS
    assert R.resolve_entry("Stellar Strike", SCHOOLS) == 757
    assert R.resolve_entry("Evocation", SCHOOLS) == "evocation"
    assert R.resolve_entry("757", SCHOOLS) == 757 and R.resolve_entry("no such", SCHOOLS) == "no such"
    assert R.entry_name(757) == "Stellar Strike (757, evocation 9)"


class _Ctx:
    nation = 61

    def __init__(self, levels=LEVELS, known=()):
        self.research = {"levels": dict(levels), "known_spells": [{"id": i} for i in known], "difficulty": 2,
                         "legendary_restricted": True}


def test_rule_findings():
    from dom_adapter.constraints.rules.nation import research_queue
    codes = lambda q, **kw: [f.code for f in research_queue({"schools": q}, _Ctx(**kw))]
    assert codes(["evocation"]) == ["RESEARCH_LEVEL9_SCHOOL"]
    assert codes([757, 1076, "enchantment", 1245]) == []
    assert codes([1245]) == ["RESEARCH_SPELL_TOO_EARLY"]
    assert codes([757], known=[757]) == ["RESEARCH_SPELL_KNOWN"]
    assert codes([600]) == ["RESEARCH_NOT_LEGENDARY"]
    assert codes([9]) == ["BAD_SCHOOL"]
    f = research_queue({"schools": ["evocation"]}, _Ctx())[0]
    assert "757 Stellar Strike" in f.hint and f.is_error
    assert research_queue({"schools": ["conjuration"] * 3}, None) == []      # no turn: structure only


def test_forecast_and_hints():
    prog = {s: 0 for s in LEVELS}
    plan = simulate(LEVELS, prog, ["evocation", 757], 9000)
    assert plan[0] == {"school": "evocation", "wasted": True, "to_level": 8, "turns": 1}
    assert plan[1]["spell"] == 757 and plan[1]["turns"] == 2
    d = {"queue": ["evocation"], "plan": plan[:1]}
    assert "ONE SPELL AT A TIME" in queue_runs_out(d) and "research_queue" in queue_runs_out(d)
    lv = {**LEVELS, "construction": 6, "enchantment": 7}
    d = {"queue": ["enchantment", "construction"], "plan": simulate(lv, prog, ["enchantment", "construction"], 4500)}
    text = queue_leavers(d)
    assert "enchantment reaches 8" in text and "ONE SPELL AT A TIME" in text and "research_queue enchantment enchantment" not in text
