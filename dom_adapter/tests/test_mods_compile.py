"""The .dm compiler on two small stacked mods (tests/fixtures/mods), plan 20."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from dom_adapter.mods.compile import compile_stack, stack_key
from dom_adapter.mods.compiler import Compiler
from dom_adapter.mods.lexer import tokenize
from dom_adapter.mods.locate import ModRef

MODS = Path(__file__).parent / "fixtures" / "mods"


@pytest.fixture(scope="module")
def comp() -> Compiler:
    c = Compiler()
    c.apply_file(MODS / "tiny_a.dm")
    c.apply_file(MODS / "tiny_b.dm")
    return c


def test_lexer_multiline_and_comments():
    cmds = list(tokenize('#descr "one\ntwo"\n#hp 12 -- a comment\n-- #hp 99\n#weapon "Test Spear"\n#magicskill 0 2\n'))
    assert [c.cmd for c in cmds] == ["descr", "hp", "weapon", "magicskill"]
    assert cmds[0].s == "one\ntwo"
    assert cmds[1].n == (12,)
    assert cmds[2].ref() == "test spear"
    assert cmds[3].n == (0, 2)


def test_no_errors(comp):
    assert comp.report.errors == []
    assert comp.report.deferred_unresolved == []
    assert comp.events == 1


def test_new_unit_copystats_and_select_by_name(comp):
    u = comp.units.rows[9000]
    assert u["name"] == "Tiny Warrior"
    assert u["hp"] == "17"                          # the later #selectmonster "Tiny Warrior"
    assert u["basecost"] == "40"                    # tiny_b's select of tiny_a's monster wins
    assert u["wpn1"] == "1200" and u["wpn2"] == ""  # #clearweapons, then the mod's weapon by name
    assert (u["armor1"], u["armor2"], u["armor3"]) == ("6", "118", "450")          # no #cleararmor: added
    assert (u["hand"], u["bow"], u["head"], u["body"], u["foot"], u["misc"]) == ("2", "1", "1", "1", "0", "2")
    assert comp.descr["unit"][9000]["text"] == "A tiny warrior.\nIt has a second line."
    assert "new" in comp.touched["unit"][9000]


def test_vanilla_edit_is_touched(comp):
    assert comp.units.rows[250]["basecost"] == "200"
    assert comp.touched["unit"][250] == {"cost"}
    assert 1 not in comp.touched["unit"]           # a unit only copied from is not changed


def test_pretender_form(comp):
    g = comp.units.rows[9002]
    assert (g["basecost"], g["pathcost"], g["startdom"], g["F"]) == ("120", "30", "2", "2")
    assert g["A"] == ""                             # #clearmagic removed the Frost Father's paths
    assert (g["mask1"], g["rand1"], g["link1"], g["nbr1"]) == ("2432", "50", "2", "1")


def test_spells_numbering_and_effects(comp):
    new = sorted(i for i in comp.spells.rows if i not in comp.spells.vanilla_ids)
    assert new == [1500, 1501, 1502, 1503, 1504]    # from 1500 (E71); tiny_b's spell continues after tiny_a's
    bolt, ritual, step, hidden, bolt2 = (comp.spells.rows[i] for i in new)
    assert {(r["attribute"], r["raw_value"]) for r in comp.spell_attrs.of(1502)} == {("700", "2"), ("711", "1750"), ("731", "9000")}
    assert bolt["name"] == "Tiny Bolt" and bolt["researchlevel"] == "2"
    assert bolt["effect_record_id"] != comp.spells.rows[649]["effect_record_id"]    # own copy of Flare's effect
    e = comp.spell_effects.rows[int(ritual["effect_record_id"])]
    assert (e["effect_number"], e["ritual"], e["raw_argument"]) == ("1", "1", "9000")
    assert (ritual["gemcost"], ritual["fatiguecost"], ritual["path1"], ritual["pathlevel1"]) == ("5", "0", "6", "2")
    assert {(r["attribute"], r["raw_value"]) for r in comp.spell_attrs.of(1501)} == {("278", "5")}
    assert hidden["school"] == "-1"
    assert bolt2["name"] == "Tiny Bolt II" and bolt2["researchlevel"] == "2"


def test_weapon_armor_item_site(comp):
    w = comp.weapons.rows[1200]
    assert w["name"] == "Test Spear"
    assert comp.weapon_effects.rows[int(w["effect_record_id"])]["raw_argument"] == "9"
    assert {r["protection"] for r in comp.armor_prot.of(450)} == {"7"}
    i = comp.items.rows[760]
    assert (i["name"], i["type"], i["constlevel"], i["mainpath"], i["mainlevel"]) == ("Tiny Ring", "misc", "2", "F", "1")
    s = comp.sites.rows[1750]
    assert (s["name"], s["path"], s["F"], s["hcom1"]) == ("Tiny Shrine", "Holy", "2", "9000")


def test_bless(comp):
    b = comp.bless.rows[1]
    assert (b["path0"], b["level0"], b["path1"], b["level1"], b["cost"]) == ("F", "3", "N", "1", "4")


def test_nation(comp):
    fort_troops = {r["monster_number"] for r in comp.by_nation["fort_troop_types_by_nation"].of(5)}
    fort_coms = {r["monster_number"] for r in comp.by_nation["fort_leader_types_by_nation"].of(5)}
    assert fort_troops == {"9000"} and fort_coms == {"9000"}                    # #clearrec, then the new lists
    attrs = [(r["attribute"], r["raw_value"]) for r in comp.nation_attrs.of(5)]
    assert ("294", "1") in attrs                    # #forestrec
    assert ("314", "9002") in attrs                 # #cheapgod20
    assert ("52", "1750") in attrs                  # #startsite (the vanilla start sites stay: no #clearsites)
    assert ("133", "250") in attrs                  # #templecost
    assert ("139", "954") in attrs                  # heroes survive #clearrec
    assert any(r["monster_number"] == "9002" for r in comp.by_nation["pretender_types_by_nation"].of(5))
    assert any(r["monster_number"] == "606" for r in comp.by_nation["unpretender_types_by_nation"].of(5))
    assert comp.nation_rules[5] == {"scale_more": {"order": 1}, "bless_bonus": {"F": 2}}
    assert comp.nations.rows[6]["era"] == "0"


def test_compile_stack_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("DOM_DATASETS", str(tmp_path))
    refs = [ModRef("tiny_a.dm", "mods", MODS / "tiny_a.dm"), ModRef("tiny_b.dm", "mods", MODS / "tiny_b.dm")]
    folder = compile_stack(refs)
    assert folder.parent == tmp_path and (folder / "manifest.json").exists()
    man = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    assert [m["name"] for m in man["mods"]] == ["tiny_a.dm", "tiny_b.dm"] and man["n_errors"] == 0
    internal = json.loads((folder / "internal.json").read_text(encoding="utf-8"))
    assert "9001" in internal["unit"] and "9000" not in internal["unit"]
    assert "1503" in internal["spell"]
    with (folder / "descr_units.tsv").open(encoding="utf-8") as f:
        rows = {r["id"]: r for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)}
    assert rows["9000"]["text"] == "A tiny warrior. It has a second line." and "9001" not in rows
    # cached: same key, no recompile; another order gives another key
    assert compile_stack(refs) == folder
    assert stack_key(list(reversed(refs)))[0] != stack_key(refs)[0]
    assert not list(tmp_path.glob("*.tmp-*"))


def test_cli_mods_compile(tmp_path, monkeypatch, capsys):
    """`dom mods compile <file>`: its positional is not the global --mods (they once shared a name)."""
    from dom_adapter.cli.main import main
    monkeypatch.setenv("DOM_DATASETS", str(tmp_path))
    assert main(["mods", "compile", str(MODS / "tiny_a.dm")]) == 0
    env = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert env["ok"] and env["data"]["n_errors"] == 0
    assert main(["--mods", str(MODS / "tiny_a.dm"), "static", "unit", "9000"]) == 0
    env = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert env["data"]["name"] == "Tiny Warrior" and env["data"]["description"].startswith("A tiny warrior")
