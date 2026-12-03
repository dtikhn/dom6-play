"""Context: the game state as the rules see it, derived once and cached.

`gs` is the turn file; `od` (optional) the order file as it will look after the
orders already given this turn (items moved, gold and gems deducted, units
queued). Commanders, treasury, research, lab items and units are read from
`od` when present; the map, province ownership and the nation list always
from `gs` (the .2h carries only own provinces and no map).

Facts read from parts of the file whose meaning is a hypothesis (the lab bit,
commander magic paths, the prophet and pretender flags) are returned as
`Fact`s so a rule that uses them inherits their evidence.
"""
from __future__ import annotations

from functools import cached_property

from ..fileformat.kingdom import GEM_PATHS
from ..model.game import GameState
from ..staticdata import terrain as T
from ..staticdata.loader import STATIC
from .evidence import CONFIRMED, HYPOTHESIS, UNKNOWN, Fact
from .knowledge.measured import field_evidence

PATH_KEYS = GEM_PATHS + ("holy",)
LAB_BIT_SOURCE = "province buildings bit 0x100 (E18)"
PATH_SOURCE = "commander block +154..+163 (E18)"


class Context:
    def __init__(self, gs: GameState, od: GameState | None = None, pending: list[dict] | None = None,
                 allow_unconfirmed: bool = False):
        self.gs = gs
        self.od = od
        self.st = od or gs
        self.pending = list(pending or [])
        self.allow_unconfirmed = allow_unconfirmed
        self._facts: dict[int, dict] = {}

    # ---- nation ---------------------------------------------------------
    @property
    def nation(self) -> int:
        return self.gs.nation

    @property
    def turn(self) -> int:
        return self.gs.turn

    @property
    def map(self):
        return self.gs.map

    @cached_property
    def era(self) -> int | None:
        try:
            return self.gs.game_info().get("era")
        except Exception:  # noqa: BLE001 - settings not parsed
            return None

    @cached_property
    def treasury(self) -> dict:
        return self.st.treasury()

    @property
    def gold(self) -> int:
        return self.treasury.get("gold", 0) or 0

    @property
    def gems_pool(self) -> dict:
        return self.treasury.get("gems", {}) or {}

    @cached_property
    def research(self) -> dict:
        return self.st.research()

    @cached_property
    def known_spells(self) -> set[int]:
        return {s["id"] for s in self.research.get("known_spells", [])}

    @cached_property
    def lab_items(self) -> set[int]:
        return {i["id"] for i in self.st.lab_items()}

    @cached_property
    def other_nations(self) -> set[int]:
        return {n["id"] for n in self.gs.nations() if n["id"] != self.nation}

    @cached_property
    def pacts(self) -> dict[int, int]:
        """nation -> our relation code with it while a pact holds (-13, then -3..-1 once war is declared; E22, E86)."""
        try:
            own = self.gs.relations().get("own") or []
        except Exception:  # noqa: BLE001 - no relations block
            return {}
        return {r["nation"]["id"]: r["code"] for r in own
                if r.get("nation") and r.get("code") is not None and -99 < r["code"] < 0}

    @cached_property
    def diplomacy_setting(self) -> str | None:
        """binding | non-binding | none (settings unk5, E85)."""
        try:
            return self.gs.game_info().get("diplomacy")
        except Exception:  # noqa: BLE001 - settings not parsed
            return None

    @cached_property
    def capital(self) -> int | None:
        return self.treasury.get("capital") or self.gs.treasury().get("capital")

    # ---- provinces ------------------------------------------------------
    @cached_property
    def provinces(self) -> dict[int, dict]:
        out = {p["id"]: dict(p) for p in self.gs.provinces()}     # copies: the turn file's views may be shared (frozen)
        if self.od is not None:         # province defence bought by a pending `order pd` (ulm60: the brief kept the old value)
            try:                        # straight from the land records: od.provinces() per order cost 0.4 s (foxgame T92)
                for l in self.od.doc.body.child("lands").records("land"):
                    d = l.get("defense")
                    if l.key in out and d is not None and out[l.key]["owner"]["id"] == self.gs.nation:
                        out[l.key]["defence"] = d
            except Exception:           # noqa: BLE001 - the order file's lands are a convenience here
                pass
        return out

    @cached_property
    def own_provinces(self) -> set[int]:
        return {pid for pid, p in self.provinces.items() if p["owner"]["id"] == self.nation}

    def province(self, pid: int) -> dict | None:
        return self.provinces.get(pid)

    def sees(self, pid: int | None) -> bool:
        """A province in sight this turn (E64: out of sight its record is blanked; the units there stay in the turn
        file, but the game does not show them)."""
        p = self.provinces.get(pid) if pid is not None and pid >= 0 else None
        return bool(p and p.get("visible", True))

    def foreign_visible(self, u: dict | None) -> bool:
        """Another nation's unit or commander a player sees: alive, on the map, in a province in sight. Rival
        pretenders are never listed as commanders (user 2026-11-29: the game shows a pretender's name and title,
        not where it is or its paths)."""
        return bool(u) and u.get("nation") != self.nation and not (u.get("hp") is not None and u["hp"] < 0)             and self.sees(u.get("location"))

    def province_exists(self, pid: int) -> bool:
        return pid in self.provinces

    def terrain_mask(self, pid: int) -> int:
        p = self.province(pid)
        if p is not None and p.get("terrain_mask") is not None:
            return p["terrain_mask"]
        return (self.map.terrain.get(pid, 0) if self.map else 0) or 0

    def terrain_known(self, pid: int) -> bool:
        """False for a province the player has never seen: its mask is the map file's, the land type (forest,
        swamp, waste, farm, highlands, mountains) is not known (E53)."""
        p = self.province(pid)
        return True if p is None else bool(p.get("terrain_known", True))

    def neighbours(self, pid: int) -> list[int]:
        if self.map is not None:
            return self.map.adjacent(pid)
        p = self.province(pid)
        return list((p or {}).get("neighbours") or [])

    def facts(self, pid: int) -> dict | None:
        """Everything the location rules need about one province, derived once."""
        if pid in self._facts:
            return self._facts[pid]
        p = self.province(pid)
        if p is None:
            return None
        mask = self.terrain_mask(pid)
        sea = T.is_sea(mask)
        f = {"id": pid, "name": p["name"], "owner": p["owner"]["id"], "own": p["owner"]["id"] == self.nation,
             "fort_type": p["fort_type"] or 0, "fort": bool(p["fort_type"]), "capital": pid == self.capital,
             "underwater": sea, "coastal": not sea and any(T.is_sea(self.terrain_mask(n)) for n in self.neighbours(pid)),
             "terrain_mask": mask, "terrain": T.kinds(mask, self.terrain_known(pid)), "temple": bool(p["temple"]),
             "lab": self.has_lab(pid), "unrest": p.get("unrest"), "dominion": p.get("dominion"),
             "resources": p.get("resources"), "site_ids": [s["id"] for s in p.get("sites") or []],
             "under_construction": p.get("under_construction") or 0, "poptype": p.get("population_type"),
             "population": p.get("population"), "fort_owner": p.get("fort_owner") if p["fort_type"] else None,
             "walls": p.get("wall_integrity") if p["fort_type"] else None}
        # a siege (brief, E29): the province belongs to the army outside, the fort to the one inside
        f["besieged"] = bool(f["fort"] and f["fort_owner"] == self.nation and not f["own"])
        f["besieging"] = bool(f["fort"] and f["own"] and f["fort_owner"] not in (None, self.nation))
        self._facts[pid] = f
        return f

    def has_lab(self, pid: int) -> Fact:
        p = self.province(pid)
        if p is None or "lab" not in p:
            return Fact(None, UNKNOWN, "lab flag not decoded")
        ev, src = field_evidence("lab_bit", HYPOTHESIS)
        return Fact(p["lab"], ev, src or LAB_BIT_SOURCE)

    # ---- commanders and units ------------------------------------------
    @cached_property
    def commanders(self) -> dict[int, dict]:
        return {c["cnr"]: c for c in self.st.commanders(own_only=True)}

    def commander(self, cnr) -> dict | None:
        return self.commanders.get(cnr)

    def location(self, cnr) -> int | None:
        c = self.commander(cnr)
        return c["unit"]["location"] if c and c["unit"] else None

    def unit_row(self, cnr) -> dict:
        c = self.commander(cnr)
        return (STATIC.units.get(c["unit"]["type"]["id"]) or {}) if c and c["unit"] else {}

    def magic(self, cnr) -> Fact:
        """Path levels from the commander record (random picks included), never below the unit's fixed paths."""
        c = self.commander(cnr)
        row = self.unit_row(cnr)
        fixed = {}
        for letter, p in zip("FAWESDNGBH", PATH_KEYS):
            try:
                v = int(row.get(letter) or 0)
            except ValueError:
                v = 0
            if v:
                fixed[p] = v
        decoded = dict((c or {}).get("magic") or {})
        if not decoded and "magic" not in (c or {}):
            return Fact(fixed, HYPOTHESIS, "unit data (fixed paths only)")
        merged = {p: max(decoded.get(p, 0), fixed.get(p, 0)) for p in set(decoded) | set(fixed)}
        ev, src = field_evidence("magic_paths", HYPOTHESIS)
        return Fact(merged, ev, src or PATH_SOURCE)

    def fixed_paths(self, cnr) -> dict:
        out = {}
        for letter, p in zip("FAWESDNGBH", PATH_KEYS):
            try:
                v = int(self.unit_row(cnr).get(letter) or 0)
            except ValueError:
                v = 0
            if v:
                out[p] = v
        return out

    def is_mage(self, cnr) -> Fact:
        if any(v for p, v in self.fixed_paths(cnr).items() if p != "holy"):
            return Fact(True, CONFIRMED, "unit data: fixed magic paths")
        m = self.magic(cnr)
        return Fact(any(v for p, v in m.value.items() if p != "holy"), m.evidence, m.source)

    def is_priest(self, cnr) -> Fact:
        """Sacred commander: priest level > 0 or the sacred flag (manual 6.3.0.24: temples need one)."""
        row = self.unit_row(cnr)
        if self.fixed_paths(cnr).get("holy") or (row.get("holy") not in (None, "", "0")):
            return Fact(True, CONFIRMED, "unit data: priest or sacred")
        m = self.magic(cnr)
        return Fact(bool(m.value.get("holy")), m.evidence, m.source)

    @property
    def bless_leadership(self) -> dict:
        """Leadership the nation's bless gives its sacred commanders (commander_info.bless_leadership)."""
        if getattr(self, "_bless_ldr", None) is None:
            from ..model import commander_info as CI
            try:
                d = self.gs.god_designs().get(self.nation) or {}
                self._bless_ldr = CI.bless_leadership(d.get("bless_ids"), d.get("state") == "awake")
            except Exception:  # noqa: BLE001 - a file without the god's design: no bonus known
                self._bless_ldr = {"troops": 0, "magic": 0, "undead": 0}
        return self._bless_ldr

    def is_prophet(self, cnr) -> Fact:
        c = self.commander(cnr)
        ev, src = field_evidence("prophet_bit", HYPOTHESIS)
        return Fact(bool(c and c["unit"] and c["unit"].get("prophet")), ev, src or "unit status +15 bit 0x02 (E18)")

    def is_pretender(self, cnr) -> Fact:
        c = self.commander(cnr)
        ev, src = field_evidence("pretender_bit", HYPOTHESIS)
        return Fact(bool(c and c["unit"] and c["unit"].get("pretender")), ev, src or "unit status +21 bit 0x04 (E18)")

    def is_mason(self, cnr) -> bool:
        try:
            return int(self.unit_row(cnr).get("mason") or 0) > 0
        except ValueError:
            return False

    def order_code(self, cnr) -> int | None:
        c = self.commander(cnr)
        return c["order"]["code"] if c else None

    @cached_property
    def own_units(self) -> dict[int, dict]:
        return {u["id"]: u for u in self.st.units() if u["nation"] == self.nation}
