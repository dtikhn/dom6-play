"""Who can enter a sea province, who can leave one, and what does not work in an underwater battle.

Manual 3 (terrain): "Underwater provinces cannot be entered by units without a special ability that allows it".
Unit data (BaseU): `amphibian` and `pooramphibian` live on both sides, `aquatic` only in the sea, anything else
only on land. A commander brings land units along with Gift of Water Breathing: its own (BaseU `waterbreathing`,
a number of size points) or that of carried items (BaseI `giftofwater`: Pills 75, Manual 150, Sea King's
Goblet 300, Barrel of Air 450, Orb of Atlantis 600): the largest one, gifts do not add up (E87). BaseI `waterbreathing` lets the wearer itself enter,
`airbr` lets an aquatic wearer walk on land.

ulm60: T34 the host rejected three moves of land commanders into a sea; T66-T71 a water-breathing force was
lost in sea 31 with crossbows on fire orders and smiths scripted with Magma Bolts.

E87 (host probe): over the gift the whole move is refused, nobody goes. Not confirmed: that the gift covers its
carrier, and a mounted unit's size (taken as its mount's).
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from ...staticdata.loader import STATIC

SEA_NATIVE = ("amphibian", "pooramphibian", "aquatic")
UW_OK, UW_ONLY = 8388608, 33554432          # effects_spells.modifiers_mask (effect_modifier_bits.csv)


def _num(row: dict, col: str) -> int:
    try:
        return int(row.get(col) or 0)
    except ValueError:
        return 0


def _item_ids(c: dict) -> list[int]:
    return [i["id"] for i in (c.get("items") or {}).values() if i and i.get("id")]


@dataclass(frozen=True)
class SeaEntry:
    commander_ok: bool
    why: str                                # how the commander itself enters, or why not
    capacity: int                           # gift of water breathing, size points
    needed: int                             # size points of the units that need the gift
    stay: dict[str, int] = field(default_factory=dict)   # unit name -> count that needs the gift

    @property
    def units_ok(self) -> bool:
        return self.needed <= self.capacity

    @property
    def ok(self) -> bool:
        return self.commander_ok and self.units_ok

    def gift_text(self) -> str:
        return f"water breathing {self.needed} of {self.capacity} size points"


def _army(ctx, c: dict) -> list[dict]:
    """Unit rows of the commander's squads. A mount's own record is skipped (its rider stands for it): foxgame Ulm
    T100 read "9 Knight, 20 Destrier" with the knights transferred away and their mounts left in the count."""
    units = ctx.own_units
    return [STATIC.units.get(units[u]["type"]["id"]) or {} for s in c["squads"] for u in s["units"]
            if u in units and units[u].get("mount_of") is None]


def _size(row: dict) -> int:
    """Size points a unit takes in the gift: a mounted unit counts at its mount's size when that is larger
    (Knight 3 on a Destrier 5: foxgame Marignon T86 measured 5 a knight; hypothesis, not probed on a host)."""
    own = _num(row, "size") or 1
    mount = STATIC.units.get(_num(row, "mountmnr")) if _num(row, "mountmnr") else None
    return max(own, _num(mount, "size")) if mount else own


def sea_entry(ctx, cnr) -> SeaEntry | None:
    """Can the commander and its squads enter a sea province?"""
    c = ctx.commander(cnr)
    if c is None or not c["unit"]:
        return None
    row = STATIC.units.get(c["unit"]["type"]["id"]) or {}
    items = [STATIC.items.get(i) or {} for i in _item_ids(c)]
    # gifts do not add up (E87: two Pills, 75 + 75, did not carry 120 size points; one Manual, 150, did)
    capacity = max([_num(row, "waterbreathing")] + [_num(i, "giftofwater") for i in items])
    if any(_num(row, col) for col in SEA_NATIVE):
        ok, why = True, "it lives in water"
    elif any(_num(i, "waterbreathing") for i in items):
        ok, why = True, "it carries a water breathing item"
    elif capacity:
        ok, why = True, "it has the gift of water breathing"
    else:
        ok, why = False, "it cannot breathe water and carries no water breathing item"
    stay: Counter = Counter()
    needed = 0
    for u in _army(ctx, c):
        if not any(_num(u, col) for col in SEA_NATIVE):
            stay[u.get("name") or "?"] += 1
            needed += _size(u)
    return SeaEntry(ok, why, capacity, needed, dict(stay))


def land_entry(ctx, cnr) -> tuple[bool, dict[str, int]] | None:
    """(the commander can walk on land, the aquatic units in its squads that cannot)."""
    c = ctx.commander(cnr)
    if c is None or not c["unit"]:
        return None
    row = STATIC.units.get(c["unit"]["type"]["id"]) or {}
    ok = not _num(row, "aquatic") or any(_num(STATIC.items.get(i) or {}, "airbr") for i in _item_ids(c))
    stay = Counter(u.get("name") or "?" for u in _army(ctx, c) if _num(u, "aquatic"))
    return ok, dict(stay)


def spell_water(spell_id: int) -> str | None:
    """'land' for a spell that cannot be cast underwater, 'sea' for one that works only there, None for both."""
    sp = STATIC.spells.get(spell_id)
    if sp is None:
        return None
    eff = STATIC.spell_effects.get(_num(sp, "effect_record_id")) or {}
    mask = _num(eff, "modifiers_mask")
    if mask & UW_ONLY:
        return "sea"
    return None if mask & UW_OK else "land"


def battle_notes(ctx, cnr, sea: bool, slots=None, squads=None) -> list[str]:
    """What in the commander's battle plan does not work in a battle on this side of the surface."""
    c = ctx.commander(cnr)
    if c is None:
        return []
    slots = (c.get("battle") or {}).get("script") if slots is None else slots
    bad = []
    for s in slots or []:
        if isinstance(s, int) and s > 0 and spell_water(s) == ("land" if sea else "sea"):
            name = (STATIC.spells.get(s) or {}).get("name") or s
            if name not in bad:
                bad.append(name)
    out = []
    if bad:
        out.append(f"scripted {', '.join(map(str, bad))} " + ("cannot be cast underwater" if sea else "can only be cast underwater"))
    if sea:
        dry, wet = Counter(), Counter()
        for s in (c["squads"] if squads is None else squads):
            if s.get("battle_order") == "fire":
                for name, n in (s.get("composition") or {}).items():
                    (wet if missiles_work_underwater(_unit_by_name(name)) else dry)[name] += n
        if dry:
            out.append("squads on fire orders (" + ", ".join(f"{n} {name}" for name, n in dry.items())
                       + "): their missile weapons do not work underwater")
        if wet:
            out.append("(" + ", ".join(f"{n} {name}" for name, n in wet.items()) + " shoot underwater: their missiles "
                       "have the underwater mark)")
    return out


def weapon_works_underwater(weapon_id: int) -> bool:
    """The weapon's effect record carries 'May Use Underwater' or 'Use Underwater Only' (#uwok, #uwonly): Ethereal
    Crossbow, Gastraphetes (LA Erytheia), Spectral Javelin ... Ordinary bows, slings and crossbows do not."""
    w = STATIC.weapons.get(weapon_id) or {}
    e = STATIC.weapon_effects.get(_num(w, "effect_record_id")) or {}
    return bool(_num(e, "modifiers_mask") & (UW_OK | UW_ONLY))


def ranged_weapons(row: dict) -> list[int]:
    out = []
    for col in ("wpn1", "wpn2", "wpn3", "wpn4", "wpn5", "wpn6", "wpn7"):
        wid = _num(row, col)
        if wid and _num(STATIC.weapons.get(wid) or {}, "ammo") > 0:
            out.append(wid)
    return out


def missiles_work_underwater(row: dict | None) -> bool:
    """All the unit's missile weapons work underwater (a unit without one is not on fire orders for a reason)."""
    ws = ranged_weapons(row or {})
    return bool(ws) and all(weapon_works_underwater(w) for w in ws)


def _unit_by_name(name: str) -> dict | None:
    for row in STATIC.units.values():
        if row.get("name") == name:
            return row
    return None
