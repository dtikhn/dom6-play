"""Plane maps are shifted to the turn file's numbering, and the links between planes come from the turn file's
own neighbour lists (model.game.load_game, RE_LOG E26)."""
from __future__ import annotations

import re

from dom_adapter.constraints import Context, check_order
from dom_adapter.model.game import load_game
from dom_adapter.staticdata.mapfile import MapData

from .conftest_paths import FIXTURES, SNAPS

GAMES = FIXTURES / "games"


def test_underworld_offsets():
    gs = load_game(SNAPS / "t21" / "mid_ind.trn")
    m = gs.map
    # surface neighbours plus the one cave entrance; the underworld's own edges used to leak in at 1..41
    assert m.adjacent(35) == [20, 24, 33, 45, 46, 93]
    under = {p for p in m.neighbours if p > 64}
    assert under and min(under) == 65 and max(under) == 105
    cross = {(a, b) for a in m.neighbours for b in m.neighbours[a] if (a > 64) != (b > 64)}
    assert cross == m.links == {(35, 93), (93, 35)}          # the only edges between planes are the links
    assert (65, 66) in m.neighbour_spec or any(k[0] > 64 for k in m.neighbour_spec)


def test_turn_file_neighbours_match_the_map():
    """Within a plane the turn file's neighbour list is the map's #neighbour adjacency."""
    gs = load_game(GAMES / "cc20_t15" / "late_agartha.trn")
    for pid, nb in gs.turn_neighbours().items():
        same_plane = {n for n in nb if gs.plane_of(n) == gs.plane_of(pid)}
        assert same_plane == set(gs.map.adjacent(pid)) - set(gs.map.linked(pid)), pid


def test_cave_entrances_random_map():
    for f in ("late_agartha.trn", "late_tienchi.trn"):         # both seats see the same links
        gs = load_game(GAMES / "cc20_t15" / f)
        assert gs.map.links == {(4, 34), (34, 4), (15, 39), (39, 15)}
        assert 34 in gs.map.adjacent(4) and gs.map.border(4, 34) == 0
        c = gs.connections()
        assert [(x["from"]["id"], x["to"]["id"]) for x in c] == [(4, 34), (15, 39)]
        assert c[0]["from"]["plane"] == "Pantokrator's Realm" and c[0]["to"]["plane"] == "The Realm Beneath"
        assert c[0]["to"]["name"] == "Gold Crags" and c[0]["gate"] is None
    p = {x["id"]: x for x in gs.provinces()}
    assert p[34]["plane"] == "The Realm Beneath" and p[34]["connections"] == [4] and 4 in p[34]["neighbours"]


def test_gates_of_a_hand_made_map():
    """LADEr's map files join the planes with `#gate <prov> <n>`; the turn file lists the same pairs and the gate number."""
    gs = load_game(GAMES / "LADEr" / "modnat_202.trn")
    first = gs.planes()[1]["first_prov"]
    gates = {}
    for f, off in (("LADEr.map", 0), ("LADEr_plane2.map", first - 1)):
        for line in (GAMES / "LADEr" / f).read_text(encoding="utf-8", errors="replace").splitlines():
            if m := re.match(r"#gate (\d+) (\d+)", line):
                gates.setdefault(int(m[2]), []).append(int(m[1]) + off)
    pairs = {tuple(sorted(v)) for v in gates.values()}
    assert len(pairs) == 14
    assert {(a, b) for a, b in gs.map.links if a < b} == pairs
    for c in gs.connections():
        assert c["gate"] == next(n for n, v in gates.items() if c["from"]["id"] in v)


def test_move_through_a_cave_entrance_is_adjacent():
    gs = load_game(SNAPS / "t21" / "mid_ind.trn")
    f = {x.code for x in check_order({"kind": "move", "cnr": 101, "province": 93}, Context(gs))}
    assert "NOT_ADJACENT" not in f and not any(c.startswith("BORDER_") for c in f)
    f = {x.code for x in check_order({"kind": "move", "cnr": 101, "province": 94}, Context(gs))}
    assert "NOT_ADJACENT" in f                                   # 94 is beyond the entrance


def test_adjacency_without_map_files(tmp_path):
    """Without the map files the turn file's lists still give the adjacency (border types unknown)."""
    src = GAMES / "cc20_t15" / "late_agartha.trn"
    (tmp_path / src.name).write_bytes(src.read_bytes())
    gs = load_game(tmp_path / src.name)
    assert any(w["code"] == "MAP_NOT_FOUND" for w in gs.warnings)
    assert 34 in gs.map.adjacent(4) and gs.map.links == {(4, 34), (34, 4), (15, 39), (39, 15)}
    assert gs.map.adjacent(13) == [6, 7, 8, 11, 12, 19, 20] and gs.map.border(13, 7) == 0


def test_shifted_is_pure():
    m = MapData(terrain={1: 4}, neighbours={1: {2}, 2: {1}}, neighbour_spec={(1, 2): 1, (2, 1): 1}, starts=[1])
    s = m.shifted(10)
    assert s.terrain == {11: 4} and s.neighbours == {11: {12}, 12: {11}} and s.neighbour_spec == {(11, 12): 1, (12, 11): 1}
    assert m.terrain == {1: 4} and m.shifted(0) is m
