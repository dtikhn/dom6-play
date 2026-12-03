"""Apply ledger orders to the game-written .2h by editing the parsed tree.

The .2h parses completely at version 638 (lands, own kingdom, nation block,
units, commanders, diplomacy, tail), so every order becomes field edits on
Records; serialization recomputes the checksum. Only order fields are
touched; treasury and gem pools are mirrored the way the GUI mirrors them
(the host recomputes them from its own state anyway).
"""
from __future__ import annotations

import random
import zlib
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from ..binio.cursor import to_stored
from ..binio.tree import Field as TField, Record, STATUS_CONFIRMED
from ..fileformat.commander import ITEM_SLOTS, MAX_SQUADS
from ..fileformat.diplomacy import (KIND_GEMS_BASE, KIND_GOLD, KIND_ITEM, KIND_MESSAGE, KIND_NAP, KIND_NAP_ACCEPT,
                                    KIND_NAP_DECLINE, KIND_WAR)
from ..fileformat.document import parse_document
from ..fileformat.kingdom import GEM_PATHS, MERC_SLOTS
from ..fileformat.nation import QUEUE_SLOTS, SCHOOLS
from ..fileformat.parsers import parse_body
from ..fileformat.unit import FLAG_CONSERVATIVE_GEMS
from ..model.commander_info import display_name
from ..model.game import GameState
from ..staticdata import terrain as T
from ..staticdata.loader import STATIC
from ..constraints.knowledge import recruitment
from ..constraints.knowledge import spells as kspells
from ..constraints.knowledge.prices import (PriceQuote, building_price, empower_gems, forge_discount, forge_gems, fort_price, pd_cost,
                                            recruit_price, ritual_gems)
from .types import COMMANDER_ORDERS, FORMATIONS, OWN_STANCES, SCRIPT_ACTIONS, SLOTS_BY_ITEM_TYPE, SQUAD_STANCES, TARGETS

RITUAL_CODES = (9, 60)
FORGE_CODE = 11
EMPOWER_CODE = 5
PATH_FIELD_LETTERS = "FAWESDNGB"     # commander record path_<letter>, in GEM_PATHS order


class ApplyError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass
class Patch:
    kind: str
    target: str
    changes: dict = field(default_factory=dict)


class Editor:
    """Edits one parsed .2h."""

    def __init__(self, h2: bytes, gs: GameState):
        self.od = GameState(doc=parse_document(h2, parse_body), path=Path("<2h>"))
        self.gs = gs
        self.patches: list[Patch] = []
        self.warnings: list[dict] = []

    # ---- helpers ---------------------------------------------------------
    def _set(self, rec: Record, name: str, value, patch: Patch) -> None:
        f = rec.child(name)
        if not isinstance(f, TField):
            raise ApplyError("NOT_A_FIELD", name)
        if f.value != value:
            patch.changes[name] = [f.value, value]
            f.value = value

    def _cmdr(self, cnr: int) -> Record:
        c = self.od.commander_record(cnr)
        if c is None:
            raise ApplyError("BLOCK_NOT_FOUND", f"commander {cnr} is not in the .2h")
        return c

    def _unit(self, unr: int) -> Record:
        u = self.od.unit_record(unr)
        if u is None:
            raise ApplyError("UNIT_NOT_FOUND", f"unit {unr} is not in the .2h")
        return u

    def _kingdom(self) -> Record:
        k = self.od.own_kingdom()
        if k is None:
            raise ApplyError("NO_KINGDOM", "own nation record not parsed in the .2h")
        return k

    def _land(self, pid: int) -> Record:
        l = self.od.province_record(pid)
        if l is None:
            raise ApplyError("NO_SUCH_PROVINCE", f"province {pid} is not in the .2h (not yours?)")
        return l

    def _patch(self, kind: str, target: str) -> Patch:
        p = Patch(kind, target)
        self.patches.append(p)
        return p

    def _forge_discount(self, c: Record) -> int:
        """Forge bonus of the commander record `c`: its unit type plus the items in its slots."""
        try:
            utype = self.od.doc.body.child("units").record("unit", c.get("unit_id")).get("type")
        except KeyError:
            utype = None
        items = [c.get(f"item_{slot}") for slot in ITEM_SLOTS]
        return forge_discount(utype, [i for i in items if i and i > 0])[0]

    def _pool_add(self, path: str, delta: int, patch: Patch) -> None:
        g = self._kingdom().child("gems")
        self._set(g, path, g.get(path) + delta, patch)

    def _gold_add(self, delta: int, patch: Patch) -> None:
        k = self._kingdom()
        self._set(k, "gold", k.get("gold") + delta, patch)

    @staticmethod
    def spell_path(spell: int) -> str | None:
        return kspells.primary_gem_path(spell)

    @staticmethod
    def spell_cost(spell: int) -> int:
        return ritual_gems(spell).amount or 0

    @staticmethod
    def item_path(item: int) -> str | None:
        main, _ = forge_gems(item)
        return main.currency if main.known and main.currency in GEM_PATHS else None

    @staticmethod
    def item_cost(item: int) -> int:
        """Forge cost in gems of the main path (inspector formula, see knowledge.prices.forge_gems)."""
        main, _ = forge_gems(item)
        return main.amount or 0

    def _release(self, c: Record, patch: Patch) -> None:
        """Refund what the current order reserved (ritual gems, forge gems, building gold). A building order the
        turn file already carries was paid for in an earlier month: replacing it refunds nothing (E31: the host
        flagged the 1000 gold our refund of a fort begun earlier put back as unexplained wealth)."""
        order = c.get("order")
        if order in (18, 19, 20) and self._carried_over(c):
            if order == 20:
                self._set_construction(c, None, patch)
        elif order in (18, 19):   # build_lab, build_temple
            q = building_price(self.gs.nation, "lab" if order == 18 else "temple", self._province_view(c))
            if q.known and q.amount:
                self._gold_add(q.amount, patch)
        elif order == 20:       # build_fort
            q = self._fort_quote(c)
            if q.known and q.amount:
                self._gold_add(q.amount, patch)
            self._set_construction(c, None, patch)
        elif order == EMPOWER_CODE and 0 <= c.get("parameter") < len(GEM_PATHS):
            # the file stores no cost: it is the price of the next level of the path in `parameter`
            path = GEM_PATHS[c.get("parameter")]
            self._pool_add(path, empower_gems(self._path_level(c, path), path).amount, patch)
        if order in RITUAL_CODES and c.get("param2"):
            p = self.spell_path(c.get("parameter"))
            if p:
                self._pool_add(p, c.get("param2"), patch)
        elif order == FORGE_CODE and c.get("param2"):
            main, sec = forge_gems(c.get("parameter"), self._forge_discount(c), self.gs.nation)   # the second path as charged
            if main.known and main.currency in GEM_PATHS:
                self._pool_add(main.currency, c.get("param2"), patch)
            if sec is not None and sec.known and sec.amount:
                self._pool_add(sec.currency, sec.amount, patch)

    def _carried_over(self, c: Record) -> bool:
        """The commander's current order is the one the turn file gave it (it persists from an earlier month)."""
        base = self.gs.commander_record(c.key)
        return base is not None and base.get("order") == c.get("order")

    def _path_level(self, c: Record, path: str) -> int:
        """The commander's own level in a gem path: the record's path byte, never below the unit type's fixed
        level (as `Context.magic`)."""
        letter = PATH_FIELD_LETTERS[GEM_PATHS.index(path)]
        try:
            u = self.od.doc.body.child("units").record("unit", c.get("unit_id"))
            fixed = int((STATIC.units.get(u.get("type")) or {}).get(letter) or 0)
        except (KeyError, ValueError):
            fixed = 0
        return max(c.get(f"path_{letter}") or 0, fixed)

    def _province_view(self, c: Record) -> dict | None:
        """Terrain of the commander's province (for nation price variants)."""
        try:
            u = self.od.doc.body.child("units").record("unit", c.get("unit_id"))
            l = self.gs.province_record(u.get("location")) or self._land(u.get("location"))
        except (KeyError, ApplyError):
            return None
        return {"id": u.get("location"), "terrain_mask": T.effective(l.get("terrain_cur"), l.get("terrain"))[0]}

    def _fort_quote(self, c: Record) -> PriceQuote:
        """Fort price for the province the commander stands in (unknown when nothing is known)."""
        from ..constraints.knowledge.forts import is_mason
        try:
            u = self.od.doc.body.child("units").record("unit", c.get("unit_id"))
            l = self._land(u.get("location"))
            existing = (l.get("buildings") or 0) >> 24
        except (KeyError, ApplyError):
            return PriceQuote(None, "gold", "unknown", "", "commander's province not in the order file")
        return fort_price(self.gs.nation, existing, era=self.gs.game_info().get("era"), mason=is_mason(STATIC.units.get(u.get("type"))))

    def _set_construction(self, c: Record, fort_type: int | None, patch: Patch) -> None:
        """The GUI marks the province's `under_construction` with the fort type when a fort is ordered
        (t21_41 -> t21_42: 0 -> 1); a fort order without it aborts hosting ("kdv: bad f", RE_LOG E19).
        None restores the turn file's value (the order was replaced)."""
        try:
            u = self.od.doc.body.child("units").record("unit", c.get("unit_id"))
            l = self._land(u.get("location"))
        except (KeyError, ApplyError):
            return
        if fort_type is None:
            base = self.gs.province_record(u.get("location"))
            fort_type = (base.get("under_construction") or 0) if base is not None else 0
        self._set(l, "under_construction", fort_type, patch)

    def _next_fort(self, c: Record) -> int:
        """The fort type the commander's province gets next (the GUI writes the target type)."""
        from ..constraints.knowledge.forts import is_mason, next_fort
        try:
            u = self.od.doc.body.child("units").record("unit", c.get("unit_id"))
            existing = (self._land(u.get("location")).get("buildings") or 0) >> 24
            nxt = next_fort(self.gs.nation, existing, self.gs.game_info().get("era"), is_mason(STATIC.units.get(u.get("type"))))
        except (KeyError, ApplyError):
            return 1
        return nxt.value or 1

    def _charge(self, q: PriceQuote, what: str, patch: Patch) -> None:
        """Deduct a gold quote the way the GUI does, or say why the treasury is not mirrored."""
        if not q.known:
            self.warnings.append({"code": "COST_UNKNOWN", "evidence": q.evidence,
                                  "message": f"{what}: gold cost not mirrored in the treasury ({q.note or 'price unknown'}); "
                                             "the host charges it and may log a cheat warning"})
            return
        gold = self._kingdom().get("gold")
        if gold < q.amount:
            raise ApplyError("NOT_ENOUGH_GOLD", f"{what} costs {q.amount} gold, treasury has {gold}")
        self._gold_add(-q.amount, patch)
        if not q.confirmed:
            self.warnings.append({"code": "COST_DEFAULT", "evidence": q.evidence,
                                  "message": f"{what}: {q.amount} gold deducted ({q.source}; {q.note or 'not confirmed for this nation'})"})

    def _set_order(self, c: Record, code: int, params: tuple[int, int, int, int, int], patch: Patch) -> None:
        self._release(c, patch)
        self._set(c, "order", code, patch)
        for name, v in zip(("parameter", "param2", "param3", "param4", "param5"), params):
            self._set(c, name, v, patch)

    # ---- commander orders ------------------------------------------------
    def commander_order(self, o: dict) -> None:
        kind = COMMANDER_ORDERS[o["kind"]]
        c = self._cmdr(o["cnr"])
        patch = self._patch(o["kind"], f"commander {o['cnr']} {display_name(c.get('name'))}")
        if kind.kind == "defend":
            # the GUI only resets the order byte (parameters stay as they were)
            self._release(c, patch)
            self._set(c, "order", 0, patch)
        elif kind.kind in ("move", "sneak"):
            # a destination further off: parameter = this month's stop, param2 = the destination; the host picks
            # every later stop itself (E40). The flag is 1 only for start -> stop -> end, province by province
            # (GUI van3 t07_03 has 1, ea_diff_game t24 has 0 on longer ways)
            via = o.get("via")
            if via and via != o["province"]:
                from ..constraints.knowledge.routes import waypoint_flag
                try:
                    here = self.od.doc.body.child("units").record("unit", c.get("unit_id")).get("location")
                except KeyError:
                    here = None
                flag = waypoint_flag(self.gs.map, here, via, o["province"])
                self._set_order(c, kind.code, (via, o["province"], flag, 0, 0), patch)
            else:
                self._set_order(c, kind.code, (o["province"], 0, 0, 0, 0), patch)
        elif kind.kind == "build_fort":
            ft = o.get("fort_type")
            if ft is None:
                ft = self._next_fort(c)
            q = self._fort_quote(c)            # priced on the province before this order
            again = c.get("order") == 20 and self._carried_over(c)     # the same build, already paid: nothing to charge
            self._set_order(c, 20, (ft, 0, 0, 0, 0), patch)
            self._set_construction(c, ft, patch)
            if not again:
                self._charge(q, "build_fort", patch)
        elif kind.kind in ("build_temple", "build_lab"):
            q = building_price(self.gs.nation, "temple" if kind.kind == "build_temple" else "lab", self._province_view(c))
            again = c.get("order") == kind.code and self._carried_over(c)
            self._set_order(c, kind.code, (0, 0, 0, 0, 0), patch)
            if not again:
                self._charge(q, kind.kind, patch)
        elif kind.kind in ("cast_ritual", "monthly_ritual"):
            spell = o["spell"]
            q = ritual_gems(spell, o.get("gems"))
            gems = q.amount or 0
            prov = o.get("province") or 0
            if kspells.acts_here(spell):
                # an unranged ritual acting on a province names the caster's own (E77: with 0 the host ran Gold of
                # the Korrigan on "lnr 0" and nothing happened)
                try:
                    prov = self.od.doc.body.child("units").record("unit", c.get("unit_id")).get("location") or prov
                except KeyError:
                    pass
            self._set_order(c, kind.code, (spell, gems, prov, -1, -1), patch)
            if q.currency in GEM_PATHS and gems:
                self._pool_add(q.currency, -gems, patch)
        elif kind.kind == "empower":
            path = o["path"]
            if path not in GEM_PATHS:
                raise ApplyError("EMPOWER_BAD_PATH", f"empower takes one of {', '.join(GEM_PATHS)}, not {path!r}")
            q = empower_gems(self._path_level(c, path), path)
            # the order it replaces is refunded first (an error aborts the whole apply, so the order of edits is free)
            self._set_order(c, EMPOWER_CODE, (GEM_PATHS.index(path), 0, 0, 0, 0), patch)
            pool = self._kingdom().child("gems").get(path)
            if pool < q.amount:
                raise ApplyError("NOT_ENOUGH_GEMS", f"empowering {path} costs {q.amount}, the lab has {pool}")
            self._pool_add(path, -q.amount, patch)
        elif kind.kind == "auto_search":
            # the host's own files carry the province being searched as the parameter (42 of 43 seen: where it stands)
            try:
                here = self.od.doc.body.child("units").record("unit", c.get("unit_id")).get("location")
            except KeyError:
                here = 0
            self._set_order(c, kind.code, (max(here, 0), 0, 0, 0, 0), patch)
        elif kind.kind == "forge":
            item = o["item"]
            main, sec = forge_gems(item, self._forge_discount(c), self.gs.nation)
            cost = o.get("gems") if o.get("gems") is not None else (main.amount or 0)
            self._set_order(c, 11, (item, cost, 0, 0, 0), patch)
            if main.known and main.currency in GEM_PATHS and cost:
                self._pool_add(main.currency, -cost, patch)
            if sec is not None and sec.known and sec.amount:
                self._pool_add(sec.currency, -sec.amount, patch)
        else:
            self._set_order(c, kind.code, (0, 0, 0, 0, 0), patch)

    # ---- battle plan -----------------------------------------------------
    def script(self, o: dict) -> None:
        c = self._cmdr(o["cnr"])
        patch = self._patch("script", f"commander {o['cnr']} {display_name(c.get('name'))}")
        if o.get("slots") is not None:     # without slots (only --default/--target) the script stays as it is
            slots = list(o["slots"])[:5]
            slots += ["none"] * (5 - len(slots))
            for i, s in enumerate(slots):
                v = SCRIPT_ACTIONS[s] if isinstance(s, str) else int(s)
                self._set(c, f"script{i}", v, patch)
        if o.get("own_order") is not None:
            v = o["own_order"]
            self._set(c, "own_stance", OWN_STANCES[v] if isinstance(v, str) else int(v), patch)
        if o.get("own_target") is not None:
            v = o["own_target"]
            self._set(c, "own_target", TARGETS[v] if isinstance(v, str) else int(v), patch)

    def squad(self, o: dict) -> None:
        c = self._cmdr(o["cnr"])
        i = int(o["squad"])
        if not 0 <= i < MAX_SQUADS or c.get(f"squad{i}") == -1:
            raise ApplyError("NO_SUCH_SQUAD", f"commander {o['cnr']} has no squad {i}")
        patch = self._patch("squad", f"commander {o['cnr']} squad {i}")
        if o.get("formation") is not None:
            v = o["formation"]
            self._set(c, f"formation{i}", FORMATIONS[v] if isinstance(v, str) else int(v), patch)
        if o.get("x") is not None:
            self._set(c, f"place_x{i}", int(o["x"]), patch)
        if o.get("y") is not None:
            self._set(c, f"place_y{i}", int(o["y"]), patch)
        if o.get("order") is not None:
            v = o["order"]
            self._set(c, f"stance{i}", SQUAD_STANCES[v] if isinstance(v, str) else int(v), patch)
        if o.get("target") is not None:
            v = o["target"]
            self._set(c, f"target{i}", TARGETS[v] if isinstance(v, str) else int(v), patch)

    def placement(self, o: dict) -> None:
        c = self._cmdr(o["cnr"])
        patch = self._patch("placement", f"commander {o['cnr']} {display_name(c.get('name'))}")
        self._set(c, "own_x", int(o["x"]), patch)
        self._set(c, "own_y", int(o["y"]), patch)

    def gems(self, o: dict) -> None:
        c = self._cmdr(o["cnr"])
        path = o["path"]
        idx = GEM_PATHS.index(path)
        amount = int(o["amount"])
        patch = self._patch("gems", f"commander {o['cnr']} {display_name(c.get('name'))}")
        have = c.get(f"gem{idx}")
        pool = self._kingdom().child("gems").get(path)
        if amount > 0 and pool < amount:
            raise ApplyError("NOT_ENOUGH_GEMS", f"only {pool} {path} gems in the lab")
        if amount < 0 and have < -amount:
            raise ApplyError("NOT_ENOUGH_GEMS", f"commander carries only {have} {path} gems")
        self._set(c, f"gem{idx}", have + amount, patch)
        self._pool_add(path, -amount, patch)

    def give_gems(self, o: dict) -> None:
        """Carried gems from one commander to another (the GUI's commander-to-commander pass,
        t21_30 -> t21_31: only the two commanders' gem bytes change, the pool does not)."""
        c, d = self._cmdr(o["cnr"]), self._cmdr(o["to"])
        path, amount = o["path"], int(o["amount"])
        idx = GEM_PATHS.index(path)
        have = c.get(f"gem{idx}")
        if amount <= 0 or have < amount:
            raise ApplyError("NOT_ENOUGH_GEMS", f"commander {o['cnr']} carries only {have} {path} gems")
        patch = self._patch("give_gems", f"commander {o['cnr']} -> {o['to']}")
        self._set(c, f"gem{idx}", have - amount, patch)
        self._set(d, f"gem{idx}", d.get(f"gem{idx}") + amount, patch)

    def conservative_gems(self, o: dict) -> None:
        c = self._cmdr(o["cnr"])
        u = self._unit(c.get("unit_id"))
        patch = self._patch("conservative_gems", f"commander {o['cnr']} {display_name(c.get('name'))}")
        flags = u.get("flags")
        on = bool(o.get("on", True))
        self._set(u, "flags", (flags | FLAG_CONSERVATIVE_GEMS) if on else (flags & ~FLAG_CONSERVATIVE_GEMS), patch)

    def change_shape(self, o: dict) -> None:
        """The other shape of a shapechanger, written as the unit's monster number (E52: the host accepted it for a
        Linnormr pretender and a Sorgina, rescaled the hit points and printed no cheat line). The target is the
        other shape of the unit as the turn file has it, so the order means the same however often it is applied."""
        c = self._cmdr(o["cnr"])
        u = self._unit(c.get("unit_id"))
        base = self.gs.unit_record(c.get("unit_id"))
        now = (base or u).get("type")
        try:
            other = int(float((STATIC.units.get(now) or {}).get("shapechange") or 0))
        except ValueError:
            other = 0
        if other <= 0 or other not in STATIC.units:
            raise ApplyError("SHAPE_NO_OTHER", f"commander {o['cnr']} ({STATIC.unit_name(now)}) has no other shape to change to")
        patch = self._patch("change_shape", f"commander {o['cnr']} {display_name(c.get('name'))}: {STATIC.unit_name(now)} -> {STATIC.unit_name(other)}")
        self._set(u, "type", other, patch)

    # ---- items -----------------------------------------------------------
    def _lab_slot_of(self, item: int) -> TField:
        for f in self._kingdom().child("lab_items").children:
            if f.name != "count" and f.value == item:
                return f
        raise ApplyError("ITEM_NOT_IN_LAB", f"item {item} ({STATIC.item_name(item)}) is not in the lab")

    def _free_lab_slot(self) -> TField:
        for f in self._kingdom().child("lab_items").children:
            if f.name != "count" and f.value in (-1, 0):
                return f
        raise ApplyError("LAB_FULL", "no free lab item slot")

    def _free_cmdr_slot(self, c: Record, item: int, explicit: str | None) -> str:
        if explicit:
            if explicit not in ITEM_SLOTS:
                raise ApplyError("BAD_SLOT", f"unknown slot {explicit}; one of {sorted(ITEM_SLOTS)}")
            return explicit
        r = STATIC.items.get(item)
        cands = SLOTS_BY_ITEM_TYPE.get(r["type"] if r else "misc", ("misc1", "misc2", "misc3"))
        for s in cands:
            if c.get(f"item_{s}") in (0, -1):
                return s
        raise ApplyError("NO_FREE_SLOT", f"no free {cands} slot on commander {c.key}")

    def equip(self, o: dict) -> None:
        c = self._cmdr(o["cnr"])
        item = int(o["item"])
        lab = self._lab_slot_of(item)
        slot = self._free_cmdr_slot(c, item, o.get("slot"))
        patch = self._patch("equip", f"commander {o['cnr']} {display_name(c.get('name'))}")
        patch.changes[f"lab_slot_{lab.name}"] = [lab.value, 0]
        lab.value = 0
        self._set(c, f"item_{slot}", item, patch)

    def unequip(self, o: dict) -> None:
        c = self._cmdr(o["cnr"])
        slot = o["slot"]
        item = c.get(f"item_{slot}")
        if item in (0, -1, None):
            raise ApplyError("SLOT_EMPTY", f"commander {o['cnr']} has nothing in {slot}")
        lab = self._free_lab_slot()
        item = abs(item)                    # a negative id is the item, equipped but not working (E29)
        patch = self._patch("unequip", f"commander {o['cnr']} {display_name(c.get('name'))}")
        self._set(c, f"item_{slot}", 0, patch)
        patch.changes[f"lab_slot_{lab.name}"] = [lab.value, item]
        lab.value = item

    def give_item(self, o: dict) -> None:
        c = self._cmdr(o["cnr"])
        d = self._cmdr(o["to"])
        slot = o["slot"]
        item = c.get(f"item_{slot}")
        if item in (0, -1, None):
            raise ApplyError("SLOT_EMPTY", f"commander {o['cnr']} has nothing in {slot}")
        item = abs(item)                    # a negative id is the item, equipped but not working (E29)
        dslot = self._free_cmdr_slot(d, item, o.get("to_slot"))
        patch = self._patch("give_item", f"commander {o['cnr']} -> {o['to']}")
        self._set(c, f"item_{slot}", 0, patch)
        self._set(d, f"item_{dslot}", item, patch)

    # ---- squads ----------------------------------------------------------
    def _used_squad_ids(self) -> set[int]:
        ids = set()
        for c in self.od.doc.body.child("commanders").records("commander"):
            for i in range(MAX_SQUADS):
                ids.add(c.get(f"squad{i}"))
        for u in self.od.doc.body.child("units").records("unit"):
            ids.add(u.get("squad"))
        return ids

    def _new_squad(self, c: Record, patch: Patch, units: list[int] | None = None) -> int:
        """A fresh squad id in the GUI's range. Seeded from the turn, the commander and the units, so every
        `dom write` of the same ledger gives the same ids (cc35: ids changed on each write)."""
        used = self._used_squad_ids()
        key = f"{self.gs.turn}:{c.key}:{','.join(map(str, sorted(units or [])))}"
        rng = random.Random(zlib.crc32(key.encode()))
        for _ in range(1000):
            sid = rng.randint(0x130000, 0x13FFFF)
            if sid not in used:
                break
        else:
            raise ApplyError("NO_SQUAD_ID", "could not allocate a squad id")
        for i in range(MAX_SQUADS):
            if c.get(f"squad{i}") == -1:
                self._set(c, f"squad{i}", sid, patch)
                # the game shows a new squad as <set order>, whatever the slot held before (user, game screen
                # 2026-11-14); the CLI gives it attack, no target, box, the middle of the setup box
                for f, v in ((f"stance{i}", SQUAD_STANCES["attack"]), (f"target{i}", TARGETS["none"]),
                             (f"formation{i}", FORMATIONS["box"]), (f"place_x{i}", 0), (f"place_y{i}", 0)):
                    if c.get(f) != v:
                        self._set(c, f, v, patch)
                return sid
        raise ApplyError("TOO_MANY_SQUADS", f"commander {c.key} already has {MAX_SQUADS} squads (pending orders "
                         "included): join an existing squad with --squad N, or merge two squads first")

    def _drop_empty_squads(self, patch: Patch) -> None:
        used = set(self.od.squad_units())
        for c in self.od.doc.body.child("commanders").records("commander"):
            for i in range(MAX_SQUADS):
                sid = c.get(f"squad{i}")
                if sid != -1 and sid not in used:
                    self._set(c, f"squad{i}", -1, patch)

    def _move_units(self, units: list[int], sid: int, patch: Patch) -> None:
        for unr in units:
            u = self._unit(unr)
            self._set(u, "squad", sid, patch)

    def _squad_mindless(self, sid: int, exclude=()) -> bool | None:
        """True: the squad's units are mindless, False: they are not, None: it has no units (mounts aside)."""
        from ..model import commander_info as CI
        kinds = [CI.is_mindless(self._unit(u).get("type")) for u in self.od.squad_units().get(sid, [])
                 if u not in exclude and not CI.is_mount(self._unit(u))]
        if not kinds:
            return None
        return sum(kinds) * 2 >= len(kinds)

    def transfer(self, o: dict) -> None:
        """Units join a squad of the receiving commander. The game keeps mindless units (morale 50: manikins,
        longdead, soulless, vine men) and all others in separate squads and silently leaves out the ones that do
        not fit (asph1 T23, T26: Carrion Furies and Sagittarian Carcasses sent into manikin squads stood unled the
        next turn; rule from the game's interface, user 2026-11-15). So the units that do not match the squad go
        to another squad of the same commander: one of their kind if it has one, else a new one."""
        from ..model import commander_info as CI
        d = self._cmdr(o["to"])
        patch = self._patch("transfer", f"units -> commander {o['to']} {display_name(d.get('name'))}")
        units = [int(x) for x in o["units"]]
        if o.get("by_type"):
            units = self._by_type(d, units, patch, o["to"])
            if not units:
                self._drop_empty_squads(patch)
                return
        kind = {u: CI.is_mindless(self._unit(u).get("type")) for u in units if not CI.is_mount(self._unit(u))}
        sid = d.get(f"squad{int(o['squad'])}") if o.get("squad") is not None else -1
        main_kind = self._squad_mindless(sid, exclude=units) if sid != -1 else None
        if main_kind is None:                   # a new or empty squad takes the kind most of the units have
            main_kind = sum(kind.values()) * 2 >= len(kind) if kind else True
        main = [u for u in units if kind.get(u, main_kind) == main_kind]
        other = [u for u in units if kind.get(u, main_kind) != main_kind]
        if sid == -1:
            self._drop_empty_squads(patch)      # a squad emptied earlier frees its slot
            sid = self._new_squad(d, patch, main)
        self._move_units(main, sid, patch)
        if other:
            slots = [d.get(f"squad{i}") for i in range(MAX_SQUADS)]
            sid2 = next((s for s in slots if s not in (-1, sid) and self._squad_mindless(s, exclude=units) == (not main_kind)), None)
            made = sid2 is None
            if made:
                sid2 = self._new_squad(d, patch, other)
            self._move_units(other, sid2, patch)
            names = Counter(STATIC.unit_name(self._unit(u).get("type")) or "unit" for u in other)
            idx = next(i for i in range(MAX_SQUADS) if d.get(f"squad{i}") == sid2)
            self.warnings.append({
                "code": "SQUAD_MINDLESS_SPLIT", "evidence": "confirmed",
                "message": f"commander {o['to']}: mindless units and other units cannot share a squad (the game leaves "
                           f"the misfits unled). {', '.join(f'{n} x {k}' for k, n in names.items())} "
                           f"({'not mindless' if main_kind else 'mindless'}) went to squad {idx}"
                           f"{' (new)' if made else ''} instead of the {'mindless' if main_kind else 'other'} squad",
                "hint": f"`dom order squad {o['to']} {idx} ...` sets that squad's orders and position"})
        self._drop_empty_squads(patch)

    def _by_type(self, d: Record, units: list[int], patch: Patch, to: int) -> list[int]:
        """`transfer --unled`: each unit type goes to a squad of its own (hellenika_test T3: Noble Warriors and Slingers
        shared one squad): a squad of the commander that holds only that type, else a new squad while the commander
        leads no more squads than its base leadership allows without a morale penalty (manual p59). Returns the units
        left for the plain transfer."""
        from ..model import commander_info as CI
        cu = self.od.unit_record(d.get("unit_id")) if d.get("unit_id") is not None else None
        sm = CI.squad_morale(cu.get("type") if cu is not None else None)
        free_max = sm["squads_without_penalty"] if sm else 1
        groups: dict[int, list[int]] = {}
        for u in units:
            groups.setdefault(self._unit(u).get("type"), []).append(u)
        left, placed = [], []
        members = self.od.squad_units()
        for tid, us in sorted(groups.items(), key=lambda kv: -len(kv[1])):
            slots = [(i, d.get(f"squad{i}")) for i in range(MAX_SQUADS)]
            same = next((i for i, sid in slots if sid != -1 and (ts := {self._unit(x).get("type") for x in members.get(sid, [])
                                                                        if not CI.is_mount(self._unit(x))}) == {tid}), None)
            if same is None and any(sid == -1 for _, sid in slots) and sum(1 for _, sid in slots if sid != -1) < free_max:
                self._drop_empty_squads(patch)
                sid = self._new_squad(d, patch, us)
                same = next(i for i in range(MAX_SQUADS) if d.get(f"squad{i}") == sid)
                made = True
            else:
                made = False
            if same is None:
                left += us
                continue
            self._move_units(us, d.get(f"squad{same}"), patch)
            members = self.od.squad_units()
            placed.append(f"{STATIC.unit_name(tid) or tid} x {len(us)} -> squad {same}{' (new)' if made else ''}")
        if placed:
            self.warnings.append({"code": "SQUADS_BY_TYPE", "evidence": "policy",
                                  "message": f"commander {to}: one squad per unit type: " + "; ".join(placed)
                                             + (f"; {len(left)} more join the existing squads (a new squad would "
                                                f"cost morale: base leadership leads {free_max} without penalty)" if left else ""),
                                  "hint": f"`dom order squad {to} <index> ...` sets each squad's orders and position"})
        return left

    def split(self, o: dict) -> None:
        c = self._cmdr(o["cnr"])
        patch = self._patch("split", f"commander {o['cnr']} {display_name(c.get('name'))}")
        self._drop_empty_squads(patch)
        sid = self._new_squad(c, patch, [int(x) for x in o["units"]])
        self._move_units([int(x) for x in o["units"]], sid, patch)
        self._drop_empty_squads(patch)

    def merge(self, o: dict) -> None:
        c = self._cmdr(o["cnr"])
        src = c.get(f"squad{int(o['squad'])}")
        dst = c.get(f"squad{int(o['into'])}")
        if src == -1 or dst == -1:
            raise ApplyError("NO_SUCH_SQUAD", f"commander {o['cnr']}: squads {o['squad']} / {o['into']} not both present")
        patch = self._patch("merge", f"commander {o['cnr']} squad {o['squad']} -> {o['into']}")
        self._move_units(self.od.squad_units().get(src, []), dst, patch)
        self._drop_empty_squads(patch)

    def garrison(self, o: dict) -> None:
        patch = self._patch("garrison", "units")
        self._move_units([int(x) for x in o["units"]], -1, patch)
        self._drop_empty_squads(patch)

    # ---- provinces -------------------------------------------------------
    @staticmethod
    def _list_set(rec: Record, values: list[int], codec: str = "u16") -> None:
        rec.children = [TField(offset=-1, name=str(i), codec=codec, value=v, status=STATUS_CONFIRMED) for i, v in enumerate(values)]

    def _known_cost(self, unit: int) -> int | None:
        """The price written into the queue: what the GUI wrote before, else the formula (knowledge.prices)."""
        return recruit_price(unit, self.gs.nation, (self.od, self.gs)).amount

    def recruit(self, o: dict) -> None:
        l = self._land(o["province"])
        unit = int(o["unit"])
        count = int(o.get("count", 1))
        is_cmdr = recruitment.is_commander(self.gs.nation, unit)
        patch = self._patch("recruit", f"province {o['province']}")
        cost = self._known_cost(unit)
        if cost is None:
            cost = 0
            self.warnings.append({"code": "COST_UNKNOWN", "message": f"gold cost of unit {unit} unknown; 0 written, the host computes the real cost"})
        ids_name, cost_name, cnt = ("commanders_recruiting", "commander_goldcosts", "comrec_count") if is_cmdr else \
            ("units_recruiting", "troop_goldcosts", "unitrec_count")
        ids = list(l.child(ids_name).fields().values()) + [unit] * count
        costs = list(l.child(cost_name).fields().values()) + [cost] * count
        self._list_set(l.child(ids_name), ids)
        self._list_set(l.child(cost_name), costs)
        self._set(l, cnt, len(ids), patch)
        patch.changes[ids_name] = ids
        self._gold_add(-cost * count, patch)

    def unrecruit(self, o: dict) -> None:
        l = self._land(o["province"])
        unit = int(o["unit"])
        count = int(o.get("count", 1))
        patch = self._patch("unrecruit", f"province {o['province']}")
        for ids_name, cost_name, cnt in (("commanders_recruiting", "commander_goldcosts", "comrec_count"),
                                         ("units_recruiting", "troop_goldcosts", "unitrec_count")):
            ids = list(l.child(ids_name).fields().values())
            costs = list(l.child(cost_name).fields().values())
            removed = 0
            while count > removed and unit in ids:
                i = len(ids) - 1 - ids[::-1].index(unit)
                self._gold_add(costs[i], patch)
                del ids[i], costs[i]
                removed += 1
            if removed:
                self._list_set(l.child(ids_name), ids)
                self._list_set(l.child(cost_name), costs)
                self._set(l, cnt, len(ids), patch)
                patch.changes[ids_name] = ids
                count -= removed
        if count:
            raise ApplyError("NOT_QUEUED", f"unit {unit} is not queued {count} more time(s) in province {o['province']}")
        if not l.get("comrec_count") and not l.get("unitrec_count"):
            # the GUI zeroes the province's recruitment counters when its queue is emptied (t21_41 -> t21_42), the
            # stored commander points among them (RE_LOG E27: the host otherwise spends them on the next commander)
            for name in ("unk_a0", "com_points_stored", "com_waiting", "unk_d1", "unk_d2"):
                if l.get(name):
                    self._set(l, name, 0, patch)

    def pd(self, o: dict) -> None:
        l = self._land(o["province"])
        patch = self._patch("pd", f"province {o['province']}")
        old = l.get("defense")
        new = old + int(o["levels"])
        if new < old or new > 125:
            raise ApplyError("BAD_PD", f"province defence {old} -> {new} not allowed")
        self._set(l, "defense", new, patch)
        self._gold_add(-(pd_cost(old, new).amount or 0), patch)

    # ---- nation ----------------------------------------------------------
    def research_queue(self, o: dict) -> None:
        n = self.od.doc.body.child("nation").child("research").child("queue")
        patch = self._patch("research_queue", "nation")
        schools = [SCHOOLS.index(s) if isinstance(s, str) else int(s) for s in o["schools"]]
        if len(schools) >= QUEUE_SLOTS:
            raise ApplyError("QUEUE_TOO_LONG", f"at most {QUEUE_SLOTS - 1} schools")
        for i, s in enumerate(schools + [-1]):
            self._set(n, str(i), s, patch)

    def _diplomacy(self, kind: int, nation: int, value: int, text: str, label: str) -> None:
        d = self.od.doc.body.child("diplomacy")
        acts = d.records("action")
        idx = len(acts)
        rec = Record(offset=-1, kind="action", key=idx, children=[
            TField(offset=-1, name="index", codec="i32", value=idx),
            TField(offset=-1, name="nation", codec="i16", value=nation),
            TField(offset=-1, name="kind", codec="u8", value=kind),
            TField(offset=-1, name="value", codec="i32", value=value),
            # beyond latin-1 the text goes in as UTF-8 bytes, the way the game client stores a person's letter
            TField(offset=-1, name="text", codec="secret", value=to_stored(text))])
        d.children.insert(len(d.children) - 1, rec)  # before the -1 terminator
        self._patch(label, f"nation {nation}").changes["action"] = {"index": idx, "kind": kind, "value": value, "text": text}

    def message(self, o: dict) -> None:
        self._diplomacy(KIND_MESSAGE, int(o["nation"]), 0, str(o["text"]), "message")

    def gift_gold(self, o: dict) -> None:
        amount = int(o["amount"])
        if self._kingdom().get("gold") < amount:
            raise ApplyError("NOT_ENOUGH_GOLD", f"treasury has {self._kingdom().get('gold')} gold")
        self._diplomacy(KIND_GOLD, int(o["nation"]), amount, "", "gift_gold")
        self._gold_add(-amount, self.patches[-1])

    def gift_gems(self, o: dict) -> None:
        amount = int(o["amount"])
        path = o["path"]
        if self._kingdom().child("gems").get(path) < amount:
            raise ApplyError("NOT_ENOUGH_GEMS", f"only {self._kingdom().child('gems').get(path)} {path} gems in the lab")
        self._diplomacy(KIND_GEMS_BASE + GEM_PATHS.index(path), int(o["nation"]), amount, "", "gift_gems")
        self._pool_add(path, -amount, self.patches[-1])

    def alchemy(self, o: dict) -> None:
        """Alchemy is not an order: the GUI edits the gem pools on the spot
        (t21_33: 6 air -> 3 astral). Only the gems-to-astral direction (2:1) is
        captured; gold conversion is not."""
        amount = int(o["amount"])
        path = o["path"]
        if path == "astral":
            raise ApplyError("BAD_PATH", "alchemy converts other paths into astral pearls")
        if amount <= 0 or amount % 2:
            raise ApplyError("BAD_AMOUNT", "alchemy takes an even number of gems (2 gems -> 1 pearl)")
        pool = self._kingdom().child("gems").get(path)
        if pool < amount:
            raise ApplyError("NOT_ENOUGH_GEMS", f"only {pool} {path} gems in the lab")
        patch = self._patch("alchemy", f"{amount} {path} -> {amount // 2} astral")
        self._pool_add(path, -amount, patch)
        self._pool_add("astral", amount // 2, patch)

    def gift_item(self, o: dict) -> None:
        item = int(o["item"])
        lab = self._lab_slot_of(item)
        self._diplomacy(KIND_ITEM, int(o["nation"]), item, "", "gift_item")
        self.patches[-1].changes[f"lab_slot_{lab.name}"] = [lab.value, 0]
        lab.value = 0

    def nap(self, o: dict) -> None:
        self._diplomacy(KIND_NAP, int(o["nation"]), 0, o.get("text") or "We propose peace and a non-aggression treaty", "nap")

    def declare_war(self, o: dict) -> None:
        self._diplomacy(KIND_WAR, int(o["nation"]), 0, o.get("text") or "", "declare_war")

    def nap_accept(self, o: dict) -> None:
        self._diplomacy(KIND_NAP_ACCEPT, int(o["nation"]), 0, o.get("text") or "", "nap_accept")

    def nap_decline(self, o: dict) -> None:
        self._diplomacy(KIND_NAP_DECLINE, int(o["nation"]), 0, o.get("text") or "", "nap_decline")

    def _merc_slot(self, company: int) -> tuple[Record, Record, str]:
        """The own kingdom's bid and province arrays and the slot name of a company (its index in the turn
        file's mercenary list; GUI: van3 t21_70 slot 0, ea t10_02_2 slot 1, van3 t15 slot 3)."""
        m = self._kingdom().child("mercenaries")
        if not 0 <= company < MERC_SLOTS:
            raise ApplyError("NO_MERC_SLOT", f"company {company}: the order file has bid slots 0-{MERC_SLOTS - 1} only")
        return m.child("bids"), m.child("provinces"), str(company)

    def merc_bid(self, o: dict) -> None:
        """Bid `gold` for a company, arriving in `province`. The GUI takes the bid from the treasury at once.
        A bid over one already in the file refunds the old one first (not GUI-captured)."""
        bids, provs, slot = self._merc_slot(int(o["company"]))
        gold, old = int(o["gold"]), bids.get(slot)
        if gold <= 0:
            raise ApplyError("BAD_BID", f"bid {gold}: a bid is a positive amount of gold")
        if self._kingdom().get("gold") + old < gold:
            raise ApplyError("NOT_ENOUGH_GOLD", f"treasury has {self._kingdom().get('gold')} gold"
                             + (f" (+{old} from the bid it replaces)" if old else ""))
        patch = self._patch("merc_bid", f"company {slot}")
        self._set(bids, slot, gold, patch)
        self._set(provs, slot, int(o["province"]), patch)
        self._gold_add(old - gold, patch)

    def merc_cancel(self, o: dict) -> None:
        """Withdraw a bid: the gold comes back, the province stays in the file (GUI ea t10_03_1)."""
        bids, _, slot = self._merc_slot(int(o["company"]))
        old = bids.get(slot)
        patch = self._patch("merc_cancel", f"company {slot}")
        if not old:     # nothing to withdraw (rule MERC_NO_BID warns); e.g. a ledger bid this cancel replaced
            return
        self._set(bids, slot, 0, patch)
        self._gold_add(old, patch)

    def end_turn(self, o: dict) -> None:
        patch = self._patch("end_turn", "file")
        self._set(self.od.doc.header, "status", 0, patch)
        self._set(self._kingdom(), "unfinished", 0, patch)

    # ---- dispatch --------------------------------------------------------
    def apply(self, o: dict) -> None:
        kind = o["kind"]
        if kind in COMMANDER_ORDERS:
            self.commander_order(o)
            return
        fn = getattr(self, kind, None)
        if fn is None or kind.startswith("_"):
            raise ApplyError("UNKNOWN_ORDER", f"no writer for order kind {kind!r}")
        fn(o)

    def result(self) -> bytes:
        return self.od.doc.serialize(recompute_checksum=True)


def apply_orders(h2: bytes, orders: list[dict], gs: GameState) -> tuple[bytes, list[Patch], list[dict]]:
    ed = Editor(h2, gs)
    for i, o in enumerate(orders):
        try:
            ed.apply(o)
        except ApplyError as e:
            desc = " ".join(f"{k}={v}" for k, v in o.items() if k not in ("kind", "created", "units"))
            e.ledger_index = i
            e.args = (f"ledger order #{i} ({o.get('kind')} {desc}): {e}",)
            raise
    return ed.result(), ed.patches, ed.warnings
