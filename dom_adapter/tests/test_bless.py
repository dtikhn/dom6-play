"""Bless effects: the table read from the executable, each nation's picks in the turn file, `show bless` (E45)."""
import json
from pathlib import Path

from dom_adapter.cli.main import main
from dom_adapter.model.game import load_game
from dom_adapter.report import bless as BL
from dom_adapter.staticdata.loader import STATIC

GAMES = Path(__file__).parent / "fixtures" / "games"
T13 = GAMES / "ulm60_t013" / "mid_ulm.trn"
T68 = GAMES / "ulm60_t068" / "mid_ulm.trn"
AI10 = GAMES / "ai40_t010" / "mid_ulm.trn"


def _run(capsys, *argv):
    assert main(list(argv)) == 0
    return json.loads(capsys.readouterr().out)


def test_table():
    b = STATIC.bless
    assert len(b) == 93 and b[0]["name"] == "Increased Morale"
    by = {r["name"]: r for r in b.values()}
    lg = by["Larger"]
    assert (lg["path0"], lg["level0"], lg["path1"], lg["level1"], lg["cost"]) == ("E", "4", "N", "3", "7")
    assert lg["incarnate"] == "1" and lg["passive"] == "1"
    assert by["Winter's Gift"]["scales"] == "cold 1" and by["Etherealness"]["scales"] == "magic 2"
    assert by["Resilient"]["stackable"] == "1" and by["Regeneration"]["stackable"] == "0"
    # manual 4.1.4: every effect of five points or more is incarnate only, none below
    assert all((int(r["cost"]) >= 5) == (r["incarnate"] == "1") for r in b.values())
    assert all(r["text"] for i, r in b.items() if i)


def test_picks_spend_the_bless_points():
    gs = load_game(T13)
    d = BL.bless(gs)
    assert d["god"] == "Odin" and d["god_state"] == "awake" and d["designed_paths"] == "S3D4N4G1"
    assert d["bless_points"] == {"from_paths": 8, "spent": 8}
    assert {e["name"]: e["count"] for e in d["effects"]} == {"Magic Resistance": 1, "Resilient": 4, "Poison Resistance": 1}
    # a repeated pick is always an effect the table marks stackable
    for g in sorted(GAMES.glob("*/*.trn")):
        try:
            designs = load_game(g).god_designs()
        except Exception:  # noqa: BLE001 - modded or partial fixtures
            continue
        for nd in designs.values():
            for i in set(nd["bless_ids"]):
                if nd["bless_ids"].count(i) > 1 and i in STATIC.bless:
                    assert STATIC.bless[i]["stackable"] == "1", (g.parent.name, nd["god"], i)


def test_enemy_bless_waits_for_contact(capsys):
    early = _run(capsys, "show", "--trn", str(T13), "bless", "--nation", "57")["data"]
    assert early["known"] is False and "effects" not in early
    late = _run(capsys, "show", "--trn", str(T68), "bless", "--nation", "57")["data"]
    # a rival god's state is not shown (user 2026-11-29): the incarnate effects say when they work, not whether
    assert late["known"] and late["incarnate"].startswith("only while that god is awake") and "god_state" not in late
    reg = next(e for e in late["effects"] if e["name"] == "Regeneration")
    assert reg["incarnate"] and "works_now" not in reg
    rows = _run(capsys, "show", "--trn", str(T13), "bless", "--all")["data"]["nations"]
    assert {r["bless"] for r in rows} == {"own", "unknown"} and all(not r["effects"] for r in rows if r["bless"] == "unknown")


def test_god_state_follows_the_game():
    assert load_game(AI10).god_designs()[60]["state"] == "dormant"
    assert load_game(T13).god_designs()[75]["state"] == "imprisoned"
    assert load_game(T68).god_designs()[75]["state"] == "dead"


def test_static_bless(capsys):
    full = _run(capsys, "static", "bless")["data"]
    assert full["total"] == 92 and "effect" not in full["columns"]
    nat = _run(capsys, "static", "bless", "--path", "N", "--always")["data"]
    assert "effect" in nat["columns"] and all("incarnate" not in r[5] for r in nat["rows"])
    one = _run(capsys, "static", "bless", "unbearable", "splendour")["data"]
    assert one["needs"] == "F8 S4" and one["cost"] == 12 and one["incarnate"] is True
    hits = _run(capsys, "static", "search", "fire", "shield", "--kind", "bless")["data"]
    assert hits[0]["name"] == "Fire Shield"


def test_nations_and_brief(capsys):
    ns = _run(capsys, "show", "--trn", str(T68), "nations")["data"]
    assert {n["name"]: n["bless"] for n in ns}["Ulm"] == "own"
    man = next(n for n in ns if n["name"] == "Man")["pretender"]
    assert set(man) == {"god", "title"}                 # a rival's god: name and title only (user 2026-11-29)
    text = _run(capsys, "show", "--trn", str(T68), "brief", "--text")["data"]["text"]
    assert "bless known: `show bless --nation 57`" in text


def test_throne_bless(capsys):
    """A claimed throne adds its bless effects (user 2026-11-14); the site columns carry them."""
    d = _run(capsys, "show", "--trn", str(T68), "bless")["data"]
    assert {t["throne"]: t["effects"] for t in d["from_thrones"]}["The Throne of War"] == "Morale +1, Attack +1"
    assert _run(capsys, "static", "site", "1333")["data"]["bless_when_claimed"] == ["Morale +1", "Attack +1"]


def test_known_matches_the_bless_screen():
    """User's readings 2026-11-14: ulm60 late shows every nation's bless; ai40 t41 all but R'lyeh (fixture t041)."""
    gs = load_game(GAMES / "ai40_t041" / "mid_ulm.trn")
    assert [BL.known(gs, n)[0] for n in (57, 75, 89)] == [True, True, False]
    assert all(BL.known(load_game(T68), n)[0] for n in (57, 75, 89))


def test_corpses_shown_where_the_game_shows_them():
    """E50: the corpse number is the sum of the two land fields, given only where a death mage or an undead
    priest of ours stands."""
    gs = load_game(T68)
    sensing = gs.corpse_sensing_provinces()
    lands = {l.key: l for l in gs.doc.body.child("lands").records("land")}
    assert sensing
    for p in gs.provinces():
        if p["id"] in sensing:
            assert p["corpses"] == lands[p["id"]].get("corpses") + lands[p["id"]].get("corpses_battle")
        else:
            assert p["corpses"] is None
