"""Modded games in the harness (dom_adapter plan 20): nothing changes for vanilla, mod layers appear for mods."""
from __future__ import annotations

from pathlib import Path

from dom_agent import mods, prompt
from dom_agent.config import Seat
from dom_agent.manual import Manual, text_sections


def test_mod_key():
    assert mods.mod_key("Hellenika_v3_00.dm") == "hellenika"
    assert mods.mod_key("DomEnhanced2_17_1.dm") == "domenhanced"


def test_no_mods_no_change(monkeypatch):
    monkeypatch.delenv("DOM_MODS", raising=False)
    assert mods.use([]) is False
    import os
    assert "DOM_MODS" not in os.environ
    assert prompt.system_blocks("p", nation_file="mid_ulm") == prompt.system_blocks("p", nation_file="mid_ulm",
                                                                                       mods_text="", roster="")


def test_mods_text_has_rules():
    t = mods.mods_text(["Hellenika_v3_00.dm"])
    assert "# Modded games" in t and "# This game: Hellenika" in t


def test_text_sections(tmp_path):
    p = tmp_path / "log.txt"
    p.write_text("INTRODUCTION\n* a\nGENERAL CHANGES\n* b\n* c\nMEKONE\n* d\n", encoding="utf-8")
    s = text_sections(p, "M1.")
    assert [x["title"].split(": ", 1)[1] for x in s] == ["INTRODUCTION", "GENERAL CHANGES", "MEKONE"]
    m = Manual(index=tmp_path / "none.json", extra=[p])
    assert m.available and "MEKONE" in m.search("d mekone") or "MEKONE" in m.read("log: MEKONE")


def test_roster():
    seats = [Seat(nation_file="modnat_229", controller="gui"), Seat(nation_file="modnat_181")]
    t = prompt.roster_text(seats, "modnat_181", {"modnat_181": "Makedon"})
    assert "Makedon (`modnat_181`): you" in t and "a person" in t and "game's AI" in t


def test_masked_roster_hides_who_is_a_person():
    """hellenika2: each seat knows the game's AI nations, not which other seat is an LLM and which a person."""
    from dom_agent.config import _roster
    seats = [Seat(nation_file="modnat_229", controller="gui"), Seat(nation_file="modnat_181"),
             Seat(nation_file="modnat_226")]
    t = prompt.roster_text(seats, "modnat_181", {"modnat_229": "U", "modnat_226": "Karanaac"}, masked=True)
    assert t.count("an LLM agent or a person (not told which)") == 2 and "operator)" not in t
    assert "Karanaac (`modnat_226`): an LLM agent or a person" in t and "game's AI" in t
    assert _roster("masked") == "masked" and _roster(True) is True and _roster(False) is False


def test_rivals_follow_the_guide_set():
    assert prompt.rival_path("modnat_180", "hellenika").parts[-2] == "hellenika"
    assert prompt.rival_path("mid_ulm", "hellenika") == prompt.rival_path("mid_ulm")
