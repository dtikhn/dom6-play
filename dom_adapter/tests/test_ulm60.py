"""ulm60 (MA Ulm, 76 turns): the turns where the CLI stayed silent and the game did not (plans/16)."""
from __future__ import annotations

import contextlib
import io
from pathlib import Path

import pytest

from dom_adapter.constraints import Context, check_order
from dom_adapter.constraints.knowledge import sea
from dom_adapter.model.game import load_game
from dom_adapter.report import brief as B
from dom_adapter.report import views as V

from .conftest import FIXTURES

G = FIXTURES / "games"


@pytest.fixture(scope="module")
def ctx():
    out = {}
    for t in ("t013", "t023", "t056", "t066", "t068"):
        with contextlib.redirect_stderr(io.StringIO()):
            out[t] = Context(load_game(G / f"ulm60_{t}" / "mid_ulm.trn"))
    return out


def codes(c, order):
    return {(f.code, f.severity) for f in check_order(order, c)}


def test_feeble_minded_pretender_leads_no_magic_beings_and_casts_nothing(ctx):
    """T68: Odin #173 is feeble minded. T69 he lost his magic beings' leadership and the game cast nothing."""
    c = ctx["t068"]
    d = V.commander_detail(c, 173)
    assert any("feeble" in str(a).lower() for a in d["afflictions"])
    assert d["leadership"]["magic"]["max"] == 0 and d["leadership"]["undead"]["max"] == 0
    assert ("RESEARCH_FEEBLEMINDED", "error") in codes(c, {"kind": "research", "cnr": 173})


def test_enemy_held_fort_gives_no_lab_and_no_recruits(ctx):
    """T23: province 11 is ours, its fort is not. The host rejected five research orders and a site search there."""
    c = ctx["t023"]
    assert c.facts(11)["besieging"]
    assert ("FORT_ENEMY_HELD", "error") in codes(c, {"kind": "research", "cnr": 170})
    assert ("FORT_ENEMY_HELD", "error") in codes(c, {"kind": "recruit", "province": 11, "unit": 325, "count": 1})
    text = B.render_brief(B.build_brief(c.gs))
    assert "recruitable at 11" not in text and "not ours until it falls" in text


def test_land_commander_cannot_enter_a_sea(ctx):
    """T34 the host rejected three such moves. #67 leads 28 crossbowmen and has no water breathing."""
    c = ctx["t066"]
    e = sea.sea_entry(c, 67)
    assert not e.commander_ok and e.needed == 84 and e.stay == {"Crossbowman": 28}
    got = codes(c, {"kind": "move", "cnr": 67, "province": 31, "via": 22})
    assert ("MOVE_INTO_SEA", "error") in got and ("UNDERWATER_BATTLE", "warning") in got
    assert ("MOVE_INTO_SEA", "error") not in codes(c, {"kind": "move", "cnr": 67, "province": 18})


def test_water_breathing_item_lets_the_wearer_in_and_nobody_else(ctx):
    """#18 wears a Ring of Water Breathing: it enters alone; the ring is no gift for troops."""
    c = ctx["t066"]
    e = sea.sea_entry(c, 18)
    assert e.commander_ok and e.capacity == 0
    assert V.commander_detail(c, 18)["water"]["enters_sea"] is True
    assert V.commander_detail(c, 18)["forge_discount"].startswith("2 gems")


def test_spells_know_which_side_of_the_surface_they_work_on():
    from dom_adapter.staticdata.loader import STATIC
    by = {s["name"]: i for i, s in STATIC.spells.items()}
    assert sea.spell_water(by["Magma Bolts"]) == "land"
    assert sea.spell_water(by["Friendly Currents"]) == "sea"
    assert sea.spell_water(by["Summon Earthpower"]) is None


def test_script_for_a_commander_in_or_bound_for_a_sea(ctx):
    c = ctx["t066"]
    from dom_adapter.staticdata.loader import STATIC
    magma = next(i for i, s in STATIC.spells.items() if s["name"] == "Magma Bolts")
    cmd = c.commander(18)
    old = cmd["order"]
    cmd["order"] = {"code": 1, "name": "move", "parameter": 22, "param2": 31, "param3": 0}
    try:
        assert ("UNDERWATER_BATTLE", "warning") in codes(c, {"kind": "script", "cnr": 18, "slots": [magma]})
    finally:
        cmd["order"] = old
    assert ("UNDERWATER_BATTLE", "warning") not in codes(c, {"kind": "script", "cnr": 18, "slots": [magma]})


def test_frontier_says_who_can_enter_a_sea(ctx):
    text = B.render_brief(B.build_brief(ctx["t066"].gs))
    assert "of our commanders can enter (#18" in text


def test_thrones_list_points_to_win_and_who_claimed_what(ctx):
    """T56: 8 thrones (9 points), 7 to win. Ulm holds 19, 33 and 83 and claimed 33 last turn; R'lyeh claimed 2 and 7.
    Odin stands in 33 (E42)."""
    from dom_adapter.report import thrones as TH
    d = TH.thrones(ctx["t056"])
    assert (d["points_to_win"], d["points_on_map"], d["claimed"], d["not_found_yet"]) == (7, 9, 1, 0)
    assert d["claimed_by_nation"] == {"R'lyeh": 2, "us": 1} and d["to_claim"] == [19, 83]
    assert [r["province"] for r in d["thrones"]] == [33, 19, 83, 2, 7, 27, 45, 57]
    assert d["thrones"][1]["claimer"]["cnr"] == 173 and d["thrones"][1]["claimer"]["provinces_away"] == 2
    assert next(r for r in d["thrones"] if r["province"] == 45)["points"] == 2
    text = B.render_brief(B.build_brief(ctx["t056"].gs))
    assert text.index("## Thrones") < text.index("## Economy")
    assert "victory: 7 throne points of 9 on the map | claimed: R'lyeh 2, us 1" in text
    assert "throne at 19 is ours and unclaimed: send #173" in text


def test_thrones_the_game_has_not_shown_are_not_listed(ctx):
    """T13: four thrones are known; T14 the pretender sensed the other four (27, 57, 7, 83)."""
    from dom_adapter.report import thrones as TH
    d = TH.thrones(ctx["t013"])
    assert [r["province"] for r in d["thrones"]] == [2, 19, 33, 45] and d["not_found_yet"] == 4


def test_astral_projection_warns_about_the_cord(ctx):
    """T59: Odin cast Astral Projection (643) at 45 and was feeble minded from T60. Only the two cord spells warn."""
    from dom_adapter.constraints.rules.rituals import cord_spell
    from dom_adapter.staticdata.loader import STATIC
    assert sorted(s["name"] for i, s in STATIC.spells.items() if cord_spell(i)) == ["Astral Projection", "Mind Hunt"]
    f = [x for x in check_order({"kind": "cast_ritual", "cnr": 173, "spell": 643, "province": 45}, ctx["t056"])
         if x.code == "ASTRAL_CORD_RISK"]
    assert f and f[0].severity == "warning" and "the caster is the pretender" in f[0].message and len(f[0].message) < 260


def test_summons_put_the_castable_mage_summons_first(ctx):
    """T66: Odin could have summoned mages all game (Revenant, Spectral Mage, Mound Fiend...); nothing listed them."""
    from dom_adapter.report import summons as SM
    rows = SM.summons(ctx["t066"], mages=True)
    assert rows and all(r[7] for r in rows)
    names = [r[1] for r in rows]
    assert "Summon Spectre" in names and rows[0][-1].startswith("ok: #")
    states = [r[-1].split(":")[0].split()[0] for r in rows]
    assert states == sorted(states, key=["ok", "research"].index)
    death = SM.summons(ctx["t066"], mages=True, path="death")
    assert death and len(death) < len(rows) and all("D" in r[7] for r in death)
    assert "mage summons: " in B.render_brief(B.build_brief(ctx["t066"].gs))


def test_bulk_orders_take_several_commanders(ctx, tmp_path, capsys):
    import shutil
    from dom_adapter.cli.main import main
    d = tmp_path / "g"
    shutil.copytree(G / "ulm60_t066", d)
    trn = str(d / "mid_ulm.trn")
    assert main(["order", "--trn", trn, "script", "18,28,63", "hold", "hold", "--default", "cast_spells", "--check"]) == 0
    assert capsys.readouterr().out.count('"kind": "script"') == 3
    assert main(["order", "--trn", trn, "setup", "28,63", "--like", "18", "--check"]) == 0
    out = capsys.readouterr().out
    assert out.count('"kind": "script"') == 2 and out.count('"kind": "placement"') == 2
    assert main(["order", "--trn", trn, "forge", "18", "Dwarven", "Hammer", "--check"]) == 0
    assert '"item": 29' in capsys.readouterr().out


def _game(tmp_path, turn="ulm60_t066"):
    import shutil
    d = tmp_path / "g"
    shutil.copytree(G / turn, d)
    return str(d / "mid_ulm.trn")


def test_second_gems_order_replaces_the_first(tmp_path, capsys):
    """T59: a second `gems` order for a commander was added to the first, unlike every other order kind."""
    import json
    from dom_adapter.cli.main import main
    trn = _game(tmp_path)
    assert main(["order", "--trn", trn, "gems", "18", "earth", "2"]) == 0
    capsys.readouterr()
    assert main(["order", "--trn", trn, "gems", "18", "earth", "3"]) == 0
    d = json.loads(capsys.readouterr().out)["data"]
    assert d["pending"] == 1 and d["replaced"] == [{"kind": "gems", "cnr": 18, "path": "earth", "amount": 2}]
    assert main(["order", "--trn", trn, "gems", "18", "fire", "1"]) == 0        # another path is another order
    assert json.loads(capsys.readouterr().out)["data"]["pending"] == 2


def test_battles_are_rows_and_misplaced_commands_get_a_hint(tmp_path, capsys):
    import json
    from dom_adapter.cli.main import main
    trn = str(G / "ulm60_t068" / "mid_ulm.trn")
    assert main(["show", "--trn", trn, "battles"]) == 0
    out = capsys.readouterr().out
    d = json.loads(out)["data"]
    row = dict(zip(d["columns"], d["rows"][1]))
    assert row["where"] == "80 Lightless Cavern" and row["kind"] == "siege" and row["a_left"] == "17/111"
    assert len(out) < 3500 and "not known" in d["note"]
    assert main(["alchemy", "fire", "2"]) == 2
    assert "dom order alchemy" in capsys.readouterr().out
    assert main(["show", "--trn", trn, "commander", "80"]) == 3
    assert "80 is a province" in capsys.readouterr().out
    assert main(["order", "--trn", trn, "transfer", "18", "--type", "Crossbowman", "--count", "0", "--check"]) == 2
    assert "1 or more" in capsys.readouterr().out
    assert main(["order", "--trn", trn, "recruit", "49", "38", "--also", "x:2", "--check"]) == 2
    capsys.readouterr()


def test_brief_names_what_cannot_be_seen_and_what_lies_idle(ctx):
    """T68: 80 read "walls 0/1000, PD 0" and the T69 storm met PD 70 and 60 longbowmen behind the walls."""
    text = B.render_brief(B.build_brief(ctx["t068"].gs))
    line = next(t for t in text.splitlines() if t.startswith("80 Lightless Cavern"))
    assert "its garrison and fort defence are not visible" in line and "PD 0 (ours, outside the walls)" in line
    assert "unseen next door: " in text and "gems lying idle" in text
    assert "units in no commander's squad (count in province): " in text and "mages on defend, by province: " in text


def test_research_queue_about_to_empty():
    from dom_adapter.report.research import queue_runs_out
    one = {"queue": ["thaumaturgy"], "plan": [{"school": "thaumaturgy", "to_level": 4, "turns": 1}]}
    assert "thaumaturgy reaches 4" in queue_runs_out(one)
    assert queue_runs_out({**one, "queue": ["thaumaturgy", "blood"]}) is None
    assert queue_runs_out({"queue": [], "plan": []}) is None


def test_static_filters_and_scry_label(capsys):
    import json
    from dom_adapter.cli.main import main
    from dom_adapter.report.spells import effect_text
    from dom_adapter.staticdata.loader import STATIC
    assert main(["static", "items", "--boosts", "D"]) == 0
    assert "Skull Staff" in capsys.readouterr().out
    assert main(["static", "ability", "stealthy", "--nation", "57"]) == 0
    d = json.loads(capsys.readouterr().out)["data"]
    assert "Mother of Avalon (152) 40" in d["units"]
    assert main(["static", "unit", "Black", "Plate", "Infantry"]) == 0
    assert 72 in json.loads(capsys.readouterr().out)["data"]["same_name_ids"]
    assert effect_text(STATIC.spells[937]).startswith("scry a province")          # Tapestry of Dreams
    assert effect_text(STATIC.spells[643]).startswith("scry a province")          # Astral Projection


def test_squad_warnings_are_judged_after_the_whole_list():
    """SQUAD_MORALE_PENALTY stayed after `order merge` (T26-T46). A new squad gets default orders (attack, box,
    the middle), as the game's <set order>: no warning about the slot."""
    from dom_adapter.cli.write import _state_of
    from dom_adapter.orders.validate import validate_all
    with contextlib.redirect_stderr(io.StringIO()):
        gs = load_game(G / "ulm60_t066" / "mid_ulm.trn")
    h = G / "ulm60_t066" / "mid_ulm.2h"
    c = next(c for c in _state_of(h.read_bytes(), h).commanders(own_only=True) if c["cnr"] == 106)
    first = c["squads"][0]
    new = next(i for i in range(5) if i not in {s["index"] for s in c["squads"]})
    split = {"kind": "split", "cnr": 106, "units": first["units"][:1]}

    def run(*more):
        res = validate_all([dict(split), *more], gs, od=_state_of(h.read_bytes(), h))
        return [p.code for _, ps in res for p in ps]

    assert run() == ["SQUAD_MORALE_PENALTY"]
    assert run({"kind": "merge", "cnr": 106, "squad": new, "into": first["index"]}) == []
    from dom_adapter.orders.apply import apply_orders
    out, _, _ = apply_orders(h.read_bytes(), [dict(split)], gs)
    c = next(c for c in _state_of(out, h).commanders(own_only=True) if c["cnr"] == 106)
    s = next(s for s in c["squads"] if s["index"] == new)
    assert (s["battle_order"], s["target"], s["formation"], s["placement"]) == ("attack", "none", "box", [0, 0])


SNAP_T25 = Path(__file__).resolve().parents[1] / "corpus" / "snaps" / "ea_diff_game"


@pytest.mark.skipif(not (SNAP_T25 / "t25_cloud_trapeze").exists(), reason="GUI snapshots missing")
def test_ranged_ritual_is_written_as_the_game_writes_it():
    """GUI snapshot t25_cloud_trapeze against t25_base (user, 2026-11-14): Muspeldottir #62 in 3 casts Cloud Trapeze
    (1152) at province 8. Order 9, the spell, 3 gems, the target, -1, -1; 3 air gems leave the pool."""
    from dom_adapter.orders.apply import apply_orders
    base = SNAP_T25 / "t25_base"
    with contextlib.redirect_stderr(io.StringIO()):
        gs = load_game(base / "early_muspelheim.trn")
    out, _, _ = apply_orders((base / "early_muspelheim.2h").read_bytes(), [{"kind": "cast_ritual", "cnr": 62, "spell": 1152, "province": 8}], gs)
    assert out == (SNAP_T25 / "t25_cloud_trapeze" / "early_muspelheim.2h").read_bytes()


def test_scout_report_names_what_else_was_seen():
    """The game's scout text names more than the two counted types (user's screenshots, ea_diff_game t25)."""
    from dom_adapter.model.turnlog import scout_seen, scout_seen_text
    s = scout_seen("The province contains about 90 enemy units. The army consists of mainly Shadows, Dust Walkers, "
                   "Kithaironic Lions, Fire Snakes and Heavy Infantries. A huge Sphinx was seen towering over the army. "
                   "The army appears to be commanded by Ushum'galkalamma the Sphinx who radiates power. ")
    assert s == {"also": ["Kithaironic Lions", "Fire Snakes", "Heavy Infantries"], "huge": "Sphinx",
                 "leader": "Ushum'galkalamma the Sphinx", "leader_radiates_power": True}
    s = scout_seen("The army consists of mainly Enkidu Soldiers and Spring Hawks. 3 huge Cave Drakes were seen towering "
                   "over the army. A Umu-apkallu was also seen in the army, it radiated power. "
                   "The army appears to be commanded by Maqlu the Marshmaster. ")
    assert s == {"huge": "3 Cave Drakes", "leader": "Maqlu the Marshmaster", "powerful": ["Umu-apkallu"]}
    assert scout_seen_text(s) == "huge: 3 Cave Drakes; led by Maqlu the Marshmaster; radiating power: Umu-apkallu"
    assert scout_seen("The enemy force appears to consist of a single Slave Mage. ") == {"single": "Slave Mage"}
    assert scout_seen("The province is free from enemy military units. ") == {}


E44_GRID = Path(__file__).parent / "fixtures" / "oracle" / "raw" / "e44_grid.json"


@pytest.mark.skipif(not (SNAP_T25 / "t25_base").exists() or not E44_GRID.exists(), reason="GUI snapshots or probe data missing")
def test_map_move_table_fits_the_host_probe():
    """E44: plain moves two borders away by Muspelheim's lone commanders; the host carried out exactly those the
    half-step table allows, with the map move the unit screen shows (commander +2, minus armor encumbrance; user,
    2026-11-14) and the real terrain (E53: `terrain_cur`, with forests; the giants' `snowmove`). Old commanders are
    left out. Arcoscephale's refusals fit as well."""
    import json
    from dom_adapter.constraints.knowledge import mapmove as MM
    with contextlib.redirect_stderr(io.StringIO()):
        ctx = Context(load_game(SNAP_T25 / "t25_base" / "early_muspelheim.trn"))
    n = 0
    for x in json.loads(E44_GRID.read_text(encoding="utf-8"))["results"]:
        if x["now"] is None or (x["from"], x["to"], x["points"]) == (5, 10, 18):
            continue         # one commander that did not arrive
        m = MM.mover(ctx, x["cnr"])
        if not m.sure:
            continue         # old age or an affliction: the penalty is not known
        legal = any(MM.path_cost(ctx, m, [x["from"], via, x["to"]]) <= m.points for via in x["via"])
        assert legal == x["arrived"], x
        n += 1
    assert n == 43
    with contextlib.redirect_stderr(io.StringIO()):
        ctx = Context(load_game(SNAP_T25 / "t25_base" / "early_arcoscephale.trn"))
    n = 0
    for x in json.loads(E44_GRID.with_name("e44_grid_arco.json").read_text(encoding="utf-8"))["results"]:
        m = MM.mover(ctx, x["cnr"])
        if x["now"] is None or m is None or not m.sure:
            continue
        assert any(MM.path_cost(ctx, m, [x["from"], via, x["to"]]) <= m.points for via in x["via"]) == x["arrived"], x
        n += 1
    assert n == 11
    assert MM.unit_points(117, commander=True) == 10 and MM.unit_points(311, commander=True) == 16   # Commander of Ulm, Mystic


E51 = G / "ulm60_e51_global" / "mid_ulm.trn"


def test_global_enchantment_read_and_recast_warning():
    """E51: Odin cast Mother Oak through the plain ritual order; the record holds the caster's province, and a
    second cast only replaced the first."""
    from dom_adapter.constraints.knowledge.spells import is_global
    from dom_adapter.staticdata.loader import STATIC
    assert is_global(846) and not is_global(643) and sum(is_global(i) for i in STATIC.spells) == 53
    with contextlib.redirect_stderr(io.StringIO()):
        c = Context(load_game(E51))
    (e,) = c.gs.enchantments()
    assert e["spell"]["name"] == "Mother Oak" and e["global"] and e["province"] is None and e["cast_from"]["id"] == 49
    assert e["nation"]["id"] == 60
    f = [x for x in check_order({"kind": "cast_ritual", "cnr": 173, "spell": 846}, c) if x.code == "GLOBAL_ALREADY_UP"]
    assert f and f[0].severity == "warning" and "ours" in f[0].message
    perpetual = {k for k, _ in codes(c, {"kind": "cast_ritual", "cnr": 173, "spell": 708})}
    assert "GLOBAL_ALREADY_UP" not in perpetual and "GLOBAL_NO_EXTRA_GEMS" in perpetual
    assert "GLOBAL_NO_EXTRA_GEMS" not in {k for k, _ in codes(c, {"kind": "cast_ritual", "cnr": 173, "spell": 846, "gems": 80})}
    from dom_adapter.constraints.knowledge.spells import extra_gems_note
    from dom_adapter.staticdata.decode import decode_spell
    assert "Dispel" in extra_gems_note(846) and "Dispel" not in extra_gems_note(643)
    assert "Dispel" in decode_spell(STATIC.spells[846])["gem_cost_note"]



def test_another_nations_global_is_in_our_turn_file_and_in_the_brief():
    """E51: Muspelheim cast The Eyes of God; Arcoscephale's next turn file lists it (not tied to a province)."""
    with contextlib.redirect_stderr(io.StringIO()):
        gs = load_game(G / "ea_e51_seen" / "early_arcoscephale.trn")
        (e,) = gs.enchantments()
        assert e["spell"]["id"] == 1181 and e["global"] and e["nation"]["name"] == "Muspelheim" and e["cast_from"] is None
        text = B.render_brief(B.build_brief(gs))
        own = B.render_brief(B.build_brief(load_game(E51)))
    assert "## Global enchantments in effect (1)\nThe Eyes of God (Muspelheim): " in text
    assert "Mother Oak (ours): Grants 10 Nature gems each month." in own


def test_terrain_is_the_games_own_mask_where_seen():
    """E53: a random map's file has no forest, swamp, waste, farm or highlands; the game deals them out and keeps
    them in land `terrain_cur`, blanked in provinces the player has not seen."""
    from dom_adapter.staticdata import terrain as T
    with contextlib.redirect_stderr(io.StringIO()):
        late = Context(load_game(G / "ulm60_t066" / "mid_ulm.trn"))
        early = Context(load_game(G / "ulm60_t013" / "mid_ulm.trn"))
    names = {i: late.province(i)["terrain"] for i in (19, 32, 39, 12, 30, 49, 8)}
    assert names == {19: ["Small Province", "Freshwater", "Forest"], 32: ["Waste", "Mountains"],
                     39: ["Swamp", "Mountains"], 12: ["Small Province", "Freshwater", "Highlands"],
                     30: ["Freshwater", "Farm"], 49: ["Plains", "Freshwater"], 8: ["Sea", "Forest"]}
    assert {"mountains", "swamp"} <= set(late.facts(39)["terrain"])
    assert all(m & (T.FOREST | T.SWAMP | T.WASTE | T.FARM | T.HIGHLANDS) == 0 for m in late.map.terrain.values())
    unseen = [p for p in early.provinces.values() if not p["terrain_known"]]
    assert unseen and all(p["terrain"][-1] == T.UNKNOWN_NAME and "Plains" not in p["terrain"] for p in unseen)
    assert all(early.facts(p["id"])["terrain"][0] == "unknown" for p in unseen)
    assert T.effective(1 << 32 | 4, 6) == (6, True) and T.effective(1 << 32, 9) == (9, False)   # a sea is what the map says
    assert T.effective(0x80, 0) == (0x80, True)
