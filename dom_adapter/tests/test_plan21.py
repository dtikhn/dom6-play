"""Plan 21: the CLI problems the Hellenika seats ran into (and their vanilla twins)."""
from __future__ import annotations

import pytest

from dom_adapter.mods.compiler import Compiler
from dom_adapter.model import commander_info as CI
from dom_adapter.staticdata.loader import STATIC

MOD = '''#modname "plan21 test"
#newweapon 1990
#name "Test Falx"
#dmg 10
#twohanded
#slash
#ironweapon
#end
#newmonster 9100
#name "Bare Smith"
#mr 15
#poorleader
#weapon "Test Falx"
#magicskill 3 1
#magicboost 53 1
#magicboost 7 1
#gemprod 4 1
#end
#newmonster 9101
#copystats 2260
#name "Test Captain"
#okleader
#command 25
#noreqtemple
#noreqlab
#end
#newmonster 9102
#copystats 139
#name "Cleared"
#clear
#hp 13
#end
#newitem 990
#copyitem 1
#name "National Thing"
#restricted 69
#nationrebate 69
#magicboost 53 1
#end
#newspell
#copyspell 942
#name "Test Shard"
#farsumcom "Bare Smith"
#end
'''


@pytest.fixture(scope="module")
def comp(tmp_path_factory) -> Compiler:
    p = tmp_path_factory.mktemp("m") / "p21.dm"
    p.write_text(MOD, encoding="utf-8")
    c = Compiler()
    c.apply_file(p)
    return c


def test_new_monster_starts_from_the_game_defaults(comp):
    # user's game screen, Kaeonian Warsmith 12118: no stat commands, hp/str/att/def/prec 10, size 3
    u = comp.units.rows[9100]
    assert (u["hp"], u["str"], u["att"], u["def"], u["prec"], u["size"], u["enc"], u["ap"]) == ("10",) * 5 + ("3", "3", "12")
    assert u["mr"] == "15" and u["leader"] == "10"
    c = comp.units.rows[9102]                       # #clear resets to the defaults, then the mod's own values
    assert c["hp"] == "13" and c["str"] == "10" and c["size"] == "3"


def test_leadership_values_and_command(comp):
    assert comp.units.rows[9101]["leader"] == "75"  # #okleader 50 (Dom6 manual) + #command 25


def test_magicboost_goes_to_the_vanilla_columns(comp):
    u = comp.units.rows[9100]
    assert u["magicboostALL"] == "1"
    assert comp.extras["unit"][9100]["magicboost"] == [[7, 1]]      # no Glamour boost column in BaseU
    it = comp.items.rows[990]
    assert it["restricted1"] == "69"
    assert all(it[L] == "1" for L in "FAWESDNGB")


def test_new_weapon_is_a_damage_weapon_with_its_flags(comp):
    w = comp.weapons.rows[1990]
    e = comp.weapon_effects.rows[int(w["effect_record_id"])]
    assert e["effect_number"] == "2" and e["raw_argument"] == "10"
    mask = int(e["modifiers_mask"])
    assert mask & 1 and mask & 2 and mask & 2097152 and mask & 67108864 and mask & 1099511627776


def test_nationrebate_goes_to_the_forge_columns(comp):
    iid = next(i for i, r in comp.items.rows.items() if r.get("name") == "National Thing")
    assert str(comp.items.rows[iid].get("nationrebate1")) == "69"


def test_gemprod_reads_like_vanilla(comp):
    uid = next(i for i, r in comp.units.rows.items() if r.get("name") == "Bare Smith")
    assert comp.units.rows[uid]["gemprod"] == "1S"                  # vanilla's form "1W"; hellenika_test2 read "4"


def test_noreq_flags_kept(comp):
    uid = next(i for i, r in comp.units.rows.items() if r.get("name") == "Test Captain")
    assert comp.extras["unit"][uid]["noreqtemple"] is True and comp.extras["unit"][uid]["noreqlab"] is True


def test_farsumcom_names_the_commander(comp):
    sid = next(i for i, r in comp.spells.rows.items() if r.get("name") == "Test Shard")
    assert comp.extras["spell"][sid]["farsumcom"] == 9100


def test_research_without_magic():
    from dom_adapter.constraints.rules.research import non_mage_researcher
    assert CI.research_points(1070, {}) == 10                       # Philosopher: Fixed Research 10
    assert CI.research_points(1070, {}, sloth=-2) == 8              # E73: Productivity 2 -> 8
    assert CI.research_points(60, {}) == 3                          # Monk
    assert CI.research_points(60, {}, magic_scale=2) == 5           # fixed + 1 per Magic step (refit, plan 21)
    assert CI.research_points(60, {}, magic_scale=2, inspired=2) == 7   # an Inspiring Researcher reaches it too
    assert "Fixed Research 3" in non_mage_researcher(STATIC.units[60])
    assert non_mage_researcher(STATIC.units[20]) == ""              # Heavy Cavalry


def test_unit_magic_boost():
    assert CI.unit_boost(216, {"fire": 3, "air": 1}) == {"air": -2}  # dragon shape: fire +2, all -2
    assert CI.boosted(216, {"fire": 3, "air": 1}) == {"fire": 3, "air": 0}
    assert CI.unit_boost(20, {"fire": 1}) == {}


def test_research_duplicate_counts_and_runs():
    from dom_adapter.constraints.rules.nation import research_queue
    assert research_queue({"schools": ["conjuration"] * 3}, None) == []
    out = research_queue({"schools": ["conjuration", "evocation", "conjuration", "conjuration"]}, None)
    assert len(out) == 1 and "3 times" in out[0].message


def test_site_commanders_are_commanders():
    assert STATIC.is_commander(23)                                  # Knight Commander, a site #com
    assert STATIC.is_commander(1223)                                # Boar Lord


def test_remote_summon_decodes_the_unit():
    from dom_adapter.staticdata.decode import decode_spell
    e = decode_spell(STATIC.spells[942])["effect"]                  # Call of the Winds
    assert e["summons"]["unit"] == 517 and e["summons"]["how"] == "remote summon, permanent"


def test_restricted_items():
    from dom_adapter.constraints.rules.forge import restricted_to
    assert restricted_to(STATIC.items[43]) == {25, 73, 111}         # Jade Knife: three nations
    assert restricted_to(STATIC.items[1]) == set()


def test_fallen_commander_is_dead():
    """A commander killed this month keeps its province with hp below 0 (plan 21 second list, item 7)."""
    from pathlib import Path
    from dom_adapter.model.game import load_game
    from dom_adapter.constraints import Context
    gs = load_game(Path(__file__).parent / "fixtures" / "games" / "srvtest_t033" / "mid_asphodel.trn")
    c = next(c for c in gs.commanders() if c["cnr"] == 37)
    assert c["unit"]["location"] == 8 and c["status"] == "dead" and not Context(gs).foreign_visible(c["unit"])
    alive = [c for c in gs.commanders() if c["unit"] and c["unit"]["location"] is not None and c["unit"]["location"] >= 0]
    assert alive and all(c["status"] is None for c in alive if c["unit"]["hp"] >= 0)


def test_transfer_from_any_takes_receivers_other_squads():
    """`--from any --squad 1` moves units out of the receiver's squad 0 (hellenika_test T5); without --squad they stay."""
    from pathlib import Path
    from dom_adapter.model.game import load_game
    from dom_adapter.orders.select import SelectError, resolve
    gs = load_game(Path(__file__).parent / "fixtures" / "games" / "test_la_tienchi" / "late_tienchi.trn")
    order = {"kind": "transfer", "to": 93, "type": "Celestial Hound", "count": 3, "from": "any"}
    got = resolve({**order, "squad": 1}, gs)
    sq0 = next(c for c in gs.commanders(own_only=True) if c["cnr"] == 93)["squads"][0]["units"]
    assert len(got["units"]) == 3 and set(got["units"]) <= set(sq0)
    with pytest.raises(SelectError) as e:
        resolve({**order, "squad": 0}, gs)
    assert "15 more in its own squads" in " ".join(map(str, e.value.args))


class _Ctx:
    """Just enough of a Context for the resources rule."""
    nation = 0
    st = None

    def __init__(self, facts):
        self._f = facts

    def facts(self, pid):
        return self._f


def test_recruit_resources_budget():
    """Lama (hellenika_test T8): 80 shown, no fort, unrest 36 -> about 29 a month: one Heavy Cavalry (16) a month."""
    from dom_adapter.constraints.rules.recruit import resources
    lama = {"id": 76, "resources": 80, "fort": False, "unrest": 36, "site_ids": []}
    assert resources({"kind": "recruit", "province": 76, "unit": 20, "count": 1}, _Ctx(lama)) is None
    w = resources({"kind": "recruit", "province": 76, "unit": 20, "count": 2}, _Ctx(lama))
    assert w.code == "RECRUIT_RESOURCES" and w.data["month_estimate"] == 29 and "without a fort" in w.message
    cap = {"id": 78, "resources": 120, "fort": True, "unrest": 0, "site_ids": []}
    assert resources({"kind": "recruit", "province": 78, "unit": 1214, "count": 10}, _Ctx(cap)) is None   # 170 <= 180


def test_mod_building_and_fort_prices(tmp_path):
    """A mod's #labcost, terrain lab costs and #fortcost price the nation's buildings (Hellenika: Karanaac's lab 1200,
    U's forts -50%, Marverni's forest labs 300)."""
    from dom_adapter.constraints.knowledge.prices import building_price, fort_price
    from dom_adapter.mods.locate import ModRef
    from dom_adapter.mods.resolve import for_refs
    from dom_adapter.staticdata import datasets
    from dom_adapter.staticdata import terrain as T
    p = tmp_path / "p21_prices.dm"
    p.write_text('#modname "p21 prices"\n#selectnation 12\n#labcost 1200\n#forestlabcost 300\n#fortcost 50\n#end\n',
                 encoding="utf-8")
    with datasets.use(for_refs([ModRef("p21_prices.dm", "", p)])):
        forest = {"terrain_mask": T.FOREST}
        assert building_price(12, "lab", {"terrain_mask": 0}).amount == 1200
        if forest:
            assert building_price(12, "lab", forest).amount == 300
        assert building_price(12, "lab", {"terrain_mask": None}).amount is None       # terrain needed
        q = fort_price(12, 0)
        assert q.amount == 1500 and "#fortcost" in q.source
    assert fort_price(12, 0).amount == 1000                                            # vanilla again


def test_second_squad_order_keeps_earlier_fields():
    """hellenika_test T6: `order squad 300 0 --position front` then `--order hold_and_attack` lost the position."""
    from dom_adapter.orders.ledger import _insert
    led = {"orders": [{"kind": "squad", "cnr": 300, "squad": 0, "x": 10, "y": -9, "created": "t"}]}
    dropped = _insert(led, {"kind": "squad", "cnr": 300, "squad": 0, "order": "hold_and_attack"})
    assert len(dropped) == 1 and len(led["orders"]) == 1
    got = {k: v for k, v in led["orders"][0].items() if k != "created"}
    assert got == {"kind": "squad", "cnr": 300, "squad": 0, "x": 10, "y": -9, "order": "hold_and_attack"}


def test_script_checks_the_casters_paths():
    """hellenika_test T1: a scripted spell the commander cannot cast passed the check."""
    from pathlib import Path
    from dom_adapter.model.game import load_game
    from dom_adapter.orders.validate import validate_order
    gs = load_game(Path(__file__).parent / "fixtures" / "games" / "test_la_tienchi" / "late_tienchi.trn")
    probs = validate_order({"kind": "script", "cnr": 54, "slots": [127]}, gs)      # Marcus, no magic: Vine Fatigue
    w = [p for p in probs if p.code == "SCRIPT_CANT_CAST"]
    assert w and not w[0].is_error and "Vine Fatigue" in w[0].message


def test_foreign_commanders_only_where_seen():
    """Rival pretenders are never listed; other foreign commanders only in provinces in sight (user 2026-11-29)."""
    from pathlib import Path
    from dom_adapter.constraints import Context
    from dom_adapter.model.game import load_game
    from dom_adapter.report import views as V
    gs = load_game(Path(__file__).parent / "fixtures" / "games" / "srvtest_t033" / "mid_asphodel.trn")
    ctx = Context(gs)
    rows = V.commanders(ctx, include_foreign=True)
    foreign = [r for r in rows if r["cnr"] not in ctx.commanders]
    by_cnr = {c["cnr"]: c for c in gs.commanders()}
    assert all(not by_cnr[r["cnr"]]["unit"].get("pretender") for r in foreign)
    assert all(ctx.sees(by_cnr[r["cnr"]]["unit"]["location"]) for r in foreign)
    hidden = [c for c in gs.commanders() if c["unit"] and c["unit"]["nation"] != gs.nation and c["unit"].get("pretender")]
    assert hidden and all(V.commander_detail(ctx, c["cnr"]) is None for c in hidden)


def test_rival_capital_hidden_until_seen():
    """A rival's capital is given once its province was seen; before that the province with the nation's name."""
    from pathlib import Path
    from dom_adapter.model.game import load_game
    gs = load_game(Path(__file__).parent / "fixtures" / "games" / "srvtest_t004" / "mid_asphodel.trn")
    lands = {p["id"]: p for p in gs.provinces()}
    for n in gs.nations():
        if n["id"] == gs.nation:
            assert n["capital"] is not None
        elif n["capital"] is not None:
            assert lands[n["capital"]]["seen"]
        else:
            g = n.get("capital_guess")
            assert g is None or (g["name"].lower() == n["name"].lower() and not lands[g["id"]]["seen"])
    assert any(n["capital"] is None for n in gs.nations() if n["id"] != gs.nation)


def test_json_orders_take_the_subcommand_words():
    """hellenika_test2 T2, T8: `merc` and a gems `n` were refused in `orders apply`."""
    from dom_adapter.cli.order import _as_subcommand
    assert _as_subcommand({"kind": "merc", "company": 2, "gold": 220})["kind"] == "merc_bid"
    assert _as_subcommand({"kind": "merc", "company": 2, "cancel": True})["kind"] == "merc_cancel"
    assert _as_subcommand({"kind": "gems", "cnr": 1, "path": "astral", "n": -1})["amount"] == -1


def test_search_without_words_lists_the_nations_own(capsys):
    """hellenika_test2 T1: `static search --kind spell --nation 226` was a usage error."""
    import json
    from dom_adapter.cli.main import main
    capsys.readouterr()
    assert main(["static", "search", "--kind", "item", "--nation", "69"]) == 0
    names = {h["name"] for h in json.loads(capsys.readouterr().out)["data"]}
    assert names == {"Sword of the Five Elements", "Armor of the Five Elements"}


def test_transfer_type_joins_the_squad_of_that_type(tmp_path, capsys):
    """hellenika_test2 T7: `transfer --type` made a new squad each time; it joins the receiver's squad of that type."""
    import json
    import shutil
    from pathlib import Path
    from dom_adapter.cli.main import main
    d = tmp_path / "asph1"
    shutil.copytree(Path(__file__).parent / "fixtures" / "games" / "asph1_t050", d)
    trn = str(d / "mid_asphodel.trn")
    capsys.readouterr()
    assert main(["order", "--trn", trn, "transfer", "17", "--type", "1093", "--count", "2"]) == 0
    capsys.readouterr()
    assert main(["show", "--trn", trn, "commander", "17"]) == 0
    squads = {s["index"]: s["composition"] for s in json.loads(capsys.readouterr().out)["data"]["squads"]}
    assert squads[1] == {"Sagittarian Carcass": 5} and len(squads) == 3


# ---- hellenika2 fix cycle (E77, 2026-11-30) ---------------------------------------------------------------------
def test_json_transfer_takes_unled_and_type():
    """hellenika2 T15, T19: `{"kind": "transfer", "to": 69, "unled": true}` was refused as "transfer needs units"."""
    from dom_adapter.cli.order import _as_subcommand
    o = _as_subcommand({"kind": "transfer", "to": 69, "unled": True})
    assert o == {"kind": "transfer", "to": 69, "type": "*", "count": "all", "from": "unled", "squad": 0, "by_type": True}
    assert _as_subcommand({"kind": "transfer", "to": 3, "type": "1214", "count": "all"})["by_type"] is True
    assert "by_type" not in _as_subcommand({"kind": "transfer", "to": 3, "type": "1214", "count": 2, "squad": 1})


def test_population_as_the_game_shows_it():
    """The turn file keeps people in tens; the game (and now the CLI) shows ten times the field (the user, E77)."""
    from pathlib import Path
    from dom_adapter.model.game import load_game
    gs = load_game(Path(__file__).parent / "fixtures" / "games" / "ai40_t041" / "mid_ulm.trn")
    raw = {l.key: l.get("population") for l in gs.doc.body.child("lands").records("land")}
    p = {x["id"]: x for x in gs.provinces()}[49]
    assert p["population"] == raw[49] * 10 and p["population"] > 10000


def test_rider_on_a_flying_mount_flies():
    """E77: the Lord of Heroes on a Pegasus crossed an unfrozen river; Pegasus Riders carry no Flying of their own."""
    from dom_adapter.model.commander_info import has_ability
    mount = int(STATIC.units[367]["mountmnr"])                      # Pegasus Rider -> Pegasus
    rider = {"id": 1, "type": {"id": 367}}
    assert not has_ability(rider, "flying", {}) and has_ability(rider, "flying", {1: {mount}})
    assert not has_ability({"id": 2, "type": {"id": 18}}, "flying", {2: {mount}})   # Militia: no such mount


def test_unranged_province_ritual_names_the_casters_province():
    """E77: Gold of the Korrigan written with province 0 ran on "lnr 0" and did nothing; summons keep 0."""
    from dom_adapter.constraints.knowledge import spells as K
    assert K.acts_here(885) and K.acts_here(882)                    # Enchanted Walls, Iron Walls (local enchantments)
    assert not K.acts_here(930) and not K.acts_here(665)            # Summon Ogres; Arcane Probing has a range
    from pathlib import Path
    from dom_adapter.fileformat.twoh import synthesize_2h
    from dom_adapter.model.game import GameState, load_game
    from dom_adapter.fileformat.document import parse_document
    from dom_adapter.fileformat.parsers import parse_body
    from dom_adapter.orders.apply import apply_orders
    gs = load_game(Path(__file__).parent / "fixtures" / "games" / "dom6ea_" / "early_rlyeh.trn")
    c = {x["cnr"]: x for x in gs.commanders(own_only=True)}[33]
    h2 = synthesize_2h((Path(__file__).parent / "fixtures" / "games" / "dom6ea_" / "early_rlyeh.trn").read_bytes())
    new, _, _ = apply_orders(h2, [{"kind": "cast_ritual", "cnr": 33, "spell": 885}], gs)
    od = GameState(doc=parse_document(new, parse_body), path=None)
    rec = od.doc.body.child("commanders").record("commander", 33)
    assert rec.get("parameter") == 885 and rec.get("param3") == c["unit"]["location"]


def test_god_dominion_and_holy_limit_per_province():
    """The Holy limit is the god's dominion strength (+1 per 5 temples) in each province (the user; hellenika2 T21)."""
    from pathlib import Path
    from dom_adapter.model.game import load_game
    from dom_adapter.orders.validate import validate_order
    gs = load_game(Path(__file__).parent / "fixtures" / "games" / "ai40_t041" / "mid_ulm.trn")
    assert gs.god_dominion() == 4                                    # Odin; 6 temples add 1
    w = [p for p in validate_order({"kind": "recruit", "province": 49, "unit": 1974, "count": 6}, gs)
         if p.code == "RECRUIT_HOLY_LIMIT"]
    assert w and w[0].data["holy_limit"] == 5 and "province 49" in w[0].message
    assert not [p for p in validate_order({"kind": "recruit", "province": 16, "unit": 1974, "count": 5}, gs)
                if p.code == "RECRUIT_HOLY_LIMIT"]


_H2 = __import__("pathlib").Path(__file__).resolve().parents[2] / "dom_agent" / "runs" / "hellenika2" / "turns"


def _h2_copy(tmp_path, turn: str):
    import shutil
    src = _H2 / turn
    if not (src / "modnat_181.trn").exists():
        pytest.skip("hellenika2 run archive not here")
    d = tmp_path / "hellenika2"
    d.mkdir()
    for f in src.iterdir():
        if f.suffix in (".trn", ".map") or f.name == "ftherlnd" or f.name.endswith(".2h.orig"):
            shutil.copy(f, d / (f.name[:-5] if f.name.endswith(".orig") else f.name))
    return d / "modnat_181.trn"


def test_unled_takes_units_whose_leader_left(tmp_path, capsys):
    """hellenika2 T17: 24 Sacred Band Hoplites stayed in the squad of the mercenary captain who left; `show units`
    called them unled, `transfer --unled` found none."""
    import json
    from dom_adapter.cli.main import main
    trn = str(_h2_copy(tmp_path, "t017"))
    capsys.readouterr()
    code = main(["order", "--trn", trn, "--check", "transfer", "284", "--unled"])
    out = json.loads(capsys.readouterr().out)
    assert code in (0, 3) and out["ok"], out
    assert len(out["data"]["order"]["units"]) >= 24


def test_setup_like_copies_an_unset_battle_order(tmp_path, capsys):
    """hellenika2 T19: `setup 151,212,213 --like 43` failed: #43's battle order was unset (code 0)."""
    import json
    from dom_adapter.cli.main import main
    trn = str(_h2_copy(tmp_path, "t019"))
    capsys.readouterr()
    code = main(["order", "--trn", trn, "--check", "setup", "151,212,213", "--like", "43"])
    out = json.loads(capsys.readouterr().out)
    assert code in (0, 3) and "BAD_STANCE" not in json.dumps(out), out
