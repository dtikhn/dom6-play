"""ai40 (Ulm vs three AIs, RE_LOG E29): the turn files that broke the brief, the battle list and the battle counts."""
from __future__ import annotations

import contextlib
import io
import json

import pytest

from dom_adapter.cli.main import main
from dom_adapter.constraints.knowledge import forts
from dom_adapter.model.game import load_game, load_orders
from dom_adapter.report import brief as B

from .conftest import FIXTURES

G = FIXTURES / "games"


def trn(t: str):
    return G / f"ai40_{t}" / "mid_ulm.trn"


@pytest.fixture(scope="module")
def gs():
    out = {}
    for t in ("t026", "t033", "t040", "t041"):
        with contextlib.redirect_stderr(io.StringIO()):
            out[t] = load_game(trn(t))
    return out


def test_negative_item_id_is_an_inactive_item(gs):
    """Albert #196, a mounted Black Lord, carried Boots of Giant Strength (290) as -290 from T26 to T39."""
    c = next(c for c in gs["t026"].commanders() if c["cnr"] == 196)
    boots = c["items"]["feet"]
    assert boots == {"id": 290, "name": "Boots of Giant Strength", "inactive": True}


@pytest.mark.parametrize("t", ["t026", "t033", "t040", "t041"])
def test_brief_builds_every_section(gs, t):
    d = B.build_brief(gs[t], load_orders(G / f"ai40_{t}" / "mid_ulm.2h"))
    text = B.render_brief(d)
    assert d["unavailable"] == {} and "unavailable" not in text
    assert text.startswith(f"# ai40 turn {gs[t].turn}, ")


def test_a_failing_section_is_reported_not_raised(gs, monkeypatch):
    monkeypatch.setattr(B, "_research", lambda *a: 1 / 0)
    d = B.build_brief(gs["t040"])
    text = B.render_brief(d)
    assert "## Research: unavailable (ZeroDivisionError" in text and "## Commanders" in text
    assert [w["section"] for w in B.brief_warnings(d)] == ["research"]


def test_statistics_timer_list_and_battles_on_t026(gs):
    """T24-T31 carried a (57 Man, 60 Ulm, months) entry before the score rows; reading 8 fixed bytes lost the battles."""
    g = gs["t026"]
    assert not g.warnings
    st = g.doc.body.child("statistics")
    assert [(t.get("a"), t.get("b"), t.get("months")) for t in st.child("timers").records("timer")] == [(57, 60, 6)]
    assert len(g.battles()) == 4


def test_summary_counts_are_packed_ints(gs):
    """T40 battle at 6 Nashen: 170 Clockwork Soldiers are written 0x81 + i16; reading u8 made the attacker 524."""
    b = next(b for b in gs["t040"].battles() if b["province"]["id"] == 6)
    assert b["attacker"]["start"] == 235 and b["defender"]["start"] == 161 and "others" not in b
    cw = next(u for u in b["attacker"]["units"] if u["unit"]["id"] == 2321)
    assert cw["start"] == 170 and not cw["commander"]


def test_battle_kinds_and_fort_note(gs):
    kinds = {b["province"]["id"]: b for b in gs["t041"].battles()}
    assert kinds[11]["kind"] == "siege" and kinds[16]["kind"] == "field"
    assert "did not fight" in kinds[16]["note"] and kinds[16]["defender"]["units"] == []
    off = kinds[0]
    assert off["offmap"] and off["kind"] == "special" and off["province"]["name"] == "a special battle"


def test_walls(gs):
    p = {x["id"]: x for x in gs["t040"].provinces()}
    assert forts.walls(p[11]) == {"now": 0, "max": 1000, "down": True}
    assert forts.walls(p[49]) == {"now": 1500, "max": 1500, "down": False}
    text = B.render_brief(B.build_brief(gs["t040"]))
    line = next(l for l in text.splitlines() if "we besiege the Castle of C'tis in 11 C'tis" in l)
    assert "Its walls are down, so it can be stormed" in line and "its lab and recruits are not ours" in line
    assert "recruitable at 11" not in text


def test_items_cli_marks_inactive(capsys):
    assert main(["show", "--trn", str(trn("t026")), "items"]) == 0
    carried = json.loads(capsys.readouterr().out)["data"]["carried"]
    assert {"cnr": 196, "slot": "feet", "id": 290, "inactive": True}.items() <= next(c for c in carried if c["cnr"] == 196).items()


def test_capital_only_commanders_go_to_the_commander_queue():
    """E4: Lord Guardian 113 and Master Mason 748 are commanders only the manual knows; the troop queue lost them."""
    from dom_adapter.constraints.knowledge import recruitment
    from dom_adapter.orders.apply import apply_orders
    d = G / "ai40_t040"
    with contextlib.redirect_stderr(io.StringIO()):
        g = load_game(d / "mid_ulm.trn")
    assert recruitment.is_commander(60, 113) and recruitment.is_commander(60, 748) and not recruitment.is_commander(60, 417)
    _, patches, _ = apply_orders((d / "mid_ulm.2h").read_bytes(),
                                 [{"kind": "recruit", "province": 49, "unit": u, "count": 1} for u in (113, 748, 417)], g)
    assert 113 in patches[0].changes["commanders_recruiting"]
    assert 748 in patches[1].changes["commanders_recruiting"]
    assert "units_recruiting" in patches[2].changes


def test_sixth_squad_refused_when_recorded(tmp_path, capsys):
    """T41: #186 (2 squads) got four new-squad transfers; the fourth needs a sixth slot. It was recorded and only
    later commands fell back with STATE_FALLBACK. Now the order is refused when it is given."""
    import shutil
    shutil.copytree(G / "ai40_t041", tmp_path / "g")
    t = str(tmp_path / "g" / "mid_ulm.trn")
    # plan 21: a typed transfer joins the receiver's squad of that type (Crossbowmen 417 go to squad 1), so the three
    # types without one make squads 2-4 and a transfer by id (always a new squad) needs the sixth
    for ut in ("749", "80", "74"):
        assert main(["order", "--trn", t, "transfer", "186", "--type", ut, "--count", "1"]) == 0, capsys.readouterr().out
        capsys.readouterr()
    assert main(["order", "--trn", t, "transfer", "186", "416"]) == 3
    env = json.loads(capsys.readouterr().out)
    assert env["error"]["code"] == "TOO_MANY_SQUADS" and "--squad" in env["error"]["message"]
    assert main(["order", "--trn", t, "transfer", "186", "416", "--squad", "0"]) == 0
    assert "STATE_FALLBACK" not in capsys.readouterr().out


def _cli(capsys, *argv):
    code = main(list(argv))
    return code, json.loads(capsys.readouterr().out)


def test_item_names_resolve(tmp_path, capsys):
    import shutil
    shutil.copytree(G / "ai40_t041", tmp_path / "g")
    t = str(tmp_path / "g" / "mid_ulm.trn")
    code, env = _cli(capsys, "order", "--trn", t, "forge", "173", "fire brand", "--check")
    assert env["data"]["order"]["item"] == 49
    code, env = _cli(capsys, "order", "--trn", t, "equip", "173", "amulet", "--check")
    assert code == 3 and env["error"]["code"] == "NO_SUCH_ITEM" and "323 Eye of Aiming" in env["error"]["hint"]
    code, env = _cli(capsys, "order", "--trn", t, "equip", "173", "eye of", "--check")
    assert env["data"]["order"]["item"] == 323
    code, env = _cli(capsys, "order", "--trn", t, "forge", "173", "boots", "--check")
    assert code == 3 and env["error"]["code"] == "ITEM_AMBIGUOUS"


def test_independent_recruits_and_refuted_orders(tmp_path, capsys):
    import shutil
    shutil.copytree(G / "ai40_t040", tmp_path / "g")
    t = str(tmp_path / "g" / "mid_ulm.trn")
    code, env = _cli(capsys, "order", "--trn", t, "recruit", "42", "40", "--check")
    assert code == 0 and env["data"]["findings"] == []            # Heavy Infantry from a "Hvy Inf" population
    from dom_adapter.orders.types import KINDS
    assert "attack_province" not in KINDS                         # removed: moving into the province is the attack
    code, env = _cli(capsys, "order", "--trn", t, "research_queue", "construction", "evocation", "construction", "--check")
    assert any(f["code"] == "RESEARCH_DUPLICATE" for f in env["data"]["findings"])


def test_compact_outputs(capsys):
    t = str(trn("t040"))
    code, env = _cli(capsys, "show", "--trn", t, "messages")
    assert "messages" in env["data"] and "scout reports" in env["data"]["left_out"]
    assert all("title" not in m for m in env["data"]["messages"]) and env["game"] == {"turn": 40, "nation": 60}
    code, env = _cli(capsys, "show", "--trn", t, "messages", "--full")
    assert isinstance(env["data"], list) and any(m["kind"] == "scouting" for m in env["data"])
    code, env = _cli(capsys, "show", "--trn", t, "castable", "173", "--all")
    assert env["data"]["columns"][:2] == ["id", "name"] and "rituals" not in env["data"]
    code, env = _cli(capsys, "show", "--trn", t, "summary")
    assert env["game"]["date"] == {"month": "Summer", "season": "summer", "year": 3, "cold_shift": -1, "evidence": "confirmed"}
    assert {n["name"]: n["pretender"]["god"] for n in env["data"]["nations"]}["R'lyeh"] == "Vonones"
    code, env = _cli(capsys, "show", "--trn", t, "scouting")
    r = env["data"]["reports"][0]
    assert "note" in env["data"] and r["at_least"] == sum(u["count"] for u in r["main_units"])


def test_static_decoding():
    from dom_adapter.staticdata.decode import decode_item, decode_spell, decode_unit
    from dom_adapter.staticdata.loader import STATIC
    fb = decode_spell(STATIC.spells[635])["effect"]
    assert fb["damage"] == {"base": 11, "per_path_level": 2, "raw": 2011, "at_minimum_level": 15} and fb["battle_range"]["base"] == 35
    cw = decode_spell(STATIC.spells[1085])["effect"]["summons"]
    assert cw["unit"] == 2321 and cw["count"]["base"] == 10
    assert cw["abilities"][0] == "Exhaustion 10 (max 150)"                  # the drawback first, in the game's words
    soldier = decode_unit(STATIC.units[2321])
    assert "fatigue" in soldier["ability_notes"]["Exhaustion"] and "traits" not in soldier
    assert soldier["summoned_by"] == [{"id": 1085, "name": "Clockwork Soldiers"}] and "gold" not in soldier
    assert decode_item(STATIC.items[295])["path_boost"] == {"earth": 1}
    assert decode_item(STATIC.items[29])["other_effects"]["fixforge"] == 2
    bpi = decode_unit(STATIC.units[74])
    assert [a["slot"] for a in bpi["armour"]] == ["body", "helmet", "shield"] and bpi["armour"][0]["protection"] == 23


def _spells(*argv):
    import json, subprocess, sys
    out = subprocess.run([sys.executable, "-m", "dom_adapter.cli.main", "show", "--trn", str(G / "ai40_t040" / "mid_ulm.trn"),
                          "spells", *argv], capture_output=True, text=True)
    return json.loads(out.stdout)


def test_show_spells_filters():
    """`show spells` alone gives counts (the 277-name list was 10 KB); filters give rows with paths and gems."""
    d = _spells()["data"]
    assert "rows" not in d and d["known"] == 274 and d["by_path"]["earth"] == "26 battle, 13 ritual"
    d = _spells("--path", "E", "--ritual", "--kind", "summon")["data"]
    row = {r[0]: dict(zip(d["columns"], r)) for r in d["rows"]}[1085]
    assert row["paths"] == "E2" and row["gems"] == "4E" and row["kind"] == "ritual" and "Clockwork Soldier" in row["effect"]
    assert all("E" in r[3] and r[4] == "ritual" for r in d["rows"])
    d = _spells("--caster", "48", "--battle")["data"]            # Master Smith F1E2
    assert d["caster"]["paths"] == {"fire": 1, "earth": 2}
    assert d["groups"] and all(set(r[3]) <= set("FE12") for r in d["groups"][0]["rows"])
    d = _spells("--next", "--school", "const")["data"]           # construction is 5: level 6 comes next
    assert d["rows"] and all(r[2] == "Const 6" for r in d["rows"])
    assert _spells("--path", "X")["error"]["code"] == "BAD_FILTER"


def test_spell_numbers_match_manual_tables():
    """Numbers at the spell's own path level are the manual's "+" values (pages 120-150)."""
    from dom_adapter.report.spells import effect_text
    from dom_adapter.staticdata.loader import STATIC
    t = lambda sid: effect_text(STATIC.spells[sid])
    assert t(921) == "summon 30+2/lvl mixed animals"                  # Summon Animals N2: x30+
    assert t(955).startswith("summon 15+1/lvl Great Bear")            # Sloth of Bears N2: x15+
    assert t(645).startswith("damage 10+1/lvl, range 40+5/lvl")       # Arcane Bolt S2: Dmg 10+, Rng 40+
    assert t(244).startswith("damage 8 x6, range 30+5/lvl")           # Fire Flies F1: Dmg 8, NoE 6, Rng 30+


def test_path_boost_spells_and_caster_groups():
    """Battle spells that raise a path say so; `--caster` lists what it casts now, then what +1 in a path opens."""
    d = _spells("--kind", "boost")["data"]
    eff = {r[1]: r[7] for r in d["rows"]}
    assert eff["Phoenix Power"].startswith("path boost: +1 fire") and "only underwater" in eff["Summon Water Power"]
    assert "Storm" in eff["Summon Storm Power"] and "Power of the Spheres" in eff
    assert eff["Summon Earthpower"].startswith("path boost: +1 earth") and "Reinvigoration 4" in eff["Summon Earthpower"]
    d = _spells("--caster", "48", "--battle")["data"]            # Master Smith F1E2
    now, plus = d["groups"]
    assert now["key"] == "castable with its paths now" and plus["key"] == "needs +1 in a path it has"
    assert any(r[1] == "Summon Earthpower" for r in now["rows"]) and any(r[1] == "Blade Wind" for r in plus["rows"])
    assert all(set(r[3]) <= set("FE123") for r in plus["rows"])   # no path it lacks
    assert d["caster"]["boosts_it_can_cast"] == ["948 Summon Earthpower"]


def test_named_battle_positions(tmp_path, capsys):
    """Squads and commanders are placed by named depth and flank; the views read positions back in the same words."""
    import shutil
    from dom_adapter.orders.types import position_name, position_xy
    assert position_xy("front", "left") == (10, -9) and position_xy("Back_Middle", "right flank") == (-5, 9)
    assert position_name(8, 0).startswith("front,") and position_name(-12, 0) == "back, middle (-12, 0)"   # van3 snapshots
    shutil.copytree(G / "ai40_t040", tmp_path / "g")
    t = str(tmp_path / "g" / "mid_ulm.trn")
    code, env = _cli(capsys, "show", "--trn", t, "commanders", "--limit", "200")
    cnr = next(r[0] for r in env["data"]["rows"] if r[4])                      # a commander with units
    code, env = _cli(capsys, "order", "--trn", t, "squad", str(cnr), "0", "--formation", "line", "--position", "front",
                     "--flank", "left")
    assert code == 0, env
    code, env = _cli(capsys, "order", "--trn", t, "placement", str(cnr), "back")
    assert code == 0, env
    code, env = _cli(capsys, "show", "--trn", t, "commander", str(cnr))
    assert env["data"]["squads"][0]["position"] == "front, left flank (10, -9)" and env["data"]["squads"][0]["formation"] == "line"
    assert env["data"]["battle"]["position"] == "back, middle (-10, 0)"
    code, env = _cli(capsys, "order", "--trn", t, "squad", str(cnr), "0", "--position", "sideways")
    assert env["error"]["code"] == "BAD_POSITION"
    code, env = _cli(capsys, "order", "--trn", t, "squad", str(cnr), "0", "--x", "40")
    assert env["error"]["code"] == "BAD_POSITION"


def test_squad_morale_and_split_warnings(tmp_path, capsys):
    """Manual p59: base leadership sets the morale of a commander's squads and how many it leads without penalty."""
    import shutil
    from dom_adapter.model import commander_info as CI
    from dom_adapter.staticdata.loader import STATIC
    by_base = {int(r["leader"]): i for i, r in STATIC.units.items() if (r.get("leader") or "0").isdigit()}
    assert CI.squad_morale(by_base[10], 5)["morale_now"] == -5          # the manual's own example
    assert CI.squad_morale(by_base[100], 3)["morale_now"] == 1 and CI.squad_morale(by_base[100], 4)["morale_now"] == 0
    assert CI.squad_morale(by_base[150], 5)["morale_now"] == 1 and CI.squad_morale(by_base[200], 5)["morale_now"] == 3
    m = CI.squad_morale(by_base[75], 2)
    assert (m["bonus"], m["squads_without_penalty"], m["exact"]) == (0, 2, False)
    shutil.copytree(G / "ai40_t026", tmp_path / "g")
    t = str(tmp_path / "g" / "mid_ulm.trn")
    code, env = _cli(capsys, "show", "--trn", t, "commander", "106")       # Master Smith (50): squads of 9, 3 and 1
    assert "leads 3 now: -1" in env["data"]["leadership"]["squad_morale"]
    assert all("fragile" not in s for s in env["data"]["squads"])
    code, env = _cli(capsys, "order", "--trn", t, "split", "106", "2632", "--check")
    codes = {f["code"]: f for f in env["data"]["findings"]}
    assert codes["SQUAD_MORALE_PENALTY"]["severity"] == "warning" and "SMALL_SQUAD" not in codes
    code, env = _cli(capsys, "order", "--trn", t, "squad", "106", "0", "--formation", "line", "--check")
    assert any(f["code"] == "FORMATION_NEEDS_GOOD_LEADER" for f in env["data"]["findings"])
    code, env = _cli(capsys, "order", "--trn", t, "squad", "93", "0", "--formation", "line", "--check")   # Black Lord
    assert not env["data"]["findings"]
    code, env = _cli(capsys, "order", "--trn", t, "script", "106", "--default", "advance_and_cast", "--check")
    assert not env["data"]["findings"], env                     # code 13: GUI snapshot ea_diff_game t24_advance_cast
    code, env = _cli(capsys, "order", "--trn", t, "script", "106", "--default", "advance_and_cast")
    assert code == 0, env
    code, env = _cli(capsys, "show", "--trn", t, "commander", "106")
    assert env["data"]["battle"]["own_order"] == "advance_and_cast"


def test_pre_game_trims(gs, capsys):
    """Plan 15: the turn-40 brief without repeated lines, afflictions without the unnamed bit, dismounted commanders."""
    d = B.build_brief(gs["t040"], load_orders(G / "ai40_t040" / "mid_ulm.2h"))
    text = B.render_brief(d)
    lines = text.splitlines()
    # one line per affliction, not one per commander (28 lines before)
    assert len([ln for ln in lines if ln.startswith("- disease: ")]) == 1
    assert len([ln for ln in lines if ln.startswith("- diseased units in armies")]) == 1
    assert "is diseased" not in text and "[unknown]" not in text
    # other forts list their commanders as the difference from the capital
    rec = d["recruitable"]
    assert "commanders_adds" not in rec[0] and {u["name"] for u in rec[1]["commanders_lacks"]} >= {"Master Mason"}
    assert "recruitable at 16 Tapanete: commanders: as the capital +426 Scout" in text
    # same-named variants carry their gear
    by = {u["id"]: u for u in rec[0]["commanders"]}
    assert by[114]["variant"] != by[115]["variant"] and "Hammer" in by[114]["variant"]
    assert " researchers (`dom show research` lists them)" in text and "Gold +-" not in text and "scripts action 0" not in text
    assert "about 0" not in text and "no army seen" in text
    # afflictions: bit 2048 comes with disease and has no name
    c = next(c for c in gs["t040"].commanders() if c["cnr"] == 106)
    assert c["unit"]["afflictions"] == ["disease"] and c["unit"]["afflictions_mask"] & 2048
    # five Black Lords, one dismounted (the u16 read gave 256)
    b = gs["t040"].battles()[0]
    lords = next(u for u in b["defender"]["units"] if u["unit"]["id"] == 70)
    assert (lords["start"], lords["lost_mounts"]) == (5, 1)
    # show recruitable: rows, each finding's text once
    main(["show", "--trn", str(trn("t040")), "recruitable", "49"])
    out = capsys.readouterr().out
    r = json.loads(out)["data"]
    assert r["columns"][:5] == ["id", "name", "cmdr", "gold", "res_cost"] and len(out) < 5000
    assert r["province"]["population_type"] is None and set(r.get("findings", {})) <= {"RECRUIT_COMMANDER_POINTS"}


def test_fighting_count_and_war_countdown(gs):
    """Plan 18 / E56: the positive relation value counts fighting (the brief said `contact (code 17)`); the
    countdown after Man's declaration of war on Ulm is shown."""
    from dom_adapter.report.brief import build_brief
    g = gs["t026"]
    rel = g.relations()
    ctis = next(r for r in rel["own"] if r["nation"]["id"] == 75)
    assert ctis["state"] == "fought" and ctis["fought"] == ctis["code"] > 0
    assert [(w["from"]["id"], w["to"]["id"], w["months"]) for w in rel["war_countdowns"]] == [(57, 60, 6)]
