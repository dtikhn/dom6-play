"""A throne is claimed only by the holder of its fort (RE_LOG E84, foxgame T40 and T62): the claim orders given
while the enemy still held the fort set no claim, and the brief had suggested them."""
from __future__ import annotations

from pathlib import Path

import pytest

from dom_adapter.constraints import Context, check_order
from dom_adapter.fileformat.document import parse_document
from dom_adapter.fileformat.parsers import parse_body
from dom_adapter.model.game import GameState, load_game
from dom_adapter.report import thrones as TH

from .conftest import FIXTURES

CASES = [("foxgame_t040", 100, 31, "Vanarus"), ("foxgame_t062", 473, 138, "Xibalba")]


def _ctx(name: str) -> Context:
    d = FIXTURES / "games" / name
    gs = load_game(d / "mid_marignon.trn")
    od = GameState(doc=parse_document((d / "mid_marignon.2h").read_bytes(), parse_body), path=Path("<2h>"))
    return Context(gs, od)


@pytest.mark.parametrize("name,cnr,pid,holder", CASES)
def test_claim_under_an_enemy_fort_is_refused(name, cnr, pid, holder):
    if not (FIXTURES / "games" / name).exists():
        pytest.skip("foxgame fixture missing")
    ctx = _ctx(name)
    assert ctx.location(cnr) == pid
    f = {x.code: x for x in check_order({"kind": "claim_throne", "cnr": cnr}, ctx)}
    assert "CLAIM_FORT_ENEMY_HELD" in f and f["CLAIM_FORT_ENEMY_HELD"].is_error
    assert holder in f["CLAIM_FORT_ENEMY_HELD"].message


@pytest.mark.parametrize("name,cnr,pid,holder", CASES)
def test_thrones_do_not_offer_the_claim(name, cnr, pid, holder):
    if not (FIXTURES / "games" / name).exists():
        pytest.skip("foxgame fixture missing")
    d = TH.thrones(_ctx(name))
    (row,) = [r for r in d["thrones"] if r["province"] == pid]
    assert row["own"] and row["fort_enemy"] and "claimer" not in row and pid not in d["to_claim"]
    line = TH.line(row)
    assert "claimed only by its fort's holder" in line and f"{holder}'s claim stands" in line


def test_pact_blocks_an_attack_in_a_binding_game(monkeypatch):
    """E86 / foxgame T62: Marignon and Ulm had a pact (-13); a move into an Ulm province is dropped by the host."""
    if not (FIXTURES / "games" / "foxgame_t062").exists():
        pytest.skip("foxgame fixture missing")
    ctx = _ctx("foxgame_t062")
    assert ctx.pacts.get(60) == -13 and ctx.diplomacy_setting == "binding"
    ulm = next(pid for pid, p in ctx.provinces.items() if (p.get("owner") or {}).get("id") == 60)
    cnr = next(iter(ctx.commanders))
    f = {x.code: x for x in check_order({"kind": "move", "cnr": cnr, "province": ulm}, ctx)}
    assert f["PACT_BLOCKS_ATTACK"].is_error and "order war" in f["PACT_BLOCKS_ATTACK"].message
    ctx2 = _ctx("foxgame_t062")
    monkeypatch.setattr(type(ctx2), "diplomacy_setting", property(lambda self: "non-binding"))
    f = {x.code: x for x in check_order({"kind": "move", "cnr": cnr, "province": ulm}, ctx2)}
    assert "PACT_BLOCKS_ATTACK" not in f and not f["PACT_BREAK"].is_error
