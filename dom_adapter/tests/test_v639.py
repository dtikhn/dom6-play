"""Turn files written by the 6.39 host (RE_LOG E69): same layout as 6.37, rivals' details left out or zeroed."""
from __future__ import annotations

import pytest

from dom_adapter.fileformat import versions
from dom_adapter.fileformat.document import parse_document
from dom_adapter.fileformat.parsers import parse_body
from dom_adapter.model import turnlog
from dom_adapter.model.game import load_game
from dom_adapter.report.brief import _remember_owners, build_brief

from .conftest import FIXTURES

GAMES = FIXTURES / "games"
ULM = GAMES / "v639_ulm_t079" / "mid_ulm.trn"
TRN = sorted(GAMES.glob("v639_*/*.trn"))
TAIL = ["mercenaries", "enchantments", "hall_of_fame", "messages", "item_states", "relations", "statistics", "battles"]

pytestmark = pytest.mark.skipif(not ULM.exists(), reason="fixtures missing")


@pytest.mark.parametrize("path", TRN, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_parsed_to_the_end(path):
    data = path.read_bytes()
    doc = parse_document(data, parse_body)
    assert doc.version == 640
    names = [getattr(c, "kind", None) or getattr(c, "name", None) for c in doc.body.children]
    assert names[-8:] == TAIL, names
    assert doc.serialize(recompute_checksum=False) == data
    gs = load_game(path)
    assert not [w for w in gs.warnings if w["code"] in ("TURN_FILE_PARTLY_READ", "UNCHECKED_FILE_VERSION")]
    assert gs.game_info()["game_version"] == "6.39"


def test_versions():
    assert versions.game_version(638) == "6.37" and versions.game_version(640) == "6.39"
    assert versions.checked(640) and versions.checked(641) and not versions.checked(642)
    assert not versions.rival_info_hidden(638) and versions.rival_info_hidden(640)


def test_unchecked_version_warned(monkeypatch):
    monkeypatch.setattr(versions, "CHECKED", frozenset({638}))
    w = [w for w in load_game(ULM).warnings if w["code"] == "UNCHECKED_FILE_VERSION"]
    assert w and w[0]["version"] == 640


def test_own_statistics_kept_rivals_zeroed():
    gs = load_game(ULM)
    own = turnlog.statistics(gs)
    assert own and own[-1]["provinces"] and own[-1]["income"]
    others = [r for r in turnlog._section(gs, "statistics").records("row") if r.get("nation") != gs.nation]
    assert others and not any(r.get(k) for r in others for k in ("provinces", "forts", "income", "gem_income"))


def test_only_own_searches():
    gs = load_game(ULM)
    nations = {e.get("nation") for l in gs.doc.body.child("lands").records("land")
               for e in l.child("search_levels").records("entry")} if gs.doc.body.child("lands") else set()
    nations.discard(-1)
    assert nations == {gs.nation}
    assert any(p["searched"] for p in gs.provinces())


def test_unseen_province_has_no_events():
    out = [p for p in load_game(ULM).provinces() if not p["visible"] and p["seen"]]
    assert out and not any(p["events"].strip() for p in out)
    assert all("6.38" in p["note"] for p in out)


def test_brief_builds():
    gs = load_game(ULM)
    d = build_brief(gs, prev=gs)
    assert not d.get("unavailable"), d.get("unavailable")
    assert d["economy"]


def test_remember_owners_from_previous_turn():
    class Prev:
        turn = 78

        def provinces(self):
            return [{"id": 5, "visible": True, "owner": {"id": 89, "name": "Pythium"}},
                    {"id": 6, "visible": False, "owner": {"id": None, "name": None},
                     "last_known_owner": {"name": "Man", "when": "turn 70", "source": "event log"}},
                    {"id": 7, "visible": True, "owner": {"id": 0, "name": None}}]

    blank = {"visible": False, "seen": True, "owner": {"id": None, "name": None}, "last_known_owner": None}
    provs = {5: dict(blank), 6: dict(blank), 7: dict(blank), 8: {**blank, "seen": False}}
    _remember_owners(provs, Prev())
    assert provs[5]["last_known_owner"] == {"name": "Pythium", "when": "turn 78", "source": "previous turn file"}
    assert provs[6]["last_known_owner"]["name"] == "Man"
    assert provs[7]["last_known_owner"]["name"] == "Independents"
    assert provs[8]["last_known_owner"] is None


def test_wall_trend():
    from dom_adapter.report.brief import _wall_trend
    assert _wall_trend(64, 200) == ", was 200 last turn: down 136 a month, about 1 more month to breach at this rate"
    assert _wall_trend(600, 1000) == ", was 1000 last turn: down 400 a month, about 2 more months to breach at this rate"
    assert _wall_trend(0, 64) == ", was 64 last turn: breached"
    assert _wall_trend(230, 200) == ", was 200 last turn: repaired 30"
    assert _wall_trend(200, 200) == "" and _wall_trend(200, None) == ""


def test_fort_walls_per_type():
    """E70: other fort families have their own walls (turn files: unbesieged forts read these values)."""
    from dom_adapter.constraints.knowledge import forts
    assert [forts.wall_max(t) for t in (1, 2, 3, 4)] == [200, 500, 1000, 1500]
    assert [forts.wall_max(t) for t in (15, 16, 17, 18)] == [200, 1000, 1500, 2000]
    assert [forts.wall_max(t) for t in (11, 12, 13, 14)] == [200, 400, 600, 1000]
    assert forts.wall_max(28) == 300 and forts.wall_max(10) == 300 and forts.wall_max(None) is None
    gs = load_game(GAMES / "v639_ea_t028" / "early_arcoscephale.trn")
    p5 = next(p for p in gs.provinces() if p["id"] == 5)       # Muspelheim's Giant Fortress, not besieged
    assert forts.name(p5["fort_type"]) == "Giant Fortress" and forts.walls(p5) == {"now": 1000, "max": 1000, "down": False}
