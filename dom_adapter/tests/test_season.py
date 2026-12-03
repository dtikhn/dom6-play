"""E29: the month of a turn. The events of the turn-N file carry turn N-1's month (ai40, all 40 turns)."""
from __future__ import annotations

import contextlib
import io
import re

from dom_adapter.constraints import Context
from dom_adapter.constraints.knowledge.borders import cold_now, crossing
from dom_adapter.model import season
from dom_adapter.model.game import load_game

from .conftest import FIXTURES

G = FIXTURES / "games"


def _load(p):
    with contextlib.redirect_stderr(io.StringIO()):
        return load_game(p)


def test_months():
    assert season.month_name(1) == "Spring" and season.season(1) == "spring"          # the user: turn 1 is mid spring
    assert season.month_name(10) == "Winter" and season.cold_shift(10) == 1
    assert season.month_name(16) == "Summer" and season.cold_shift(16) == -1
    assert season.month_name(12) == "Early Spring" and season.year(12) == 1 and season.cold_shift(12) == 0
    assert season.date(22) == {"month": "Winter", "season": "winter", "year": 1, "cold_shift": 1, "evidence": "confirmed"}


def test_event_labels_carry_last_turns_month():
    for t in ("t010", "t026", "t033", "t040", "t041"):
        gs = _load(G / f"ai40_{t}" / "mid_ulm.trn")
        labels = {re.match(r"(.+?) in the year (\d+)", p["events"]).groups() for p in gs.provinces()
                  if p["events"] and re.match(r"(.+?) in the year (\d+)", p["events"])}
        # each province's newest event is from some earlier turn; the newest of all is last turn's
        newest = (season.month_name(gs.turn - 1), str(season.year(gs.turn - 1)))
        assert newest in labels, (t, sorted(labels))
        assert gs.game_info()["date"]["month"] == season.month_name(gs.turn)


def test_winter_river_crossing_ai40():
    """T10 (Winter): 42 (cold +1) -> 41 (cold 0) across a river worked; the stored scales leave the season out."""
    gs = _load(G / "ai40_t010" / "mid_ulm.trn")
    ctx = Context(gs)
    assert gs.map.border(42, 41) & 2
    assert [ctx.province(p)["scales"]["cold"] for p in (42, 41)] == [1, 0]
    assert [cold_now(ctx, p) for p in (42, 41)] == [2, 1]
    x = crossing(ctx, None, 42, 41)
    assert x.verdict == "open" and "Winter" in x.reason
    assert crossing(ctx, None, 42, 41, turn=4).verdict == "blocked"
