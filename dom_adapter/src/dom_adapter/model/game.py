"""GameState: the player's view built from a parsed .trn (+ map + static data).

Only fields that are at least hypotheses are exposed; everything is JSON-able.
Fields whose meaning is not confirmed are reported under `_unconfirmed`.
The same class also wraps a parsed .2h (own provinces, nation, units,
commanders, diplomacy), which is what the writer edits.
"""
from __future__ import annotations

import re

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..binio.cursor import recover_utf8

WEAKDIPLO_BIT = 0x10000     # settings unk5: --weakdiplo, formal diplomacy not binding (RE_LOG E85)
NODIPLO_BIT = 0x20000       # settings unk5: --nodiplo, no formal diplomacy (RE_LOG E85)


def diplomacy_setting(unk5: int | None) -> str | None:
    """binding (the game's default: it enforces pacts, attacks on a partner are dropped), non-binding (--weakdiplo:
    a pact is a promise) or none (--nodiplo). Measured by creating games that differ only in the flag (E85)."""
    if unk5 is None:
        return None
    if unk5 & NODIPLO_BIT:
        return "none"
    return "non-binding" if unk5 & WEAKDIPLO_BIT else "binding"
from ..binio.tree import Record, Field as TField, STATUS_CONFIRMED
from ..fileformat.commander import ITEM_SLOTS, MAX_SQUADS
from ..fileformat.document import Document, parse_document
from ..fileformat.kingdom import GEM_PATHS, PATH_NAMES
from ..fileformat.nation import SCHOOLS
from ..fileformat import versions
from ..fileformat.parsers import parse_body
from ..fileformat.unit import FLAG_CONSERVATIVE_GEMS, STATUS15_PROPHET, STATUS21_PRETENDER
from ..orders.types import (FORMATIONS, ORDER_BY_CODE, READ_ONLY_ORDER_NAMES, OWN_STANCES, SCRIPT_ACTION_NAMES, SQUAD_STANCES, TARGETS,
                            name_of)
from ..staticdata import terrain as T
from ..staticdata import afflictions as AFF
from ..staticdata.loader import STATIC
from ..staticdata.mapfile import MapData, parse_map, find_map_files
from . import season
from .commander_info import display_name
from .scales import scales_text

# province and design scales in file order. Internal, numeric: every one stores its SECOND pole as positive
# (turmoil, sloth, cold, death, misfortune, drain), whatever the key says: E20 (cold), E27 (drain), MagicSites
# columns and the ai40 designs for the other four (model/scales.py). Never print this dict to the agent: output
# goes through scales.scales_text ("Order 2, Productivity 3, ...").
SCALES = ("order", "prod", "cold", "growth", "luck", "drain")
SCALE_FIELDS = {"order": "order", "prod": "prod", "cold": "heat", "growth": "growth", "luck": "luck", "drain": "magic"}
# 16: not documented; crossed like an ordinary border in cc35. The user's reading of the map: a pass-like border
# that costs extra movement (perhaps in winter). Unconfirmed (DIFF_TODO).
BORDER_NAMES = {1: "mountain pass", 2: "river", 4: "impassable", 8: "road",
                16: "border 16 (unconfirmed: likely costs extra movement; crossable)"}
ORDER_NAMES = {**ORDER_BY_CODE, **READ_ONLY_ORDER_NAMES}


def _split(rec: Record) -> tuple[dict[str, Any], dict[str, Any]]:
    """Confirmed/hypothesis fields vs unknown ones, by name."""
    known, unk = {}, {}
    for c in rec.children:
        if c.__class__ is TField or isinstance(c, TField):
            v = c.value
            if v.__class__ is bytes:
                v = v.hex()
            (known if c.status in _KNOWN_STATUS and not c.name.startswith("unk") else unk)[c.name] = v
    return known, unk


_KNOWN_STATUS = frozenset((STATUS_CONFIRMED, "hypothesis"))


def _mount_of(link: int | None) -> int | None:
    """The rider's unit number when this record is a mount or co-rider (unit record +81), else None."""
    return link if link is not None and link >= 0 else None


def research_cost(level: int | None, difficulty: int | None = None) -> int | None:
    """Points to research the next level of a school at `level`: the executable's table (RE_LOG E81; 50, 100, 200,
    400, 700, 1300, 2400, 4400, 8100 at the default difficulty). E27's 50 x 2^level held only to level 4."""
    from .research import cost
    return cost(level, difficulty)


def _spell(sid: int) -> dict:
    return {"id": sid, "name": STATIC.spell_name(sid)}


def _item(iid: int) -> dict:
    """A negative id in an item slot is item -id, equipped but not working (RE_LOG E29: Boots of Giant Strength on
    a mounted Black Lord read -290 until he lost the mount). Hypothesis."""
    if iid is not None and iid < 0:
        return {"id": -iid, "name": STATIC.item_name(-iid), "inactive": True}
    return {"id": iid, "name": STATIC.item_name(iid)}


# design record `awake` (E45): what the god is doing now
GOD_STATES = {0: "awake", 1: "dormant", 2: "imprisoned", -1: "dead"}


def _memo_when_frozen(fn):
    """While the state is frozen (`GameState.frozen()`), the view is built once and the same object returned. Used
    for the turn file during `validate_all`, which rebuilt the same views for every order (foxgame T92)."""
    import functools

    @functools.wraps(fn)
    def wrapper(self, *args, **kw):
        memo = self._frozen
        if memo is None:
            return fn(self, *args, **kw)
        key = (fn.__name__, args, tuple(sorted(kw.items())))
        if key not in memo:
            memo[key] = fn(self, *args, **kw)
        return memo[key]
    return wrapper


@dataclass
class GameState:
    doc: Document
    path: Path
    map: MapData | None = None
    warnings: list[dict] = field(default_factory=list)
    dataset: Any = None               # staticdata.datasets.DataSet; None = vanilla (plan 20)
    _frozen: dict | None = field(default=None, repr=False, compare=False)

    def frozen(self):
        """A context in which the views (provinces, units, commanders ...) are built once and reused. Only for a
        state nothing edits meanwhile, such as the turn file while the orders are checked; callers must not change
        the returned objects."""
        from contextlib import contextmanager

        @contextmanager
        def cm():
            old = self._frozen
            self._frozen = {} if old is None else old
            try:
                yield self
            finally:
                self._frozen = old
        return cm()

    # ---- header ---------------------------------------------------------
    @property
    def nation(self) -> int:
        return self.doc.header.get("nation")

    @property
    def turn(self) -> int:
        return self.doc.header.get("turn")

    def game_info(self) -> dict:
        h = self.doc.header
        s = self.doc.body.child("settings") if self._has("settings") else None
        return {"name": h.get("game_name").removeprefix("srvgame_"), "turn": self.turn,
                "date": season.date(self.turn) if self.turn is not None else None,
                "nation": {"id": self.nation, "name": STATIC.nation_name(self.nation)},
                "era": s.get("era") if s else None, "map_file": s.get("map_file") if s else None,
                "mods": [m.get("name") for m in s.child("mods").records("mod")] if s else None,
                "throne_points_to_win": (s.get("unk4") or None) if s else None,           # E42, confirmed on ulm60
                "turn_limit": (s.get("turn_limit") or None) if s else None,
                "diplomacy": diplomacy_setting(s.get("unk5")) if s else None,
                "winner": self.winner(),
                "version": self.doc.version, "game_version": versions.game_version(self.doc.version),
                **({"data_set": {"mods": [m.get("name") for m in self.dataset.mods], "key": self.dataset.key}}
                   if self.dataset is not None and not self.dataset.is_vanilla else {})}

    def winner(self) -> dict | None:
        """The nation that has won the game, or None while it runs. Settings `winnerid` is 255 in a running game
        and the winner's nation id in the turn file written after the victory (asph1 T53: 53 after 8 of 8 throne
        points; dom6ea_ T78: 44 with every other nation defeated)."""
        if not self._has("settings"):
            return None
        w = self.doc.body.child("settings").get("winnerid")
        if not isinstance(w, int) or not 5 <= w < 255:
            return None
        return {"id": w, "name": STATIC.nation_name(w), "ours": w == self.nation}

    def _has(self, kind: str) -> bool:
        try:
            self.doc.body.child(kind)
            return True
        except KeyError:
            return False

    # ---- provinces ------------------------------------------------------
    def province_record(self, pid: int) -> Record | None:
        if not self._has("lands"):
            return None
        try:
            return self.doc.body.child("lands").record("land", pid)
        except KeyError:
            return None

    @_memo_when_frozen
    def corpse_sensing_provinces(self) -> set[int]:
        """Provinces whose corpse number the game shows this nation: one of its commanders with death magic or an
        undead priest stands there (user 2026-11-15: Ulm sees its capital's corpses with Odin D4 there and not
        province 29's without a death mage; Asphodel sees them with a Carrion Centaur, an undead H1 priest). E50."""
        out: set[int] = set()
        if not self._has("commanders"):
            return out
        for c in self.commanders(own_only=True):
            u = c.get("unit")
            if not u or (u.get("location") or 0) <= 0 or (u.get("hp") or 0) <= 0:
                continue
            m = c.get("magic") or {}
            row = STATIC.units.get(u["type"]["id"]) or {}
            if m.get("death") or (m.get("holy") and row.get("undead") not in (None, "", "0")):
                out.add(u["location"])
        return out

    @_memo_when_frozen
    def _own_locations(self) -> set[int]:
        """Provinces in which a unit of ours stands: those are in sight whatever their record holds."""
        if not self._has("units"):
            return set()
        try:
            return {u["location"] for u in self.units() if u.get("nation") == self.nation and (u.get("location") or 0) > 0}
        except Exception:  # noqa: BLE001 - a file without a readable unit block: fall back on the record alone
            return set()

    @_memo_when_frozen
    def provinces(self) -> list[dict]:
        if not self._has("lands"):
            return []
        out = []
        sensing = self.corpse_sensing_provinces()
        standing = self._own_locations()
        for l in self.doc.body.child("lands").records("land"):
            known, unk = _split(l)
            pid = l.key
            sites = [v for v in l.child("sites").fields().values() if v]
            terrain, terrain_known = T.effective(l.get("terrain_cur"), l.get("terrain"))
            pop = l.get("poptype")
            seen = not (l.get("terrain_cur") or 0) & T.UNSEEN
            # E64: a province seen before and out of sight this turn has its record blanked by the game (owner,
            # population, defence, scales, dominion, buildings all zero); only the name, sites, search levels,
            # terrain, the event log and the throne fields are kept. It is not an empty independent province
            visible = seen and not _blanked(l) or pid in standing
            d = {"id": pid, "name": display_name(l.get("name")),
                 "original_name": display_name(l.get("name2")) if l.get("name2") != l.get("name") else None,
                 "owner": {"id": l.get("owner"), "name": STATIC.nation_name(l.get("owner"))},
                 "fort_owner": l.get("fortowner"), "defence": l.get("defense"),
                 "temple": bool((l.get("buildings") or 0) & 0x10000), "lab": bool((l.get("buildings") or 0) & 0x100),
                 "fort_type": (l.get("buildings") or 0) >> 24,
                 # the turn file keeps people in tens; the game shows ten times the field (the user, hellenika2:
                 # capitals over 30,000; Karanaac's 372 gold at 4034 fits the manual's population / 100)
                 "population": l.get("population") * 10 if l.get("population") is not None else None,
                 "unrest": l.get("unrest"), "resources": l.get("resources"),
                 "population_type": {"id": pop, "name": STATIC.poptype_name(pop)} if pop else None,
                 "throne_level": (l.get("throne_level") or 0) & 7,      # the higher bits are other flags (E42)
                 "throne_claimed_by": l.get("unk_f0") or 0,              # E42, confirmed on ulm60
                 # E50: the game's corpse number, shown where the game shows it: a province in which one of our
                 # commanders with death magic, or an undead priest, stands
                 "corpses": (l.get("corpses") or 0) + (l.get("corpses_battle") or 0) if pid in sensing else None,
                 "seen": seen,     # E42, E53: bit 32 = never seen or sensed
                 "visible": visible,
                 "dominion_nation": l.get("dominion_nation"),
                 "commander_points": {"stored": l.get("com_points_stored") or 0, "waiting": bool(l.get("com_waiting"))},
                 "supply_usage": l.get("supply_usage"), "dominion": l.get("dominion"),
                 "scales": {s: l.get(f"scale_{SCALE_FIELDS[s]}") for s in SCALES},
                 "terrain_mask": terrain, "terrain_known": terrain_known,
                 "terrain": STATIC.terrain_names(terrain, terrain_known),
                 "map_xy": [l.get("map_x"), l.get("map_y")],
                 "sites": [{"id": s, "name": STATIC.site_name(s)} for s in sites],
                 "searched": self._searched(l),
                 "wall_integrity": l.get("wall_integrity"), "siege_defense": l.get("siege_defense"),
                 "under_construction": l.get("under_construction"),
                 "recruitment": self.recruit_queue(l), "repeat_recruitment": self._repeat_queue(l),
                 "events": l.get("event_log") or "",
                 "plane": self.plane_name(pid),
                 "neighbours": self.map.adjacent(pid) if self.map else None,
                 "connections": self.map.linked(pid) if self.map else [],
                 "borders": self._borders(pid),
                 "_unconfirmed": unk}
            if not visible:
                for k in NOT_VISIBLE_FIELDS:
                    d[k] = None
                d["owner"] = {"id": None, "name": None}
                d["temple"] = d["lab"] = None
                d["scales"] = None
                d["last_known_owner"] = _last_owner(d["events"]) if seen else None
                d["note"] = ("not visible this turn: owner, population, defence, fort and scales are unknown, not zero"
                             if seen else "never seen")
                if seen and versions.rival_info_hidden(self.doc.version):
                    d["note"] += ("; since game 6.38 the turn file has no event log for a province out of sight, so "
                                  "its last owner is known only from earlier turns")
            out.append(d)
        return out

    # ---- planes ---------------------------------------------------------
    def planes(self) -> list[dict]:
        """The game's planes in file order (surface first): each numbers its provinces first_prov..last_prov."""
        if not self._has("planes"):
            return []
        return [{"index": i, "name": p.get("name"), "first_prov": p.get("first_prov"), "last_prov": p.get("last_prov"),
                 "map_file": p.get("map_file")} for i, p in enumerate(self.doc.body.child("planes").records("plane"))]

    def _plane_list(self) -> list[dict]:
        if "_planes" not in self.__dict__:
            self.__dict__["_planes"] = self.planes()
        return self.__dict__["_planes"]

    def plane_of(self, pid: int) -> int | None:
        """Index of the plane that holds province `pid` (0 = the surface)."""
        return next((p["index"] for p in self._plane_list() if p["first_prov"] is not None
                     and p["first_prov"] <= pid <= p["last_prov"]), None)

    def plane_name(self, pid: int) -> str | None:
        i = self.plane_of(pid)
        return self._plane_list()[i]["name"] if i is not None else None

    def turn_neighbours(self) -> dict[int, list[int]]:
        """Each province's neighbour list as the turn file stores it (RE_LOG E26): the map's neighbours plus the
        links between planes."""
        if not self._has("lands"):
            return {}
        out = {}
        for l in self.doc.body.child("lands").records("land"):
            try:
                out[l.key] = [v for v in l.child("neighbours").fields().values() if v > 0]
            except KeyError:
                continue
        return out

    def connections(self) -> list[dict]:
        """Links between planes (cave entrances, a map's `#gate`s), once each, the end on the upper plane first.
        A link is a neighbour like any other: a move goes through it in one hop (RE_LOG E26)."""
        if self.map is None:
            return []

        def end(pid: int) -> dict:
            l = self.province_record(pid)
            owner = l.get("owner") if l is not None else None
            return {"id": pid, "name": l.get("name") if l is not None else self.map.names.get(pid),
                    "plane": self.plane_name(pid), "owner": {"id": owner, "name": STATIC.nation_name(owner) if owner is not None else None}}

        out = []
        for a, b in sorted(self.map.links, key=lambda x: ((self.plane_of(x[0]) or 0), x[0], x[1])):
            if ((self.plane_of(a) or 0), a) > ((self.plane_of(b) or 0), b):
                continue
            rec = self.province_record(a)
            out.append({"from": end(a), "to": end(b), "gate": (rec.get("gate") if rec is not None else None) or None})
        return out

    def _searched(self, l: Record) -> dict[str, int]:
        """The highest level at which this nation has searched the province, per path (0 = never). A search
        finds every site of a path up to the searcher's level (manual 3.4.6); 9, the maximum, is what a
        site-revealing spell records for the path(s) it reveals.
        Other nations' searches are in the file too but the game does not show them, so they are left out."""
        out = {p: 0 for p in PATH_NAMES}
        try:
            entries = l.child("search_levels").records("entry")
        except KeyError:
            return out
        for e in entries:
            if e.get("nation") == self.nation and 0 <= e.get("path") < len(PATH_NAMES):
                out[PATH_NAMES[e.get("path")]] = e.get("level")
        return out

    def _borders(self, pid: int) -> dict | None:
        """Neighbours across a special border (river, mountain pass, impassable, road), from the map."""
        if not self.map:
            return None
        out = {}
        for n in self.map.adjacent(pid):
            f = self.map.border(pid, n)
            if f:
                out[n] = next((name for bit, name in sorted(BORDER_NAMES.items(), key=lambda x: -x[0] if x[0] == 4 else x[0]) if f & bit), str(f))
        return out

    @staticmethod
    def recruit_queue(l: Record) -> dict:
        """The recruitment queue the GUI edits (front lists of the province record)."""
        cs = list(l.child("commanders_recruiting").fields().values())
        us = list(l.child("units_recruiting").fields().values())
        cg = list(l.child("commander_goldcosts").fields().values())
        ug = list(l.child("troop_goldcosts").fields().values())
        return {"commanders": [{"unit": {"id": u, "name": STATIC.unit_name(u)}, "gold": g} for u, g in zip(cs, cg)],
                "units": [{"unit": {"id": u, "name": STATIC.unit_name(u)}, "gold": g} for u, g in zip(us, ug)]}

    @staticmethod
    def _repeat_queue(l: Record) -> dict:
        q = l.child("recruit_queue")
        ids = list(q.child("unit_ids").fields().values())
        costs = list(q.child("gold_costs").fields().values())
        nc = q.get("count_commanders")
        return {"commanders": [{"unit": {"id": u, "name": STATIC.unit_name(u)}, "gold": g} for u, g in zip(ids[:nc], costs[:nc])],
                "units": [{"unit": {"id": u, "name": STATIC.unit_name(u)}, "gold": g} for u, g in zip(ids[nc:], costs[nc:])]}

    # ---- units / commanders -------------------------------------------
    def unit_record(self, unr: int) -> Record | None:
        if not self._has("units"):
            return None
        try:
            return self.doc.body.child("units").record("unit", unr)
        except KeyError:
            return None

    @_memo_when_frozen
    def units(self) -> list[dict]:
        if not self._has("units"):
            return []
        out = []
        for u in self.doc.body.child("units").records("unit"):
            known, unk = _split(u)
            flags = u.get("flags") or 0
            aff = u.get("afflictions") or 0
            out.append({"id": u.key, "type": {"id": u.get("type"), "name": STATIC.unit_name(u.get("type"))},
                        "hp": u.get("hp"), "location": u.get("location"), "home": u.get("home"),
                        "afflictions": AFF.names(aff), "afflictions_mask": aff,
                        "age": u.get("age"), "nation": u.get("nation"), "squad": u.get("squad"),
                        "mount_of": _mount_of(u.get("mount_link")),
                        "conservative_gems": bool(flags & FLAG_CONSERVATIVE_GEMS),
                        "prophet": bool((u.get("status15") or 0) & STATUS15_PROPHET),
                        "pretender": bool((u.get("status21") or 0) & STATUS21_PRETENDER), "_unconfirmed": unk})
        return out

    def commander_record(self, cnr: int) -> Record | None:
        if not self._has("commanders"):
            return None
        try:
            return self.doc.body.child("commanders").record("commander", cnr)
        except KeyError:
            return None

    def squad_units(self) -> dict[int, list[int]]:
        """squad id -> unit numbers."""
        out: dict[int, list[int]] = {}
        if self._has("units"):
            for u in self.doc.body.child("units").records("unit"):
                sq = u.get("squad")
                if sq is not None and sq != -1:
                    out.setdefault(sq, []).append(u.key)
        return out

    def god_dominion(self) -> int | None:
        """The own pretender's dominion strength (candles): the high byte of its commander's +152 word, as in a
        pretender file (E45). The temple screen's "Dominion strength" (U, hellenika2 T22: 6 = 6 here, 2 temples);
        Ulm's god went 4 -> 3 over 76 turns with 5 temples (the byte holds no temple bonus). None without a living
        pretender on the map."""
        if not self._has("commanders"):
            return None
        units = {u["id"]: u for u in self.units()}
        for c in self.doc.body.child("commanders").records("commander"):
            u = units.get(c.get("unit_id"))
            if (u and u["nation"] == self.nation and u["pretender"] and (u["hp"] or 0) >= 0
                    and (u["location"] if u["location"] is not None else -1) >= 0):
                v = (c.get("unk_152") or 0) >> 8
                if v:
                    return v
        return None

    @_memo_when_frozen
    def commanders(self, own_only: bool = False) -> list[dict]:
        if not self._has("commanders"):
            return []
        units = {u["id"]: u for u in self.units()}
        squads = self.squad_units()
        out = []
        for c in self.doc.body.child("commanders").records("commander"):
            known, unk = _split(c)
            u = units.get(c.get("unit_id"))
            if own_only and (not u or u["nation"] != self.nation):
                continue
            order = c.get("order")
            items = {}
            for slot, off in ITEM_SLOTS.items():
                v = c.get(f"item_{slot}")
                if v and v != -1:
                    items[slot] = _item(v)
            sq = []
            for i in range(MAX_SQUADS):
                sid = c.get(f"squad{i}")
                if sid == -1:
                    continue
                members = squads.get(sid, [])
                types: dict[str, int] = {}
                for unr in members:
                    tn = units.get(unr, {}).get("type", {}).get("name") or "?"
                    types[tn] = types.get(tn, 0) + 1
                sq.append({"index": i, "id": sid, "units": members, "composition": types,
                           "formation": name_of(FORMATIONS, c.get(f"formation{i}")),
                           "placement": [c.get(f"place_x{i}"), c.get(f"place_y{i}")],
                           "battle_order": name_of(SQUAD_STANCES, c.get(f"stance{i}")),
                           "target": name_of(TARGETS, c.get(f"target{i}"))})
            script = []
            for i in range(5):
                v = c.get(f"script{i}")
                script.append(SCRIPT_ACTION_NAMES.get(v) if v < 0 else _spell(v))
            loc = (u or {}).get("location")
            hp = (u or {}).get("hp")
            # hp below 0: killed this month; the record keeps the province it fell in (hellenika_test T6: a Boar Lord
            # at -984 in 69, a Knossian prophet at -992 in 78; the corpus has no living unit below 0). hp 0 on the
            # map is a foreign commander whose hp is not shown (189 in t23_08_live_all).
            status = ("dead" if hp is not None and hp < 0 else None if loc is None or loc >= 0
                      else "dead" if hp is not None and hp <= 0 else "not_arrived")
            out.append({"cnr": c.key, "name": display_name(c.get("name")), "unit": u, "status": status,
                        "order": {"code": order, "name": ORDER_NAMES.get(order, f"order_{order}"),
                                  "parameter": c.get("parameter"), "param2": c.get("param2"), "param3": c.get("param3")},
                        "ritual": ({"spell": _spell(c.get("parameter")), "gems": c.get("param2"),
                                    "province": c.get("param3")} if order in (9, 60) else None),
                        "forge": _item(c.get("parameter")) if order == 11 else None,
                        "battle": {"script": script,
                                   "own_order": name_of(OWN_STANCES, c.get("own_stance")),
                                   "own_target": name_of(TARGETS, c.get("own_target")),
                                   "placement": [c.get("own_x"), c.get("own_y")],
                                   "conservative_gems": bool(u and u["conservative_gems"])},
                        "squads": sq,
                        "gems": {p: c.get(f"gem{i}") for i, p in enumerate(GEM_PATHS) if c.get(f"gem{i}")},
                        "magic": {p: c.get(f"path_{L}") for L, p in zip("FAWESDNGBH", PATH_NAMES) if c.get(f"path_{L}")},
                        "items": items,
                        "_unconfirmed": unk})
        return out

    # ---- nation ---------------------------------------------------------
    def own_kingdom(self) -> Record | None:
        if not self._has("kingdoms"):
            return None
        try:
            return self.doc.body.child("kingdoms").record("kingdom", self.nation)
        except KeyError:
            return None

    def treasury(self) -> dict:
        k = self.own_kingdom()
        if k is None:
            return {}
        return {"gold": k.get("gold"), "gems": {p: k.child("gems").get(p) for p in GEM_PATHS},
                "capital": k.get("capital"), "turn_unfinished": bool(k.get("unfinished")),
                "lab_items": self.lab_items(),
                "mercenary_bids": [{"slot": i, "bid": b, "province": p} for i, (b, p) in enumerate(
                    zip(k.child("mercenaries").child("bids").fields().values(),
                        k.child("mercenaries").child("provinces").fields().values())) if b]}

    def lab_items(self) -> list[dict]:
        k = self.own_kingdom()
        if k is None:
            return []
        out = []
        for name, v in k.child("lab_items").fields().items():
            if name != "count" and v not in (-1, 0):
                out.append({"slot": int(name), **_item(v)})
        return out

    def research(self) -> dict:
        if not self._has("nation"):
            return {}
        n = self.doc.body.child("nation")
        r = n.child("research")
        q = list(r.child("queue").fields().values())
        queue = []
        for v in q:
            if v == -1:
                break
            queue.append(SCHOOLS[v] if 0 <= v < len(SCHOOLS) else v)
        levels = {s: r.get(s) for s in SCHOOLS}
        progress = {s: r.get(f"progress_{s}") for s in SCHOOLS}
        diff, flags = self._research_settings()
        from .research import restricted
        leg = r.child("legendary") if any(getattr(c, "kind", None) == "legendary" for c in r.children) else None
        return {"levels": levels, "progress": progress,
                "cost_next": {s: research_cost(levels[s], diff) for s in SCHOOLS}, "queue": queue,
                "difficulty": diff, "legendary_restricted": restricted(flags),
                "legendary": [v for name, v in leg.fields().items() if name != "end"] if leg is not None else [],
                "known_spells": [_spell(v) for name, v in n.child("known_spells").fields().items() if name != "end"]}

    def _research_settings(self) -> tuple[int | None, int | None]:
        """(research difficulty, settings flag word) from the turn file; (None, None) for an order file."""
        if not self._has("settings"):
            return None, None
        st = self.doc.body.child("settings")
        return st.get("researchdiff"), st.get("unk5")

    def diplomacy(self) -> list[dict]:
        if not self._has("diplomacy"):
            return []
        from ..fileformat.diplomacy import (KIND_GEMS_BASE, KIND_GOLD, KIND_ITEM, KIND_MESSAGE, KIND_NAP, KIND_NAP_ACCEPT,
                                            KIND_NAP_DECLINE, KIND_WAR)
        names = {KIND_MESSAGE: "message", KIND_GOLD: "gift_gold", KIND_ITEM: "gift_item", KIND_NAP: "nap",
                 KIND_WAR: "declare_war", KIND_NAP_ACCEPT: "nap_accept", KIND_NAP_DECLINE: "nap_decline"}
        out = []
        for a in self.doc.body.child("diplomacy").records("action"):
            kind = a.get("kind")
            name = names.get(kind) or (f"gift_gems:{GEM_PATHS[kind - KIND_GEMS_BASE]}" if KIND_GEMS_BASE <= kind < KIND_GEMS_BASE + 9 else str(kind))
            out.append({"index": a.key, "nation": {"id": a.get("nation"), "name": STATIC.nation_name(a.get("nation"))},
                        "kind": name, "value": a.get("value"), "text": recover_utf8(a.get("text"))})
        return out

    # ---- the turn's news (model/turnlog.py) ----------------------------
    def messages(self) -> list[dict]:
        from . import turnlog
        return turnlog.messages(self)

    def scouting(self) -> list[dict]:
        from . import turnlog
        return turnlog.scouting(self)

    def battles(self, setup: bool = True) -> list[dict]:
        from . import turnlog
        return turnlog.battles(self, setup=setup)

    def mercenaries(self) -> list[dict]:
        from . import turnlog
        return turnlog.mercenaries(self)

    def enchantments(self) -> list[dict]:
        from . import turnlog
        return turnlog.enchantments(self)

    def relations(self) -> dict:
        from . import turnlog
        return turnlog.relations(self)

    def statistics(self, nation: int | None = None) -> list[dict]:
        from . import turnlog
        return turnlog.statistics(self, nation)

    def god_designs(self) -> dict[int, dict]:
        """nation -> the god as designed and as it is now: name, state, bless effect ids (repeats = stacked picks),
        and for the player's own nation the designed path levels. Every nation's design is in the file; the game
        shows another nation's bless only once it is known, so callers filter (report/bless.py). E45."""
        from ..fileformat.design import bless_ids
        if not self._has("designs"):
            return {}
        paths = {}
        if self._has("kingdoms"):
            for k in self.doc.body.child("kingdoms").records("kingdom"):
                raw = k.get("god_paths") or b""
                if any(raw):
                    paths[k.key] = {p: raw[i] for i, p in enumerate("FAWESDNGBH") if raw[i]}
        out = {}
        for d in self.doc.body.child("designs").records("design"):
            if d.get("god_name"):
                out[d.key] = {"god": d.get("god_name"), "title": d.get("title"), "awake": d.get("awake"),
                              "state": GOD_STATES.get(d.get("awake"), f"state {d.get('awake')}"),
                              "bless_ids": bless_ids(d), "paths": paths.get(d.key)}
        return out

    def nations(self) -> list[dict]:
        if not self._has("kingdoms"):
            return []
        designs = {}
        if self._has("designs"):
            for d in self.doc.body.child("designs").records("design"):
                if d.get("god_name"):
                    designs[d.key] = {"god": d.get("god_name"), "title": d.get("title"), "awake": d.get("awake"),
                                      "state": GOD_STATES.get(d.get("awake"), f"state {d.get('awake')}"),
                                      "scales": scales_text({s: d.get(f"scale_{SCALE_FIELDS[s]}") for s in SCALES})}
        out = []
        lands = {q["id"]: q for q in self.provinces()}
        for k in self.doc.body.child("kingdoms").records("kingdom"):
            if k.key < 5:
                continue
            capital, guess = k.get("capital"), None
            if k.key != self.nation and not (lands.get(capital) or {}).get("seen"):
                # a rival's capital is known once its province has been seen (user 2026-11-29); before that the
                # name: a capital carries its nation's name (283 of 283 in the fixtures)
                name = (STATIC.nation_name(k.key) or "").lower()
                hit = [q for q in lands.values() if name and (q.get("name") or "").lower() == name]
                guess = {"id": hit[0]["id"], "name": hit[0]["name"], "sure": False,
                         "note": "??: not seen yet; a capital carries its nation's name"} if len(hit) == 1 else None
                capital = None
            god = designs.get(k.key)
            if god and k.key != self.nation:
                # a rival's god: the game shows its name and title, not its state or scales (user 2026-11-29)
                god = {"god": god["god"], "title": god["title"]}
            out.append({"id": k.key, "name": STATIC.nation_name(k.key), "controller": k.get("controller"),
                        "pretender": god, "capital": capital, **({"capital_guess": guess} if guess else {}),
                        "gold": k.get("gold") if k.key == self.nation else None,
                        "throne_points": k.get("unk_a8") if k.key == self.nation else None})   # hypothesis, E42
        return out


class IncompleteFile(Exception):
    """A turn file whose trailing checksum does not match its content: cut short or still being written."""


NOT_VISIBLE_FIELDS = ("fort_owner", "defence", "fort_type", "population", "unrest", "resources", "population_type",
                      "dominion", "dominion_nation", "supply_usage", "wall_integrity", "siege_defense")
_BLANK_ZERO = ("owner", "fortowner", "buildings", "defense", "poptype", "population", "resources", "unrest", "dominion")
_CONQUERED = re.compile(r"^(?P<when>.*year.*)\r?\n.*was conquered by (?P<who>[^\r\n.]+)", re.M | re.I)


def _blanked(l) -> bool:
    """True for a land record the game has emptied because the province is out of sight (E64)."""
    return not any(l.get(k) for k in _BLANK_ZERO)


def _last_owner(events: str) -> dict | None:
    """The newest "was conquered by X" entry of a province's event log (the log is newest first)."""
    m = _CONQUERED.search(events or "")
    if not m:
        return None
    return {"name": m.group("who").strip(), "when": m.group("when").strip().rstrip(":"), "source": "event log"}


def mod_records(doc: Document) -> list[dict]:
    """The mods the game runs with, in load order: name, folder (the workshop id), version (settings record)."""
    try:
        mods = doc.body.child("settings").child("mods")
    except KeyError:
        return []
    return [{"name": m.get("name") or "", "folder": str(m.get("folder") or ""),
             "version": f"{m.get('major')}.{m.get('minor'):02d}" if isinstance(m.get("minor"), int) else None}
            for m in mods.records("mod")]


def _activate_dataset(gs: GameState) -> None:
    """Point the static tables at the game's data: vanilla for an unmodded game (nothing else runs then), else the
    compiled data set of its mods (plan 20). When that cannot be built, vanilla data with a MOD_DATA_UNAVAILABLE
    warning: the old behaviour, said out loud."""
    from ..staticdata import datasets
    records = mod_records(gs.doc)
    if not records:
        if datasets.current() is not datasets.VANILLA_SET:
            datasets.activate(datasets.VANILLA_SET)
        if datasets.requested() is not None and not datasets.requested().is_vanilla:
            gs.warnings.append({"code": "MOD_MISMATCH", "message": f"--mods/DOM_MODS names {datasets.requested().label}, "
                                "but this game has no mods: vanilla data is used"})
        return
    from ..mods.resolve import for_game
    ds, warns = for_game(records, Path(gs.path).parent)
    datasets.activate(ds)
    gs.dataset = ds
    gs.warnings.extend(warns)
    req = datasets.requested()
    if req is not None and req.key != ds.key and not warns:
        gs.warnings.append({"code": "MOD_MISMATCH", "message": f"--mods/DOM_MODS names {req.label}; the game's own mods "
                            f"({ds.label}) are used"})


def load_game(trn_path: Path) -> GameState:
    data = Path(trn_path).read_bytes()
    from ..binio import checksum as cks
    if len(data) < 16 or not cks.verify(data):
        raise IncompleteFile(f"{Path(trn_path).name} fails its checksum ({len(data)} bytes): the file is not whole")
    doc = parse_document(data, parse_body)
    gs = GameState(doc=doc, path=Path(trn_path))
    _activate_dataset(gs)
    try:
        mf = doc.body.child("settings").get("map_file")
        gdir = Path(trn_path).parent
        # Each plane has its own map file numbered from 1; the turn file numbers the plane's
        # provinces from the plane's first_prov (surface 1..64, "The Realm Beneath" 65..105, ...).
        planes = []
        if gs._has("planes"):
            for p in doc.body.child("planes").records("plane"):
                f = gdir / (p.get("map_file") or "")
                if p.get("map_file") and f.exists():
                    planes.append((f, (p.get("first_prov") or 1) - 1))
        if not planes:
            planes = [(f, 0) for f in find_map_files(gdir, mf)]
        if planes:
            merged = None
            for f, offset in planes:
                m = parse_map(f).shifted(offset)
                if merged is None:
                    merged = m
                else:
                    merged.merge(m)
            gs.map = merged
        else:
            gs.warnings.append({"code": "MAP_NOT_FOUND", "message": f"map file {mf} not next to the turn file; adjacency "
                                "comes from the turn file, border types (rivers, passes, impassable) are unknown"})
    except KeyError:
        gs.warnings.append({"code": "SETTINGS_NOT_PARSED", "message": "settings record not parsed"})
    _add_turn_links(gs)
    _stage_warning(gs)
    _version_warning(gs)
    return gs


def _stage_warning(gs: GameState) -> None:
    """A stage that failed to parse leaves the rest of the file as a blob; say which data is missing instead of
    letting the readers return empty lists (ai40 T24-T31: no battles, nothing said)."""
    for ch in gs.doc.body.children:
        err = getattr(ch, "stage_error", None)
        if err:
            gs.warnings.append({"code": "TURN_FILE_PARTLY_READ", "stage": err["stage"], "unavailable": err["skipped"],
                                "message": f"the turn file could not be read from the {err['stage']} section on "
                                           f"({err['error']}): {', '.join(err['skipped'])} are unavailable this turn, "
                                           "not empty; please report it"})


def _version_warning(gs: GameState) -> None:
    """A file version nobody has checked may have a changed layout that still parses into wrong values."""
    v = gs.doc.version
    if v and not versions.checked(v):
        gs.warnings.append({"code": "UNCHECKED_FILE_VERSION", "version": v, "game_version": versions.game_version(v),
                            "message": f"turn file of game version {versions.game_version(v)} (file tag {v}); the CLI "
                                       f"was checked against tags {sorted(versions.CHECKED)}: figures may be misread, "
                                       "please report it"})


def _add_turn_links(gs: GameState) -> None:
    """The map files carry each plane's neighbours but not the links between planes (random maps write no `#gate`);
    the turn file's own neighbour lists do. Without map files, those lists are the adjacency."""
    nb = gs.turn_neighbours()
    if not nb:
        return
    if gs.map is None:
        m = MapData()
        for l in gs.doc.body.child("lands").records("land"):
            m.terrain[l.key] = T.effective(l.get("terrain_cur"), l.get("terrain"))[0]
            m.names[l.key] = l.get("name")
        for a, bs in nb.items():
            for b in bs:
                m.neighbours.setdefault(a, set()).add(b)
                m.neighbours.setdefault(b, set()).add(a)
        gs.map = m
    for a, bs in nb.items():
        for b in bs:
            if gs.plane_of(a) != gs.plane_of(b):
                gs.map.add_link(a, b)


def load_orders(h2_path: Path) -> GameState:
    """Wrap a .2h in a GameState (no map)."""
    data = Path(h2_path).read_bytes()
    return GameState(doc=parse_document(data, parse_body), path=Path(h2_path))
