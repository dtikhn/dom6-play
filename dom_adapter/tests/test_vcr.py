"""The battle setup from the replay data and the battle summary's kills and province defence (RE_LOG E28)."""
from __future__ import annotations

import json
from pathlib import Path

from dom_adapter.cli.main import main
from dom_adapter.fileformat.vcr import decode_setup
from dom_adapter.model.game import load_game
from dom_adapter.model.turnlog import _section, battle_standouts

GAMES = Path(__file__).parent / "fixtures" / "games"
AGARTHA = GAMES / "cc35_t028" / "late_agartha.trn"
TIENCHI = GAMES / "cc35_t028" / "late_tienchi.trn"


def _blob(gs, index: int) -> bytes:
    b = _section(gs, "battles").records("battle")[index]
    return next(c.data for c in b.children if getattr(c, "name", None) == "replay")


def test_decode_setup_fits_to_the_last_byte():
    """cc35 t28, the battle at Listless Lands (20): 131 unit records, 8 commanders, 258 checksums."""
    blob = _blob(load_game(AGARTHA), 0)
    st = decode_setup(blob)
    assert len(st.units.records("unit")) == 131 and len(st.commanders.records("commander")) == 8
    assert len(st.checksums) == 258 and st.ticks == 257000
    # no enchantment (-1), -1, 0, no per-commander entry (-1), two constants, the count, the checksums
    assert st.tail_offset + 4 * 4 + 8 + 2 + 4 * 258 == len(blob)
    keys = {u.key for u in st.units.records("unit")}
    assert all(c.get("unit_id") in keys for c in st.commanders.records("commander"))


def test_decode_setup_refuses_other_bytes():
    assert decode_setup(b"") is None
    assert decode_setup(bytes(4000)) is None
    blob = _blob(load_game(AGARTHA), 0)
    assert decode_setup(blob[:-1]) is None


def test_setup_is_the_same_in_both_seats_files():
    assert load_game(AGARTHA).battles()[0]["setup"] == load_game(TIENCHI).battles()[0]["setup"]


def test_setup_commanders_items_scripts():
    b = load_game(AGARTHA).battles()[0]
    st = b["setup"]
    att, dfn = st["attacker"], st["defender"]
    assert len(att["commanders"]) == 6 and len(dfn["commanders"]) == 2
    assert att["items"] == [{"id": 234, "name": "Fire Plate", "count": 3}]
    assert att["scripted"] == [{"spell": "Magma Bolts", "casters": 6, "slots": 18}]
    assert att["most_equipped"] == [] and att["gems"] == {}
    dragon = next(c for c in dfn["commanders"] if c["cnr"] == 170)
    assert dragon["paths"] == "S4N6" and dragon["flags"] == ["pretender"]
    assert dragon["script"][:2] == ["Body Ethereal", "Personal Regeneration"] and dragon["script"][3:] == ["attack", "attack"]
    assert dragon["then"] == "attack"
    general = next(c for c in dfn["commanders"] if c["cnr"] == 62)
    assert "script" not in general and "items" not in general and general["then"] == "stay_behind_troops"
    infantry = [s for s in att["squads"] if s["unit"]["id"] == 1354]
    assert sum(s["count"] for s in infantry) == 58 and {s["order"] for s in infantry} == {"hold_and_attack"}
    assert st["rounds_about"] == 35 and "replay data" in st["source"]
    line = battle_standouts(b)
    assert "6 of 6 casters script Magma Bolts" in line and "Wise Dragon" in line


def test_summary_kills_and_province_defence():
    b = load_game(AGARTHA).battles()[0]
    att, dfn = b["attacker"], b["defender"]
    assert (att["start"], att["survived"], att["kills"]) == (110, 29, 56)
    units = {u["unit"]["id"]: u for u in dfn["units"]}
    assert units[3929]["kills"] == 9                        # the Dragon: the host log's `battlecount ... kills 9`
    assert units[1577]["kills"] == 22 and units[1577]["lost_mounts"] == 2
    pd = dfn["pd"]
    assert (pd["start"], pd["survived"], pd["kills"]) == (38, 8, 6)
    cav = next(u for u in pd["units"] if u["unit"]["id"] == 137)
    assert (cav["start"], cav["survived"], cav["lost_mounts"]) == (31, 3, 1)
    assert "others" not in b


def test_pd_alone_has_no_defender_army():
    b = load_game(TIENCHI).battles()[1]
    assert b["defender"]["units"] == [] and b["defender"]["pd"]["start"] == 28
    assert b["attacker"]["kills"] == 11                     # the 11 Footmen the province defence lost


def test_no_setup_keeps_the_summary():
    bs = load_game(AGARTHA).battles(setup=False)
    assert all("setup" not in b for b in bs) and bs[0]["defender"]["pd"]["start"] == 38


def test_cli_battle_text_and_list(capsys):
    assert main(["show", "--trn", str(AGARTHA), "battle", "0", "--text"]) == 0
    data = json.loads(capsys.readouterr().out)["data"]
    text = data["text"]
    assert "Gontran (24) Ktonian Necromancer F2E2D2H1 | Fire Plate | script: Magma Bolts x3, then cast_spells" in text
    assert "province defence: kills 6" in text and "Horse Tribe Cavalry (137): 3/31, kills 6, 1 dismounted" in text
    assert len(text) < 2500
    assert main(["show", "--trn", str(AGARTHA), "battles"]) == 0
    d = json.loads(capsys.readouterr().out)["data"]
    assert d["columns"][:3] == ["n", "where", "kind"] and "Magma Bolts" in d["rows"][0][d["columns"].index("before")]
    assert main(["show", "--trn", str(AGARTHA), "battle", "0", "--no-setup"]) == 0
    assert "setup" not in json.loads(capsys.readouterr().out)["data"]


def test_brief_news_names_the_standouts(capsys):
    assert main(["show", "--trn", str(AGARTHA), "brief", "--text"]) == 0
    text = json.loads(capsys.readouterr().out)["data"]["text"]
    assert "before the battle: Agartha: 6 of 6 casters script Magma Bolts" in text
    assert "full report: dom show battle 0 --text" in text
