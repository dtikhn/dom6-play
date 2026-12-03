"""The pre-turn brief (`dom show brief`) and the score-graph statistics it reads (RE_LOG E24)."""
from __future__ import annotations

import json

import pytest

from dom_adapter.cli.main import main
from dom_adapter.model.game import load_game
from dom_adapter.report.brief import build_brief, render_brief

from .conftest import FIXTURES

GAMES = FIXTURES / "games"
TIENCHI = GAMES / "cc20_t15" / "late_tienchi.trn"
AGARTHA = GAMES / "cc20_t15" / "late_agartha.trn"
IND18 = GAMES / "van3_t18" / "mid_ind.trn"
IND12 = GAMES / "van3_t12" / "mid_ind.trn"
ALL = [TIENCHI, AGARTHA, IND18]

pytestmark = pytest.mark.skipif(not TIENCHI.exists(), reason="fixtures missing")


@pytest.fixture(scope="module")
def briefs():
    return {p: build_brief(load_game(p)) for p in ALL}


def test_statistics_own_rows():
    gs = load_game(TIENCHI)
    rows = gs.statistics()
    assert rows and all(r["turn"] < gs.turn for r in rows)
    last = rows[-1]
    assert (last["turn"], last["provinces"], last["forts"], last["income"], last["gem_income"]) == (14, 5, 2, 1049, 5)
    assert gs.statistics(nation=102)[-1]["income"] == 894       # the other seat's row exists, but only on request


@pytest.mark.parametrize("path", ALL, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_sections_and_size(briefs, path):
    d = briefs[path]
    assert {"economy", "nations", "provinces", "recruitable", "commanders", "research", "frontier", "news",
            "attention"} <= set(d)
    json.dumps(d)
    text = render_brief(d)
    assert text.startswith(f"# {d['game']} turn {d['turn']}")
    for head in ("## Economy", "## Own provinces", "## Commanders", "## Research", "## Frontier"):
        assert head in text
    assert len(text) <= 11_400, len(text)      # 10_000 before scout lines named the other types seen (E43); rivals' capitals (plan 21); population x 10 (E77); site search at 50% naming provinces (plans/17 A1)


@pytest.mark.parametrize("path", ALL, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_economy_uses_own_row_only(briefs, path):
    gs = load_game(path)
    e = briefs[path]["economy"]
    own = gs.statistics()
    assert e["income_last_turn"] == own[-1]["income"] and e["gem_income_last_turn"] == own[-1]["gem_income"]
    assert [h["income"] for h in e["history"]] == [r["income"] for r in own[-6:]]
    assert 0 < e["upkeep"] < e["income_last_turn"]
    assert e["provinces"] == sum(1 for p in gs.provinces() if p["owner"]["id"] == gs.nation)


def test_frontier_borders_and_scouting(briefs):
    rows = {r["id"]: r for r in briefs[TIENCHI]["frontier"]["provinces"]}
    jankeep = rows[11]
    assert jankeep["scout"]["about"] == 110
    assert jankeep["from"] == [{"id": 14, "border": "river", "verdict": "blocked",
                                "reason": jankeep["from"][0]["reason"]}]
    assert {a["id"]: a["verdict"] for a in rows[22]["from"]} == {14: "open", 18: "open"}
    assert [a for a in rows[22]["from"] if a["id"] == 18][0]["border"] == "river"
    text = render_brief(briefs[TIENCHI])
    assert "11 Jankeep | Independents" in text and "river from 14: blocked" in text


def test_enemy_owned_frontier_first(briefs):
    rows = briefs[IND18]["frontier"]["provinces"]
    owners = [r["owner"]["id"] for r in rows]
    first_indep = owners.index(0)
    assert all(o != 0 for o in owners[:first_indep]) and all(o == 0 for o in owners[first_indep:])


def test_offmap_pretender_flagged(briefs):
    d = briefs[TIENCHI]
    pret = next(c for c in d["commanders"] if "pretender" in c["flags"])
    assert pret["cnr"] == 88 and pret["location"] == -7 and pret["province"] is None
    assert pret["status"] == "dead"                       # hp -2: the Wise Dragon died on turn 1 (E27: hp <= 0 = dead)
    assert any(a.startswith("#88 ") and "is dead" in a and "call_god" in a for a in d["attention"])


@pytest.mark.parametrize("path", ALL, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_army_matches_squads(briefs, path):
    full = {c["cnr"]: c for c in load_game(path).commanders(own_only=True)}
    for c in briefs[path]["commanders"]:
        want: dict[str, int] = {}
        for s in full[c["cnr"]]["squads"]:
            for name, n in s["composition"].items():
                want[name] = want.get(name, 0) + n
        assert {a["name"]: a["count"] for a in c["army"]} == want


def test_unled_excludes_mounts(briefs):
    """Dom6 keeps mounts as unit records outside squads; they are not unled troops. A unit of a mount type that
    stands on its own (Tien Chi's summoned Gryphons) is (plan 21: told by the record's rider link, not the type)."""
    gs = load_game(TIENCHI)
    cmd = {c["unit"]["id"] for c in gs.commanders(own_only=True) if c["unit"]}
    own = [u for u in gs.units() if u["nation"] == gs.nation and u["id"] not in cmd and u["squad"] in (None, -1)]
    assert any(u["mount_of"] is not None for u in own), "fixture has mounted units"
    assert sum(u["count"] for e in briefs[TIENCHI]["unled"] for u in e["units"]) == sum(1 for u in own if u["mount_of"] is None)


def test_nations_and_diplomacy(briefs):
    ns = {n["name"]: n for n in briefs[IND18]["nations"]}
    assert set(ns) == {"Ermor", "Pythium", "Ulm", "Marignon"}
    assert ns["Pythium"]["controller"] == "human" and ns["Ulm"]["controller"] == "AI"
    assert all(n["in_game"] and n["relation"] == "no pact" for n in ns.values())
    assert ns["Ermor"]["received"] == ["declined your non-aggression pact"]
    (agartha,) = briefs[TIENCHI]["nations"]
    assert agartha["name"] == "Agartha" and agartha["in_game"]


def test_turn_one_nations_not_defeated():
    """Turn 1 has no relation records yet, so nobody is in the participants list: unknown, not defeated."""
    d = build_brief(load_game(GAMES / "van3_t01" / "mid_ind.trn"))
    assert d["nations"] and all(n["in_game"] is None for n in d["nations"])
    assert "defeated" not in render_brief(d)


def test_cave_walls_are_not_plains():
    from dom_adapter.staticdata import terrain as T
    wall = (1 << 59) | T.CAVE_WALL                  # an unnamed cave-wall province of a random map's cave plane
    assert T.kinds(wall) == ["cave wall"] and not T.has(wall, "plains") and "Plains" not in T.names(wall)
    assert T.kinds(0) == ["plains"] and T.kinds(T.CAVE | T.FRESHWATER) == ["cave", "freshwater"]


def test_recruitable_capital_then_differences(briefs):
    rec = briefs[TIENCHI]["recruitable"]
    assert rec[0]["province"]["id"] == 18 and len(rec[0]["commanders"]) + len(rec[0]["troops"]) > 10
    assert rec[1]["province"]["id"] == 14 and "troops_adds" in rec[1]
    assert {u["name"] for u in rec[1]["troops_lacks"]} == {"Ancestor Vessel"}          # capital only
    cap = {u["name"]: u for u in rec[0]["commanders"]}
    assert cap["Celestial Master"]["capital_only"] and cap["Celestial Master"]["rec"] == 4
    # province 14 has a temple but no lab: CLI policy keeps the mages out of its list, the priest stays
    # ... and the population's independent commanders are listed with the nation's (E33)
    assert {u["name"] for u in rec[1]["commanders"]} == {"Mounted Scout", "Ceremonial Master", "General", "Khan",
                                                        "Commander", "Scout", "Priest"}


def test_prev_changes():
    d = build_brief(load_game(IND18), prev=load_game(IND12))
    ch = d["changes"]
    assert ch["since_turn"] == 12
    now = {p["id"] for p in d["provinces"]}
    old = {p["id"] for p in load_game(IND12).provinces() if p["owner"]["id"] == 67}
    assert {p["id"] for p in ch["gained"]} == now - old and {p["id"] for p in ch["lost"]} == old - now


def test_cli(capsys):
    assert main(["show", "--trn", str(TIENCHI), "brief"]) == 0
    env = json.loads(capsys.readouterr().out)
    assert env["ok"] and env["command"] == "show.brief" and env["data"]["nation"]["id"] == 109
    assert main(["show", "--trn", str(TIENCHI), "brief", "--text"]) == 0
    assert json.loads(capsys.readouterr().out)["data"]["text"].startswith("# cc20 turn 15")
    assert main(["--pretty", "show", "--trn", str(TIENCHI), "brief", "--max-frontier", "3"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("# cc20 turn 15, Early Summer of year 1: T'ien Ch'i") and "more frontier provinces" in out
    assert main(["show", "--trn", str(TIENCHI), "brief", "--prev", str(AGARTHA)]) == 2
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "PREV_OTHER_NATION"


# ---- site-search levels (RE_LOG E25) ------------------------------------------------------------
def test_search_levels_own_nation_only():
    gs = load_game(IND18)
    provs = {p["id"]: p for p in gs.provinces()}
    assert {k: v for k, v in provs[18]["searched"].items() if v} == {"death": 1, "blood": 1}     # Peitevins, D1B1
    assert {k: v for k, v in provs[33]["searched"].items() if v} == {
        "fire": 1, "water": 1, "earth": 2, "astral": 3, "death": 1, "blood": 1, "holy": 2}       # two searchers, max per path
    assert len(provs[35]["searched"]) == 10 and not any(provs[35]["searched"].values())
    foreign_only = []
    for pid in provs:
        keys = {e.get("nation") for e in gs.province_record(pid).child("search_levels").records("entry")}
        if keys and gs.nation not in keys:
            foreign_only.append(pid)
    assert foreign_only, "fixture has provinces only other nations searched"
    assert all(not any(provs[pid]["searched"].values()) for pid in foreign_only)


def test_search_rule():
    from dom_adapter.constraints import Context, check_order
    ctx = Context(load_game(IND18))

    def codes(cnr):
        return [f.code for f in check_order({"kind": "search_sites", "cnr": cnr}, ctx)]
    assert codes(105) == ["SEARCH_NOTHING_NEW"]      # D1B1 in Greendale, searched at D1B1
    assert codes(46) == ["SEARCH_NOTHING_NEW"]       # no magic path at all
    assert codes(213) == []                          # F1W1E2S3H2 finds new paths there
    f = check_order({"kind": "search_sites", "cnr": 105}, ctx)[0]
    assert f.severity == "warning" and "searched at D1B1" in f.message


def test_search_levels_in_brief_and_table(briefs, capsys):
    text = render_brief(briefs[IND18])
    assert "18 Greendale | - | pop 8350 unrest 11 PD 26 dom 0 | searched D1B1" in text
    assert "35 Ind [capital]" in text and "searched never" in text
    assert main(["--pretty", "show", "--trn", str(IND18), "provinces", "--owned"]) == 0
    assert "F1W1E2S3D1B1H2" in capsys.readouterr().out


def test_search_rule_spell_and_high_levels():
    """A path revealed by a spell stands at 9; a searcher above the recorded level is not warned (no cap at 4)."""
    from dom_adapter.constraints import Context, check_order
    ctx = Context(load_game(IND18))
    searched = ctx.province(18)["searched"]           # Greendale; Tomaso (#213, F1W1E2S3H2) stands there
    for p in ("fire", "water", "earth", "astral", "holy"):
        searched[p] = 9
    assert [f.code for f in check_order({"kind": "search_sites", "cnr": 213}, ctx)] == ["SEARCH_NOTHING_NEW"]
    searched["astral"] = 2                            # S3 is above S2: something new may be found
    assert check_order({"kind": "search_sites", "cnr": 213}, ctx) == []


def test_search_counts_the_level_the_best_mage_reaches():
    """plans/17 A1 (user 2026-12-02): a province searched at level 1 while a level-2 mage exists is not searched."""
    from types import SimpleNamespace
    from dom_adapter.report import brief as B
    provs = [{"id": i, "searched": {"fire": 1}} for i in range(1, 7)] + [{"id": 7, "searched": {"fire": 2}}]
    ctx = SimpleNamespace(province=lambda pid: {"throne_level": 1 if pid == 3 else 0})
    mage = {"cnr": 9, "status": None, "magic": {"fire": 2}, "location": 5}
    lines = B._search_attention(ctx, provs, [mage], None)
    assert lines and "fire 1/7 to F2" in lines[0] and "not yet: 3(throne) 5 1 2 4" in lines[0]
    weak = {"cnr": 9, "status": None, "magic": {"fire": 1}, "location": 5}
    assert not B._search_attention(ctx, provs, [weak], None)            # level 1 everywhere: done
