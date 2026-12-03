"""Readable views of the vanilla data rows (dom6inspector CSVs) for `dom static`.

The raw rows use the inspector's column names and encodings; a player needs
names, not ids, and costs, not flags. Decoding rules follow the inspector's
own scripts (corpus/dl/dom6inspector/scripts/DMI/MUnit.js): a basecost of
10000 or more means "auto-calculated, the amount above 10000 is the base";
random magic is (number of picks, level, bitmask of paths) with the mask bits
128 F, 256 A, 512 W, 1024 E, 2048 S, 4096 D, 8192 N, 16384 G, 32768 B,
65536 H; resource cost adds the weapons' and armour's resource costs scaled
by the unit's size.
"""
from __future__ import annotations

import re

from ..fileformat.kingdom import PATH_LETTERS, PATH_NAMES
from .datasets import hidden, on_switch
from .loader import STATIC

PATHS = list(PATH_NAMES)
PATH_COLS = ["F", "A", "W", "E", "S", "D", "N", "G", "B", "H"]
PATH_MASK = {128: "fire", 256: "air", 512: "water", 1024: "earth", 2048: "astral", 4096: "death", 8192: "nature",
             16384: "glamour", 32768: "blood", 65536: "holy"}
SCHOOLS = {0: "conjuration", 1: "alteration", 2: "evocation", 3: "construction", 4: "enchantment", 5: "thaumaturgy",
           6: "blood", 7: "divine", -1: "none"}
ITEM_TYPES = {1: "one-handed weapon", 2: "two-handed weapon", 3: "missile weapon", 4: "shield", 5: "body armour",
              6: "helmet", 7: "boots", 8: "miscellaneous"}
ITEM_TYPE_NAMES = {"1-h wpn": "one-handed weapon", "2-h wpn": "two-handed weapon", "shield": "shield", "armor": "body armour",
                   "helm": "helmet", "crown": "crown (helmet slot)", "boots": "boots", "misc": "miscellaneous",
                   "missile": "missile weapon", "barding": "barding (mount armour)"}
LEADERSHIP = {0: "none", 10: "poor", 40: "normal", 50: "normal", 80: "good", 100: "good", 120: "expert", 150: "expert", 200: "superior"}
ITEM_TRAITS = ["shockres", "fireres", "coldres", "poisonres", "acidres", "darkvision", "airshield", "limitedregeneration",
               "woundfend", "healer", "fly", "float", "waterbreathing", "quick", "eth", "trample", "bless", "luck", "foolsluck",
               "barkskin", "stoneskin", "ironskin", "curse", "disease", "cursed", "fear", "awe", "animalawe", "chill", "heat",
               "berserk", "fireshield", "banefireshield", "iceprot", "bloodvengeance", "pen", "stealth", "reinvigoration",
               "inspirational", "exp", "forest", "mount", "waste", "swamp", "ldr-n", "ldr-u", "ldr-m", "hp", "protf", "protb",
               "mr", "morale", "str", "att", "def", "prec", "enc", "mapspeed", "ap"]


def _int(v, default=0) -> int:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return default


def _truthy(row: dict, keys: list[str]) -> dict:
    out = {}
    for k in keys:
        v = row.get(k)
        if v not in (None, "", "0"):
            out[k] = _int(v, v) if str(v).lstrip("-").isdigit() else v
    return out


def path_names(mask: int) -> list[str]:
    return [n for bit, n in PATH_MASK.items() if mask & bit]


def magic_of(row: dict) -> tuple[dict, list[dict]]:
    fixed = {p: _int(row.get(c)) for p, c in zip(PATHS, PATH_COLS) if _int(row.get(c)) > 0}
    random = []
    for i in range(1, 7):
        picks, chance, mask = _int(row.get(f"nbr{i}")), _int(row.get(f"rand{i}")), _int(row.get(f"mask{i}"))
        if picks and chance:
            # link<i> is the levels one pick gives (King of the Deep 2; a mod's chance 300 = 3, modding manual
            # #custommagic): hellenika_test2 T1, the Speaking Stone read 1 level, its text says 3
            link = _int(row.get(f"link{i}"))
            r = {"picks": picks, "chance_percent": min(chance, 100), "levels_per_pick": max(link, 2 if chance > 100 else 1),
                 "paths": path_names(mask)}
            if link > 1:
                r["linked"] = True
            random.append(r)
    return fixed, random


def _names(table: dict, ids: list[int]) -> list[dict]:
    out = []
    for i in ids:
        r = table.get(i)
        out.append({"id": i, "name": r.get("name") if r else None})
    return out


def gold_cost(row: dict) -> dict:
    base = _int(row.get("basecost"))
    if base < 5000:
        return {"gold": base}
    return {"gold_base": base - 10000, "gold_note": "auto-calculated: the game adds leadership and magic; "
                                                     "`dom show province <id>` shows the real price in the recruitment list"}


def resource_cost(row: dict) -> int:
    rc = _int(row.get("rcost"), 1)
    ressize = _int(row.get("ressize"), 3) or 3
    extra = 0
    for i in range(1, 8):
        w = STATIC.weapons.get(_int(row.get(f"wpn{i}")))
        if w:
            extra += _int(w.get("rcost")) * ressize / 3
    for i in range(1, 5):
        a = STATIC.armors.get(_int(row.get(f"armor{i}")))
        if a:
            extra += _int(a.get("rcost")) * ressize / 3
    return int(round(rc + extra))


def _modifiers(mask: int) -> list[str]:
    out = []
    for bit, name in STATIC.effect_modifier_bits:
        if mask & bit:
            out.append(name.split(" {")[0].strip())
    return out


def _siege(uid: int) -> dict:
    from ..constraints.knowledge import siege
    return siege.explain(uid)


def decode_weapon(w: dict | None, depth: int = 0) -> dict | None:
    """A weapon with its damage and effect: effects_weapons (damage = raw argument, area) and the modifier bits
    (poison, armor negating, fire ...); the secondary effect once."""
    if not w:
        return None
    out = {"name": w.get("name"), "att": _int(w.get("att")), "def": _int(w.get("def")), "length": _int(w.get("len")),
           "attacks": _int(w.get("nratt"), 1)}
    e = STATIC.weapon_effects.get(_int(w.get("effect_record_id")))
    if e:
        name = (STATIC.effect_names.get(_int(e.get("effect_number"))) or "").split(" {")[0].strip()
        if name and name != "Unknown":
            out["effect"] = name
        out["damage"] = _int(e.get("raw_argument"))
        if _int(e.get("area_base")):
            out["area"] = _int(e.get("area_base"))
        mods = _modifiers(_int(e.get("modifiers_mask")))
        if mods:
            out["modifiers"] = mods
    if _int(w.get("ammo")) > 0 and depth == 0:
        from ..constraints.knowledge.sea import weapon_works_underwater
        # missiles normally fail underwater; a few carry the underwater mark (Ethereal Crossbow, Gastraphetes)
        out["underwater"] = weapon_works_underwater(_int(w.get("id")))
    sec = _int(w.get("secondaryeffect")) or _int(w.get("secondaryeffectalways"))
    if sec and depth == 0:
        out["secondary" + ("_always" if _int(w.get("secondaryeffectalways")) else "")] = decode_weapon(STATIC.weapons.get(sec), 1)
    return out


# BaseU columns shown elsewhere in the decoded view, or of no use to a player
_UNIT_SHOWN = {"id", "name", "basecost", "rcost", "ressize", "size", "hp", "prot", "mr", "mor", "str", "att", "def",
               "prec", "enc", "mapmove", "ap", "holy", "leader", "undeadleader", "magicleader", "hand", "bow", "head",
               "body", "foot", "misc", "rt", "reclimit", "nametype", "rpcost", "drawsize", "unmountedspr", "end",
               "realm1", "realm2", "realm3", "pathcost", "startdom", "crownonly", "startage", "maxage"}


def is_ability_column(k: str) -> bool:
    """A BaseU column that is a special ability or trait (not a basic stat, cost, equipment or magic path)."""
    return not (k in _UNIT_SHOWN or k in PATH_COLS or k.startswith(("wpn", "armor", "nbr", "rand", "mask", "link")))


def _ability_text(g: dict | None, key: str, v) -> str | None:
    """One ability as the stat screen's hover text: the game's name and its value (`Exhaustion 10 (max 150)`)."""
    if g is None:
        return f"{key} {v}"                       # a column the glossary lacks: the raw name, never dropped
    label, fmt = g["label"], g["fmt"]
    if fmt == "hide":
        return None
    if fmt == "flag":
        return label
    if fmt == "pct":
        return f"{label} {v}%"
    if fmt == "signed":
        return f"{label} {_int(v):+d}" if str(v).lstrip("-").isdigit() else f"{label} {v}"
    if fmt in ("unit", "spell", "item"):
        name = {"unit": STATIC.unit_name, "spell": STATIC.spell_name, "item": STATIC.item_name}[fmt](_int(v, -1))
        return f"{label}: {name} ({v})" if name else f"{label} {v}"
    if "{v}" in fmt:
        return f"{label} {fmt.replace('{v}', str(v))}"
    return f"{label} {v}"


def abilities(row: dict) -> tuple[list[str], dict[str, str]]:
    """The unit's special abilities as short labels, and the notes worth reading with them.

    Every nonzero ability column of the data row, named and formatted by the glossary (staticdata/abilities.tsv):
    the label list is the game's icon row, drawbacks and unusual abilities first; the notes are one line each and
    only for abilities whose label does not explain itself (`dom static ability <name>` has the others)."""
    gl = STATIC.abilities
    first, noted, plain, notes, first_notes = [], [], [], {}, {}
    if _int(row.get("mor")) == 50:
        noted.append("Mindless")
        notes["Mindless"] = gl["mindless"]["note"]
    for k, v in row.items():
        if v in (None, "", "0") or not is_ability_column(k):
            continue
        g = gl.get(k)
        text = _ability_text(g, k, v)
        if text is None:
            continue
        if g and g["inline"] == "2" and g["note"]:            # a drawback: listed before everything else
            first.append(text)
            first_notes.setdefault(g["label"], g["note"])
        elif g and g["inline"] == "1" and g["note"]:
            noted.append(text)
            notes.setdefault(g["label"], g["note"])
        else:
            plain.append(text)
    return first + noted + plain, {**first_notes, **notes}


ARMOUR_SLOTS = {4: "shield", 5: "body", 6: "helmet"}
ZONES = {1: "head", 2: "body", 3: "body", 4: "body", 5: "shield", 6: "other"}


def _armour(a: dict) -> dict:
    """An armour piece: its slot (the data's `type`, once shown as `prot_class`), and protection by hit zone. The
    unit's own `prot` is natural protection (0 for a man in plate): armour adds on top."""
    zones = STATIC.armor_protection.get(_int(a.get("id")), {})
    main = {"helmet": zones.get(1), "shield": zones.get(5)}.get(ARMOUR_SLOTS.get(_int(a.get("type")))) or (
        max(zones.values()) if zones else None)
    return {"name": a.get("name"), "slot": ARMOUR_SLOTS.get(_int(a.get("type")), _int(a.get("type"))), "protection": main,
            "zones": {f"{z} {ZONES.get(z, '?')}": p for z, p in sorted(zones.items())}, "def": _int(a.get("def")),
            "enc": _int(a.get("enc"))}


_SUMMONED_BY: dict[int, list[dict]] | None = None


@on_switch
def _reset_summoned_by() -> None:
    global _SUMMONED_BY
    _SUMMONED_BY = None


def summoned_by(uid: int) -> list[dict]:
    """The spells whose effect is to summon this unit (effect 1, the damage field is the unit)."""
    global _SUMMONED_BY
    if _SUMMONED_BY is None:
        _SUMMONED_BY = {}
        for sid, r in STATIC.spells.items():
            e = STATIC.spell_effects.get(_int(r.get("effect_record_id"), -1)) or {}
            if _int(e.get("effect_number"), -1) == 1 and _int(r.get("damage")) in STATIC.units \
                    and not hidden("spell", sid):
                _SUMMONED_BY.setdefault(_int(r.get("damage")), []).append({"id": sid, "name": r.get("name")})
    return _SUMMONED_BY.get(uid, [])


def decode_unit(row: dict) -> dict:
    from ..model import commander_info as CI
    uid = _int(row.get("id"))
    fixed, random = magic_of(row)
    weapons = [STATIC.weapons.get(_int(row.get(f"wpn{i}"))) for i in range(1, 8) if _int(row.get(f"wpn{i}"))]
    armour = [STATIC.armors.get(_int(row.get(f"armor{i}"))) for i in range(1, 5) if _int(row.get(f"armor{i}"))]
    labels, notes = abilities(row)
    out = {"id": uid, "name": row.get("name"), **gold_cost(row), "resources": resource_cost(row),
           "size": _int(row.get("size")),
           "stats": {**{k: _int(row.get(k)) for k in ("hp", "prot", "mr", "mor", "str", "att", "def", "prec", "enc", "ap")},
                     "prot_note": "natural protection; armour adds per hit zone (see armour)",
                     "mapmove_raw": _int(row.get("mapmove")),
                     "mapmove_note": "the data column, not the game's Map Move (Master Smith 2 here, 12 in the manual; "
                                     "Infantry of Ulm 14 against 10): the manual's unit tables give the real value"},
           "weapons": [decode_weapon(w) for w in weapons],
           "armour": [_armour(a) if a else None for a in armour],
           "magic": fixed, "random_magic": random,
           "sacred": _int(row.get("holy")) > 0,
           "siege": _siege(uid),
           "leadership": {**CI.leadership(uid, fixed),
                          "note": "base values plus the fixed paths (manual 5.0.1: magic paths add magic and undead "
                                  "leadership); random picks add more: `dom show commander <cnr>` has a real commander's"},
           "slots": {k: _int(row.get(k)) for k in ("hand", "bow", "head", "body", "foot", "misc") if _int(row.get(k))},
           "recruitment": {"slow_to_recruit": _int(row.get("rt")) == 2, "limit_per_turn": _int(row.get("reclimit")) or None},
           "abilities": labels}
    if notes:
        out["ability_notes"] = notes
    sm = CI.squad_morale(uid)
    if sm:
        out["leadership"]["squad_morale"] = CI.squad_morale_text(sm)
    if any(uid in t for t in STATIC.troop_types.values()):
        del out["leadership"]                    # a recruitable troop type: it leads nothing
    spells = summoned_by(uid)
    if spells:
        out["summoned_by"] = spells              # not bought with gold: these rituals or battle spells make it
        if out.get("gold") == 0:
            del out["gold"]
    rec = []
    for nid in STATIC.nations:
        for bucket, ids in STATIC.nation_recruits(nid).items():
            if uid in ids:
                rec.append({"nation": nid, "name": STATIC.nation_name(nid), "as": bucket})
    out["recruitable_by"] = rec
    sites = sites_offering(uid)
    if sites:
        # whoever owns the province recruits these there; a mage also needs a laboratory, a sacred unit a temple
        out["recruitable_at_sites"] = sites
    out["commander"] = STATIC.is_commander(uid)
    if any("pretender" in r["as"] for r in rec) or _int(row.get("pathcost")):
        out["pretender_note"] = ("a pretender's magic is bought at creation: the paths above are the base; `dom show "
                                 "commander <cnr>` has the real ones")
    return out


def _scaled(v, level: int = 0) -> dict | int:
    """A spell's count or damage field: N + 1000*k is N plus k for each level of the caster's path; 500 + N is N at
    the spell's own level and more above it. `level` is the spell's own path level: with it the value at that level
    is added, which is the number the manual's tables print with a "+" (Flame Bolt 2011 at F2 = 15+, Sloth of Bears
    1013 at N2 = x15+, Summon Animals 2026 at N2 = x30+, Arcane Bolt 1008 at S2 = 10+, Summon Ogres 505 = x5+)."""
    v = _int(v)
    if v >= 1000:
        out = {"base": v % 1000, "per_path_level": v // 1000, "raw": v}
        if level:
            out["at_minimum_level"] = v % 1000 + (v // 1000) * level
        return out
    if v >= 500:
        return {"base": v - 500, "more_with_path_levels": True, "raw": v}
    return v


# effects whose damage field is the unit made (effects_info.csv); 1 was the only one decoded before plan 21, so far
# summons such as Call of the Winds (37: Black Hawks 517) printed the unit id as a damage number
SUMMON_EFFECTS = {1: "summon", 21: "summon commander", 37: "remote summon, permanent", 38: "remote summon, temporary",
                  43: "summoned at the edge of the battlefield", 50: "remote summon that assassinates",
                  119: "remote summon of a stealthy commander", 137: "summon if not dead"}


def _spell_effect(row: dict, sid: int) -> dict:
    e = STATIC.spell_effects.get(_int(row.get("effect_record_id"), -1)) or {}
    num = _int(e.get("effect_number"), -1)
    dmg = row.get("damage")
    lvl = _int(row.get("pathlevel1"))
    out: dict = {"effect_record": _int(row.get("effect_record_id")), "effect_number": num}
    if num == 68:                                             # Summon Animals, Animal Horde: the game picks the animals
        out["summons"] = {"unit": None, "name": "mixed animals (the game picks the kinds)",
                          "count": _scaled(row.get("effects_count"), lvl)}
    elif num in SUMMON_EFFECTS and _int(dmg) > 0 and _int(dmg) in STATIC.units:  # summon: the damage field is the unit
        out["summons"] = {"unit": _int(dmg), "name": STATIC.unit_name(_int(dmg)), "count": _scaled(row.get("effects_count"), lvl),
                          "abilities": abilities(STATIC.units[_int(dmg)])[0]}      # notes: `dom static unit <id>`
        if num != 1:
            out["summons"]["how"] = SUMMON_EFFECTS[num]
    elif num == 164:                                          # Distill Gold 250, Alchemical Transmutation 200 (ai40)
        out["gold"] = _int(dmg)
    elif num in (10, 23, 11) and _int(dmg) > 0:
        # a bit mask, not a number (plan 21: Proud Steed printed "damage 912 + 536870 per level"): the buffs or
        # afflictions it sets, by the data's bit names (report/spells.py corrects two of them)
        from ..report.spells import BIT_TABLES, _bit_names
        out["affliction" if num == 11 else "buff"] = {"names": _bit_names(BIT_TABLES[num], _int(dmg)), "raw": _int(dmg)}
        out["count"] = _scaled(row.get("effects_count"), lvl)
    else:
        out["damage"] = _scaled(dmg, lvl)
        out["count"] = _scaled(row.get("effects_count"), lvl)
    if e and e.get("ritual") == "0" and _int(e.get("range_base")):
        def per(base: str, step: str) -> dict:
            d = {"base": _int(e.get(base)), "per_path_level": _int(e.get(step))}
            if d["per_path_level"]:
                d["at_minimum_level"] = d["base"] + d["per_path_level"] * lvl
            return d
        out["battle_range"] = per("range_base", "range_per_level")
        out["area"] = per("area_base", "area_per_level")
    return out


def decode_spell(row: dict) -> dict:
    paths = []
    for p, l in (("path1", "pathlevel1"), ("path2", "pathlevel2")):
        pi = _int(row.get(p), -1)
        if pi >= 0:
            paths.append({"path": PATHS[pi] if pi < len(PATHS) else pi, "level": _int(row.get(l))})
    gems = _int(row.get("gemcost"))
    from ..constraints.knowledge import spells as kspells
    sid = _int(row.get("id"))
    ritual = kspells.is_ritual(sid)
    out = {"id": sid, "name": row.get("name"), "school": SCHOOLS.get(_int(row.get("school"), -1), row.get("school")),
           "research_level": _int(row.get("researchlevel")), "paths": paths, "gem_cost": gems,
           "fatigue": _int(row.get("fatiguecost")),
           "kind": "ritual" if ritual else ("battle spell" if ritual is False else "unknown"),
           "effect": _spell_effect(row, sid)}
    if ritual:
        out["gem_cost_note"] = ("minimum; " + kspells.GLOBAL_GEMS_NOTE if kspells.is_global(sid) else
                                "minimum: rituals with a limited duration take extra gems, one per extra month")
        rng = kspells.provrange(sid)
        if rng is not None:
            out["range"] = rng
        conds = kspells.conditions(sid)
        if conds:
            out["conditions"] = [_condition_text(c) for c in conds]
    from ..constraints.knowledge.sea import spell_water
    w = spell_water(sid)
    out["underwater"] = {"sea": "only underwater (UW)", "land": "not underwater (NUW)", None: "on land and underwater"}[w]
    return out


TERRAIN_ATTRS = (701, 702, 703, 704)      # #onlygeodst #onlygeosrc #nogeosrc #nogeodst: the value is a terrain mask


def _condition_text(c: dict) -> str:
    """A condition with its terrain mask spelled out ("Cannot target terrain: sea, cave" for 4100)."""
    label = c["name"].split(" {")[0]
    if c["attribute"] in TERRAIN_ATTRS:
        from . import terrain as T
        try:
            names = T.names(int(c["value"]))
        except (TypeError, ValueError):
            names = []
        if names:
            return f"{label}: {', '.join(names)}"
    return label + (f" {c['value']}" if c["value"] not in ("", "1") else "")


_ITEM_SHOWN = {"id", "name", "type", "constlevel", "mainpath", "mainlevel", "secondarypath", "secondarylevel", "weapon",
               "armor", "gold", "gf", "ga", "gw", "ge", "gs", "gd", "gn", "gg", "gb", "end"}


def decode_item(row: dict) -> dict:
    paths = []
    for p, l in (("mainpath", "mainlevel"), ("secondarypath", "secondarylevel")):
        name = PATH_LETTERS.get((row.get(p) or "").strip())
        if name and _int(row.get(l)) > 0:
            paths.append({"path": name, "level": _int(row.get(l))})
    w = STATIC.weapons.get(_int(row.get("weapon")))
    a = STATIC.armors.get(_int(row.get("armor")))
    t = row.get("type")
    out = {"id": _int(row.get("id")), "name": row.get("name"), "type": ITEM_TYPES.get(_int(t), ITEM_TYPE_NAMES.get(t, t)),
           "construction_level": _int(row.get("constlevel")), "paths": paths,
           "weapon": ({"name": w.get("name"), "att": _int(w.get("att")), "def": _int(w.get("def")), "length": _int(w.get("len")),
                       **({"underwater": decode_weapon(w)["underwater"]} if _int(w.get("ammo")) > 0 else {})} if w else None),
           "armour": {"name": a.get("name"), "def": _int(a.get("def")), "enc": _int(a.get("enc"))} if a else None,
           "gold": _int(row.get("gold")) or None,
           "effects": _truthy(row, ITEM_TRAITS)}
    gems = {PATHS[i]: _int(row.get(c)) for i, c in enumerate(["gf", "ga", "gw", "ge", "gs", "gd", "gn", "gg", "gb"]) if _int(row.get(c))}
    if gems:
        out["gems_per_month"] = gems
    boost = {PATH_LETTERS[L]: _int(row.get(L)) for L in "FAWESDNGBH" if L in PATH_LETTERS and _int(row.get(L))}
    if boost:
        out["path_boost"] = boost          # magic path levels the bearer gains (Earth Boots: earth +1)
    rng = {k[:-5]: _int(row.get(k)) for k in row if k.endswith("range") and _int(row.get(k))}
    if rng:
        out["ritual_range_bonus"] = rng    # provinces added to rituals of that path (Staff of Flame Focus: fire +1)
    other = {k: (_int(v, v) if str(v).lstrip("-").isdigit() else v) for k, v in row.items()
             if v not in (None, "", "0") and k not in _ITEM_SHOWN and k not in ITEM_TRAITS and k not in PATH_LETTERS
             and not k.endswith("range")}
    if other:
        out["other_effects"] = other       # raw data columns (fixforge = forge cost reduction, siegebonus, ...)
    from ..constraints.knowledge.prices import forge_gems
    main, sec = forge_gems(_int(row.get("id")))
    if main.known and main.currency != "none":
        out["forge_gems"] = {main.currency: main.amount, **({sec.currency: sec.amount} if sec is not None and sec.known else {})}
    return out


def _site_scales(row: dict) -> str | None:
    """The scales a site pushes, in the game's words (Throne of Law: "Order 1"); None when it moves none."""
    from ..model.scales import scales_text
    return scales_text({k: _int(row.get(k)) for k in ("turmoil", "sloth", "cold", "death", "misfortune", "drain")},
                       skip_neutral=True) or None


# site columns that are bless effects for the nation that has claimed the throne (modding manual: #blessfireres ...;
# only thrones carry them; the user 2026-11-14: some thrones give bless effects when claimed)
SITE_BLESS = [("mor", "Morale {v:+d}"), ("att", "Attack {v:+d}"), ("def", "Defence {v:+d}"), ("str", "Strength {v:+d}"),
              ("prec", "Precision {v:+d}"), ("mr", "Magic resistance {v:+d}"), ("hp", "HP {v:+d}"),
              ("fireres", "Fire resistance {v:+d}"), ("coldres", "Cold resistance {v:+d}"),
              ("shockres", "Shock resistance {v:+d}"), ("poisonres", "Poison resistance {v:+d}"),
              ("undying", "Undying {v:+d}"), ("reinvigoration", "Reinvigoration {v:+d}"), ("darkvision", "Darkvision {v}"),
              ("aawe", "Animal awe {v:+d}"), ("awe", "Awe {v:+d}"), ("airshield", "Air shield {v}")]


def site_bless(row: dict) -> list[str]:
    """Bless effects a throne adds to the blessed units of the nation that claimed it."""
    if "throne" not in (row.get("name") or "").lower():
        return []
    return [fmt.format(v=_int(row.get(c))) for c, fmt in SITE_BLESS if _int(row.get(c))]


SITE_RECRUIT_COLS = tuple(f"mon{i}" for i in range(1, 6)) + tuple(f"com{i}" for i in range(1, 6))
SITE_HOME_COLS = tuple(f"hmon{i}" for i in range(1, 6)) + tuple(f"hcom{i}" for i in range(1, 6))
SITE_NATIONAL_COLS = ("natmon", "natcom")


def sites_offering(uid: int) -> list[dict]:
    """Magic sites whose owner can recruit this unit (asph1: Crystal Mage 340 at The Crystal Throne 1362)."""
    out = []
    for sid, s in STATIC.sites.items():
        for cols, who in ((SITE_RECRUIT_COLS, "any owner"), (SITE_HOME_COLS, "the nation that starts with the site"),
                          (SITE_NATIONAL_COLS, None)):
            if any(_int(s.get(c)) == uid for c in cols):
                if who is None:
                    nid = _int(s.get("nationalrecruits"))
                    who = f"{STATIC.nation_name(nid) or 'nation ' + str(nid)} only"
                out.append({"id": sid, "name": s.get("name"), "for": who})
                break
    return out


def decode_site(row: dict) -> dict:
    gems = {p: _int(row.get(c)) for p, c in zip(PATHS, PATH_COLS[:9]) if _int(row.get(c))}
    pi = _int(row.get("path"), -1)
    out = {"id": _int(row.get("id")), "name": row.get("name"), "path": PATHS[pi] if 0 <= pi < len(PATHS) else row.get("path"),
           "search_level": _int(row.get("level")), "rarity": _int(row.get("rarity")), "gems_per_month": gems,
           "gold": _int(row.get("gold")) or None, "resources": _int(row.get("res")) or None, "supply": _int(row.get("sup")) or None,
           "unrest": _int(row.get("unr")) or None, "scales": _site_scales(row)}
    recruits = [_int(row.get(c)) for c in ("mon1", "mon2", "mon3", "mon4", "mon5", "com1", "com2", "com3", "com4", "com5") if _int(row.get(c))]
    if recruits:
        out["recruits"] = _names(STATIC.units, recruits)
    home = [_int(row.get(c)) for c in SITE_HOME_COLS if _int(row.get(c))]
    if home:
        out["recruits_start_nation"] = _names(STATIC.units, home)       # for the nation that starts with the site
    nat = [_int(row.get(c)) for c in SITE_NATIONAL_COLS if _int(row.get(c))]
    if nat:
        nid = _int(row.get("nationalrecruits"))
        out["recruits_national"] = {"nation": {"id": nid, "name": STATIC.nation_name(nid)}, "units": _names(STATIC.units, nat)}
    summons =[_int(row.get(c)) for c in ("sum1", "sum2", "sum3", "sum4") if _int(row.get(c))]
    if summons:
        out["summons"] = _names(STATIC.units, summons)
    bl = site_bless(row)
    if bl:
        out["bless_when_claimed"] = bl
    return out


def decode_nation(row: dict) -> dict:
    from ..constraints.knowledge import manual
    nid = _int(row.get("id"))
    rec = {bucket: _names(STATIC.units, ids) for bucket, ids in STATIC.nation_recruits(nid).items()}
    listed = {u["id"] for us in rec.values() for u in us}
    extra = [{"id": u["id"], "name": u["name"], "where": u.get("where") or "forts", "rec": u.get("rec"),
              "commander": bool(u.get("commander"))}
             for u in manual.units(nid) if u.get("id") is not None and u["id"] not in listed]
    if extra:
        rec["manual_only"] = extra     # e.g. capital-only commanders the data tables miss (Ktonian Necromancer)
    for bucket, units in rec.items():  # a site recruit: which site, and whether the nation starts with it
        if bucket.startswith("site"):
            for u in units:
                site = STATIC.national_site_of(nid, u["id"])
                if site:
                    u["site"] = site["name"]
                    u["where"] = ("the capital (a start site)" if site["start_site"] else
                                  "only where this magic site is found: rare, not in the capital")
    for units in rec.values():         # sacred units can be blessed; a priest (holy level) can cast the blessing
        for u in units:
            r = STATIC.units.get(u["id"]) or {}
            if _int(r.get("holy")) > 0 or _int(r.get("H")) > 0:
                u["sacred"] = True
            if _int(r.get("H")) > 0:
                u["priest"] = _int(r.get("H"))
    return {"id": nid, "name": row.get("name"), "epithet": row.get("epithet"), "era": _int(row.get("era")),
            "recruits": rec,
            "note": "fort lists apply in every fort; terrain and coast lists only in provinces of that terrain; "
                    "site recruits only where that magic site is: each entry's `where` says whether it is a start "
                    "site (the capital) or a site that has to be found"}


def decode_merc(row: dict) -> dict:
    return {"id": _int(row.get("id")), "name": row.get("name"), "boss": row.get("bossname"),
            "commander": STATIC.unit_name(_int(row.get("com"))), "unit": STATIC.unit_name(_int(row.get("unit"))),
            "units": _int(row.get("nrunits")), "min_pay": _int(row.get("minpay")), "level": _int(row.get("level"))}


def bless_needs(row: dict) -> str:
    """'F8 S4': the pretender's path levels a bless effect asks for (their sum is its cost in bless points)."""
    out = f"{row['path0']}{row['level0']}"
    return out + (f" {row['path1']}{row['level1']}" if row.get("path1") else "")


def bless_flags(row: dict) -> str:
    return ", ".join(k for k in ("incarnate", "passive", "stackable") if row.get(k) == "1")


def bless_short(row: dict, width: int = 90) -> str:
    """The game's text cut down for lists: its first sentence, or the numbers it gives in brackets."""
    text = row.get("text") or ""
    first = text.split(". ")[0].rstrip(".")
    for lead in ("Blessed units will ", "All sacred units will ", "Blessed units are ", "All sacred units are ",
                 "Attacks from blessed units will ", "Attack from blessed units will "):
        if first.startswith(lead):
            first = first[len(lead):]
            break
    if len(first) <= width:
        return first
    m = re.search(r"\((.*\d.*)\)", first)
    return m.group(1) if m else first[:width - 3] + "..."


def decode_bless(row: dict) -> dict:
    out = {"id": _int(row.get("id")), "name": row.get("name"), "needs": bless_needs(row), "cost": _int(row.get("cost")),
           "scale_needed": row.get("scales") or None, "incarnate": row.get("incarnate") == "1",
           "passive": row.get("passive") == "1", "stackable": row.get("stackable") == "1", "text": row.get("text") or None}
    notes = []
    if out["incarnate"]:
        notes.append("incarnate: works only while the pretender is awake and alive")
    if out["passive"]:
        notes.append("passive: sacred units have it all the time, no blessing needed")
    if out["stackable"]:
        notes.append("stackable: can be taken several times, each time for its cost")
    if out["scale_needed"]:
        notes.append("the scale is a requirement on the pretender's dominion design, it costs no bless points")
    out["notes"] = notes
    return {k: v for k, v in out.items() if v not in (None, [], False)}


DECODERS = {"bless": decode_bless, "unit": decode_unit, "spell": decode_spell, "item": decode_item, "site": decode_site, "nation": decode_nation, "merc": decode_merc}
