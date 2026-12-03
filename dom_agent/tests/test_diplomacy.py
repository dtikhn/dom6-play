"""The operator's limits on what a seat sends to other nations in one turn."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

import dom_adapter
from dom_agent.config import GameConfig, Seat
from dom_agent.diplomacy import Caps, Guard, from_command, from_orders
from dom_agent.domtool import DomTool

SNAPS = Path(dom_adapter.__file__).resolve().parents[2] / "tests" / "fixtures" / "snaps" / "t21"
pytestmark = pytest.mark.skipif(not SNAPS.exists(), reason="dom_adapter snapshot fixtures missing")


def test_parsing():
    assert from_command(["order", "gift", "56", "--gold", "120"]) == [{"kind": "gift_gold", "amount": 120}]
    assert from_command(["order", "gift", "56", "--gems", "fire", "5"]) == [{"kind": "gift_gems", "amount": 5}]
    assert from_command(["order", "gift", "56", "--item", "Fire", "in", "a", "Jar"]) == [{"kind": "gift_item"}]
    assert from_command(["order", "message", "56", "hello"]) == [{"kind": "message"}]
    assert from_command(["order", "move", "12", "31"]) == [] and from_command(["show", "diplomacy"]) == []
    assert from_orders([{"kind": "move", "cnr": 1}, {"kind": "gift_gold", "nation": 56, "amount": 9}]) == [
        {"kind": "gift_gold", "nation": 56, "amount": 9}]


@pytest.fixture
def tool(tmp_path):
    save = tmp_path / "save"
    g = save / "van3"
    g.mkdir(parents=True)
    shutil.copy(SNAPS / "mid_ind.trn", g / "mid_ind.trn")
    shutil.copy(SNAPS / "t21_00_opened.2h", g / "mid_ind.2h")
    for m in SNAPS.glob("*.map"):
        shutil.copy(m, g / m.name)
    t = DomTool("van3", "mid_ind", save)
    t.guard = Guard(Caps(), t.run_harness)
    return t


def test_gold_cap_counts_the_whole_turn(tool):
    """The fixture treasury is 676 gold: a quarter is 169, over all nations and all calls of the turn."""
    assert tool.run("order gift 56 --gold 100").ok
    r = tool.run("order gift 54 --gold 100")
    assert not r.ok and r.error["code"] == "DIPLOMACY_LIMIT" and "169" in r.error["message"]
    assert tool.run("order gift 54 --gold 60").ok
    r = tool.run('orders apply [{"kind":"gift_gold","nation":56,"amount":20},{"kind":"patrol","cnr":213}]')
    assert not r.ok and r.error["code"] == "DIPLOMACY_LIMIT"
    assert tool.run("order patrol 213").ok                      # other orders are not touched
    assert len(tool.guard.refused) == 2


def test_gems_items_and_messages(tool):
    """166 gems in all at the start: 41 may go. Two items in the lab: one may go. Six messages."""
    assert tool.run("order gift 56 --gems astral 40").ok
    assert tool.run("order gift 56 --gems fire 2").error["code"] == "DIPLOMACY_LIMIT"
    assert tool.run("order gift 56 --item 143").ok
    assert tool.run("order gift 56 --item 319").error["code"] == "DIPLOMACY_LIMIT"
    for i in range(6):
        assert tool.run(f'order message 56 "note {i}"').ok
    assert tool.run('order message 56 "one too many"').error["code"] == "DIPLOMACY_LIMIT"
    assert tool.run("order nap 56").ok


def test_read_only_seat_sends_nothing(tool):
    tool.guard = Guard(Caps(mode="read"), tool.run_harness)
    for cmd in ('order message 56 "hi"', "order gift 56 --gold 1", "order nap 56"):
        assert tool.run(cmd).error["code"] == "DIPLOMACY_LIMIT"
    assert tool.run("show diplomacy").ok and tool.run("order patrol 213").ok


def test_seat_settings():
    s = Seat(nation_file="x")
    assert (s.diplomacy, s.message_screen) == ("full", "off")        # the screen is off by default (2026-12-02)
    c = Caps.of(Seat(nation_file="x", max_gift_gold_share=0.5, max_messages=2))
    assert (c.gold_share, c.messages) == (0.5, 2)
    assert isinstance(GameConfig(name="g", save_dir=Path("."), seats=[s]).llm_seats(), list)
