"""Decoded `dom static` views."""
from __future__ import annotations

import json
import subprocess
import sys

from dom_adapter.staticdata.decode import decode_item, decode_spell, decode_unit, path_names
from dom_adapter.staticdata.loader import STATIC


def run(*args):
    out = subprocess.run([sys.executable, "-m", "dom_adapter.cli.main", "static", *args], capture_output=True, text=True)
    return out.returncode, json.loads(out.stdout)


def test_unit_decode_soldier_priest():
    u = decode_unit(STATIC.units[3282])
    assert u["name"] == "Soldier Priest" and u["gold_base"] == 12 and u["sacred"] is True
    assert [w["name"] for w in u["weapons"]] == ["Broad Sword"]
    assert [a["name"] for a in u["armour"]] == ["Scale Mail Hauberk", "Half Helmet", "Shield"]
    assert u["stats"]["hp"] == 10 and u["leadership"]["troops"] == 50 and u["resources"] > 1


def test_unit_decode_mage_and_masks():
    u = decode_unit(STATIC.units[3284])
    assert u["magic"] == {"astral": 1, "holy": 2} and u["commander"]
    assert path_names(128 | 2048 | 65536) == ["fire", "astral", "holy"]


def test_spell_and_item_decode():
    s = decode_spell(STATIC.spells[930])
    assert s["school"] == "conjuration" and s["research_level"] == 2 and s["paths"] == [{"path": "earth", "level": 1}] and s["gem_cost"] == 7
    i = decode_item(STATIC.items[319])
    assert i["name"] == "Fire in a Jar" and i["construction_level"] == 3 and i["type"] == "miscellaneous"   # manual: Lesser Magical Items, level 3


def test_cli_search_and_get():
    code, env = run("search", "flaming arrows")
    assert code == 0 and env["data"][0]["name"] == "Flaming Arrows"
    code, env = run("search", "priest", "--kind", "unit", "--limit", "3")
    assert len(env["data"]) == 3 and env["warnings"][0]["code"] == "TRUNCATED"
    code, env = run("unit", "Soldier Priests")
    assert code == 3 and "3282 Soldier Priest" in env["error"]["hint"]
    code, env = run("unit", "3282", "--raw")
    assert env["data"]["basecost"] == "10012"
    code, env = run("spell", "Summon Ogres")
    assert env["data"]["id"] == 930
