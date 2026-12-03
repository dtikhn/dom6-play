"""Rituals (cast_ritual, monthly_ritual)."""
from __future__ import annotations

from ...fileformat.kingdom import GEM_PATHS
from ...staticdata import terrain as T
from ...staticdata.loader import STATIC
from ..evidence import CONFIRMED, HYPOTHESIS
from ..finding import err, warn
from ..knowledge import geography, spells
from ..knowledge.measured import rule_evidence
from ..knowledge.prices import ritual_gems
from ..registry import rule

RITUALS = ("cast_ritual", "monthly_ritual")


def _ok(order) -> bool:
    return spells.row(order["spell"]) is not None


@rule(RITUALS, "NO_SUCH_SPELL", tags=("ritual",))
def spell_exists(order: dict, ctx):
    """The spell id is in the data tables."""
    if not _ok(order):
        return err("NO_SUCH_SPELL", f"spell {order['spell']} unknown")
    return None


@rule(RITUALS, ("SPELL_NOT_KNOWN", "RITUAL_NOT_RITUAL"), tags=("ritual",), sources=("RE_LOG E12 known_spells", "effects_spells.ritual"))
def spell_known(order: dict, ctx):
    """The spell is researched (in the nation's known-spell list) and is a ritual, not a battle spell."""
    if not _ok(order):
        return None
    sp = spells.row(order["spell"])
    out = []
    if ctx.known_spells and order["spell"] not in ctx.known_spells:
        out.append(err("SPELL_NOT_KNOWN", f"{sp['name']} is not among your known spells", "see `dom show spells`"))
    if spells.is_ritual(order["spell"]) is False:
        out.append(err("RITUAL_NOT_RITUAL", f"{sp['name']} is a battle spell; it goes into a battle script, not a ritual order",
                       "`dom order script <cnr> <spell>`"))
    return out


@rule(RITUALS, "RITUAL_NEEDS_LAB", tags=("ritual", "lab"),
      sources=("user 2026-11-08: every ritual of every nation needs a lab", "manual 3.4.5, 8.5.2",
               "host: measured/host_matrix.json RITUAL_NEEDS_LAB (E19)"))
def lab(order: dict, ctx):
    """Rituals are cast only in a province with a laboratory."""
    loc = ctx.location(order["cnr"])
    f = ctx.facts(loc) if loc is not None else None
    if f is not None and f["lab"].value is False:
        return err("RITUAL_NEEDS_LAB", f"commander {order['cnr']} is in province {loc}, which has no laboratory",
                   "move the mage to a province with a lab, or build one", evidence=f["lab"].evidence)
    return None


@rule(RITUALS, ("NOT_ENOUGH_GEMS", "RITUAL_GEMS_BELOW_MIN"), tags=("ritual",),
      sources=("manual 8.5.2: gems come from the lab", "user 2026-11-08: the listed gem cost is the minimum"))
def gems(order: dict, ctx):
    """The lab pool holds the gems the ritual takes; at least the listed cost (more extends limited-duration rituals)."""
    if not _ok(order):
        return None
    q = ritual_gems(order["spell"], order.get("gems"))
    out = []
    base = spells.gem_cost(order["spell"])
    if order.get("gems") is not None and order["gems"] < base:
        out.append(err("RITUAL_GEMS_BELOW_MIN", f"{STATIC.spell_name(order['spell'])} needs at least {base} gems, {order['gems']} given",
                       data={"minimum": base}))
    if q.currency in GEM_PATHS and q.known:
        have = ctx.gems_pool.get(q.currency, 0)
        if q.amount > have:
            out.append(err("NOT_ENOUGH_GEMS", f"{STATIC.spell_name(order['spell'])} needs {q.amount} {q.currency} gems, lab has {have}",
                           data={"gems": q.as_dict(), "pool": have}))
    return out


def boosted_paths(ctx, cnr) -> tuple[dict, str]:
    """Commander path levels plus the unit's own magic boost (model/commander_info.unit_boost) and boosters from
    carried items (BaseI path columns)."""
    from ...model import commander_info as CI
    m = ctx.magic(cnr)
    c = ctx.commander(cnr)
    tid = ((((c or {}).get("unit") or {}).get("type")) or {}).get("id")
    lv = CI.boosted(tid, dict(m.value)) if tid is not None else dict(m.value)
    for it in (c or {}).get("items", {}).values():
        if it.get("inactive"):
            continue
        row = STATIC.items.get(it["id"]) or {}
        for letter, p in zip("FAWESDNGBH", GEM_PATHS + ("holy",)):
            try:
                b = int(row.get(letter) or 0)
            except ValueError:
                b = 0
            if b:
                lv[p] = lv.get(p, 0) + b
    return lv, m.evidence


@rule(RITUALS, "RITUAL_PATH_TOO_LOW", evidence=rule_evidence("RITUAL_PATH_TOO_LOW", HYPOTHESIS), tags=("ritual",),
      sources=("spells.csv path1/pathlevel1, path2/pathlevel2", "host: measured/host_matrix.json RITUAL_PATH_TOO_LOW (E19)"))
def paths(order: dict, ctx):
    """The caster's magic (with item boosters) reaches the spell's path levels."""
    if not _ok(order):
        return None
    lv, ev = boosted_paths(ctx, order["cnr"])
    short = [(p, n, lv.get(p, 0)) for p, n in spells.path_requirements(order["spell"]) if lv.get(p, 0) < n]
    if short:
        need = ", ".join(f"{p} {n} (has {h})" for p, n, h in short)
        return err("RITUAL_PATH_TOO_LOW", f"commander {order['cnr']} cannot cast {STATIC.spell_name(order['spell'])}: needs {need}",
                   evidence=ev, data={"needs": spells.path_requirements(order["spell"]), "has": lv})
    return None


RANGE_COLS = {"fire": ("firerange", "elementrange"), "air": ("elementrange",), "water": ("elementrange",), "earth": ("elementrange",),
              "astral": ("astralrange", "sorceryrange"), "death": ("sorceryrange",), "nature": ("naturerange", "sorceryrange"),
              "blood": ("sorceryrange",), "glamour": ()}


def range_bonus(ctx, cnr, spell) -> int:
    """Extra ritual range from the caster (BaseU *range columns) and carried items (BaseI <path>range). Hypothesis."""
    path = spells.primary_gem_path(spell)
    if path is None:
        return 0
    row = ctx.unit_row(cnr)

    def _i(r, k):
        try:
            return int(r.get(k) or 0)
        except ValueError:
            return 0
    bonus = sum(_i(row, k) for k in RANGE_COLS.get(path, ())) + _i(row, "allrange")
    for it in (ctx.commander(cnr) or {}).get("items", {}).values():
        if not it.get("inactive"):
            bonus += _i(STATIC.items.get(it["id"]) or {}, f"{path}range")
    return bonus


def reach(ctx, cnr, spell, targetable: bool = False) -> dict[int, int] | None:
    """Provinces within the ritual's range from the caster: province -> distance. None for unranged rituals.
    `targetable`: only those whose terrain the ritual may target (#onlygeodst 701, #nogeodst 704; foxgame: Flames
    from the Sky listed seas and caves it cannot hit)."""
    rng = spells.provrange(spell)
    loc = ctx.location(cnr)
    if rng is None or loc is None or ctx.map is None:
        return None
    total = rng + range_bonus(ctx, cnr, spell)
    out = geography.distances(ctx.neighbours, ctx.terrain_mask, loc, limit=total,
                              no_water=spells.attribute(spell, spells.ATTR_NO_WATER_TRACE) is not None,
                              no_land=spells.attribute(spell, spells.ATTR_NO_LAND_TRACE) is not None)
    if targetable and out:
        only, never = spells.attribute(spell, 701), spells.attribute(spell, 704)
        if only is not None or never is not None:
            out = {p: d for p, d in out.items()
                   if (only is None or ctx.terrain_mask(p) & _mask(only)) and not (never is not None and ctx.terrain_mask(p) & _mask(never))}
    return out


@rule(RITUALS, ("RITUAL_OUT_OF_RANGE", "RITUAL_TARGET_REQUIRED", "RITUAL_TARGET_IGNORED", "RITUAL_TARGET_NOT_OWN"), evidence=HYPOTHESIS,
      tags=("ritual",), sources=("attributes_by_spell 700 #provrange, 705 #nowatertrace, 706 #nolandtrace, 738 #onlyowndst",
                                 "manual chapter 16: Rng = range in number of provinces"))
def target(order: dict, ctx):
    """A ranged ritual needs a target within its range in provinces from the caster (plus the caster's and items'
    range bonuses); some may only target your own provinces; an unranged ritual takes no target."""
    if not _ok(order):
        return None
    spell, prov = order["spell"], order.get("province")
    rng = spells.provrange(spell)
    name = STATIC.spell_name(spell)
    if rng is None:
        if spells.acts_here(spell):
            loc = ctx.location(order["cnr"])
            if prov and prov != loc:
                return warn("RITUAL_TARGET_IGNORED", f"{name} acts on the caster's own province ({loc}); the target {prov} "
                            f"is not used", evidence=HYPOTHESIS)
            return None     # the writer names the caster's province itself (E77)
        if prov:
            return warn("RITUAL_TARGET_IGNORED", f"{name} has no province range; the target {prov} is ignored", evidence=HYPOTHESIS)
        return None
    if not prov:
        return warn("RITUAL_TARGET_REQUIRED", f"{name} targets a province within {rng}; give --province", evidence=HYPOTHESIS)
    out = []
    r = reach(ctx, order["cnr"], spell)
    if r is not None and prov not in r:
        bonus = range_bonus(ctx, order["cnr"], spell)
        loc = ctx.location(order["cnr"])
        full = geography.distance(ctx.neighbours, ctx.terrain_mask, loc, prov)
        out.append(err("RITUAL_OUT_OF_RANGE", f"province {prov} is {full if full is not None else 'not reachable'} provinces from the caster "
                       f"in {loc}; {name} reaches {rng + bonus}", f"`dom show castable {order['cnr']} --spell {spell}` lists the reachable provinces",
                       data={"distance": full, "range": rng, "bonus": bonus, "from": loc}))
    if spells.attribute(spell, spells.ATTR_OWN_TARGET) is not None:
        p = ctx.province(prov)
        if p is not None and p["owner"]["id"] != ctx.nation:
            out.append(err("RITUAL_TARGET_NOT_OWN", f"{name} can only target your own provinces; {prov} is not yours"))
    return out


TELEPORT_EFFECT = 19         # effects_info.csv "Teleport": the caster alone (77 Astral Travel takes its army along)


def effect_number(spell: int) -> int | None:
    r = spells.row(spell) or {}
    e = STATIC.spell_effects.get(_mask(r.get("effect_record_id"))) or {}
    return _mask(e.get("effect_number")) if e else None


@rule(RITUALS, "CAST_TELEPORT_ALONE", severity="warning", evidence=CONFIRMED, tags=("ritual",),
      sources=("RE_LOG E72: Hellenika's Geodetic Pathways (2974, a Teleport) took the pretender alone into an "
               "independent province, where it died in the battle", "effects_info.csv 19 Teleport"))
def teleport_alone(order: dict, ctx):
    """A Teleport ritual moves the caster without its troops: into a province that is not ours it fights the
    defenders alone."""
    if not _ok(order) or effect_number(order["spell"]) != TELEPORT_EFFECT or not order.get("province"):
        return None
    p = ctx.province(order["province"])
    if p is None or p["owner"]["id"] == ctx.nation:
        return None
    return warn("CAST_TELEPORT_ALONE", f"{STATIC.spell_name(order['spell'])} moves commander {order['cnr']} alone (its "
                f"troops stay) into province {order['province']}, which is not ours: it fights the defenders by itself",
                "teleport into your own province, or send an army to take the target first", evidence=CONFIRMED)


def _mask(v) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


@rule(RITUALS, ("RITUAL_NEEDS_FORT", "RITUAL_NEEDS_COAST", "RITUAL_NEEDS_SITE", "RITUAL_SOURCE_TERRAIN", "RITUAL_TARGET_TERRAIN"),
      evidence=HYPOTHESIS, tags=("ritual",),
      sources=("attributes_by_spell 701-704 (#onlygeodst, #onlygeosrc, #nogeosrc, #nogeodst), 711 site, 713 coast, 730 fort",))
def conditions(order: dict, ctx):
    """Casting conditions the data states: a fort, the coast or a site in the caster's province, allowed or forbidden
    terrain where the caster stands and where the ritual lands."""
    if not _ok(order):
        return None
    spell = order["spell"]
    name = STATIC.spell_name(spell)
    loc = ctx.location(order["cnr"])
    f = ctx.facts(loc) if loc is not None else None
    if f is None:
        return None
    out = []
    if spells.attribute(spell, spells.ATTR_FORT_ONLY) is not None and not f["fort"]:
        out.append(err("RITUAL_NEEDS_FORT", f"{name} can only be cast in a province with a fort; {loc} has none"))
    if spells.attribute(spell, spells.ATTR_COAST_ONLY) is not None and not f["coastal"]:
        out.append(err("RITUAL_NEEDS_COAST", f"{name} can only be cast from a coastal province; {loc} is not"))
    site = spells.attribute(spell, spells.ATTR_SITE_REQUIRED)
    if site is not None and _mask(site) not in f["site_ids"]:
        out.append(err("RITUAL_NEEDS_SITE", f"{name} needs the site {STATIC.site_name(_mask(site))} in the caster's province"))
    src_only, src_not = spells.attribute(spell, 702), spells.attribute(spell, 703)
    if src_only is not None and not f["terrain_mask"] & _mask(src_only):
        out.append(err("RITUAL_SOURCE_TERRAIN", f"{name} can only be cast from {', '.join(T.names(_mask(src_only)))}"))
    if src_not is not None and f["terrain_mask"] & _mask(src_not):
        out.append(err("RITUAL_SOURCE_TERRAIN", f"{name} cannot be cast from {', '.join(T.names(_mask(src_not)))}"))
    prov = order.get("province")
    if prov:
        tm = ctx.terrain_mask(prov)
        dst_only, dst_not = spells.attribute(spell, 701), spells.attribute(spell, 704)
        # a province never seen: only the sea, deep and cave bits of its map mask are sure (E53)
        unsure = 0 if ctx.terrain_known(prov) else T.DEALT
        if dst_only is not None and not tm & _mask(dst_only) and not _mask(dst_only) & unsure:
            out.append(err("RITUAL_TARGET_TERRAIN", f"{name} can only target {', '.join(T.names(_mask(dst_only)))}"))
        if dst_not is not None and tm & _mask(dst_not) & ~unsure:
            out.append(err("RITUAL_TARGET_TERRAIN", f"{name} cannot target {', '.join(T.names(_mask(dst_not)))}"))
    return out


@rule(RITUALS, "RITUAL_WATER", tags=("ritual", "sea"),
      sources=("effects_spells modifiers 'May Use Underwater' / 'Use Underwater Only' (manual ritual tables: UW, NUW; "
               "Summon Sea Lions 960 is UW)",
               "foxgame Ulm T58-T60: Sea Lions cast from a land lab, T71-T72: Mechanical Men cast at the sea lab 26: the "
               "gems were spent, nothing came, no message"))
def water(order: dict, ctx):
    """A ritual marked 'underwater only' is cast from a sea province, one without the underwater mark from land
    (the caster's province: where the laboratory is)."""
    if not _ok(order):
        return None
    loc = ctx.location(order["cnr"])
    f = ctx.facts(loc) if loc is not None else None
    if f is None:
        return None
    from ..knowledge.sea import spell_water
    w = spell_water(order["spell"])
    name = STATIC.spell_name(order["spell"])
    if w == "sea" and not f["underwater"]:
        return err("RITUAL_WATER", f"{name} can only be cast underwater; the caster stands in {loc} {f['name']}, on land",
                   "cast it from a laboratory in a sea province; otherwise the gems are spent and nothing comes")
    if w == "land" and f["underwater"]:
        return err("RITUAL_WATER", f"{name} cannot be cast underwater; the caster stands in the sea province {loc} "
                   f"{f['name']}", "cast it from a land laboratory; otherwise the gems are spent and nothing comes")
    return None


ATTR_ONLY_MNR = 731        # #onlymnr: only this monster type (negative: a monster tag) may cast the spell


@rule(RITUALS, "RITUAL_WRONG_CASTER", tags=("ritual",), evidence=HYPOTHESIS,
      sources=("attributes_by_spell 731 (#onlymnr): Katabasis, Epopteia, Taurobolium ... name their caster",
               "modding manual #onlymnr"))
def caster_type(order: dict, ctx):
    """A spell restricted to some monster types (#onlymnr) can only be cast by them."""
    spell = order["spell"]
    allowed = [int(v) for a, v in STATIC.spell_attributes.get(spell, []) if a == ATTR_ONLY_MNR and v.lstrip("-").isdigit()]
    if not allowed:
        return None
    c = ctx.commander(order["cnr"])
    tid = c["unit"]["type"]["id"] if c and c.get("unit") else None
    if tid is None or tid in allowed or any(a < 0 for a in allowed):
        return None           # a monster tag (negative) lists types the data does not name: not checked
    names = ", ".join(STATIC.unit_name(a) or str(a) for a in allowed)
    return err("RITUAL_WRONG_CASTER", f"{STATIC.spell_name(spell)} can only be cast by {names}; commander "
               f"{order['cnr']} is a {STATIC.unit_name(tid) or tid}")


@rule(RITUALS, "NO_SUCH_PROVINCE", tags=("ritual",))
def target_exists(order: dict, ctx):
    """A province target must exist in the turn file."""
    if not _ok(order):
        return None
    if order.get("province") is not None and not ctx.province_exists(order["province"]):
        return err("NO_SUCH_PROVINCE", f"target province {order['province']} not in the turn file")
    return None


GLOBAL_SLOTS = 5        # the game setting's usual value (3, 5, 7 or 9; manual p. 77); the setting itself is not decoded


@rule(RITUALS, ("GLOBAL_ALREADY_UP", "GLOBAL_SLOTS_FULL"), severity="warning", tags=("ritual", "global"),
      sources=("RE_LOG E51: Ulm cast Mother Oak twice; the second cast 'overpowered the previously existing Mother Oak "
               "and took its place' and its 50 gems were spent for nothing",
               "manual p. 77: a global of the same name is contested by the dispel mechanics (extra gems +1 each, caster "
               "levels above the requirement +5 each, plus dice); with every slot taken a new global contests a random "
               "one, our own included"))
def global_already_up(order: dict, ctx):
    """A global enchantment that is already in effect is not added a second time: the new cast contests the one
    that is up and, when it wins, takes its place. Over our own that only spends the gems again (host-confirmed).
    When every slot is taken (usually 5), a new global contests a randomly chosen one, which can be ours."""
    if not _ok(order) or not spells.is_global(order["spell"]):
        return None
    name = STATIC.spell_name(order["spell"])
    up = [e for e in ctx.gs.enchantments() if e.get("global")]
    for e in up:
        if e["spell"]["id"] != order["spell"]:
            continue
        owner = e.get("nation") or {}
        if owner.get("id") == ctx.nation:
            return warn("GLOBAL_ALREADY_UP", f"{name} is already in effect and ours: a second cast only replaces it and spends "
                        "the gems again", evidence=CONFIRMED, data={"spell": order["spell"], "owner": owner.get("id")})
        return warn("GLOBAL_ALREADY_UP", f"{name} is already in effect, cast by {owner.get('name')}: this cast must overpower it "
                    "(extra gems +1 each, caster levels above the requirement +5 each, plus dice) and can fail",
                    "add gems with --gems", evidence=HYPOTHESIS, data={"spell": order["spell"], "owner": owner.get("id")})
    if len(up) >= GLOBAL_SLOTS:
        ours = [e["spell"]["name"] for e in up if (e.get("nation") or {}).get("id") == ctx.nation]
        return warn("GLOBAL_SLOTS_FULL", f"{len(up)} global enchantments are in effect (the usual limit is {GLOBAL_SLOTS}): {name} must "
                    "overpower a randomly chosen one" + (f", which can be ours ({', '.join(ours)})" if ours else "") + " and can fail",
                    "`dom show enchantments` lists them", evidence=HYPOTHESIS, data={"spell": order["spell"], "in_effect": len(up)})
    return None


@rule(RITUALS, "GLOBAL_NO_EXTRA_GEMS", severity="warning", evidence=HYPOTHESIS, tags=("ritual", "global"),
      sources=("manual p. 77: the more gems a global is cast with, the harder it is to dispel; dispel mechanics +1 per extra "
               "gem, +5 per caster level above the requirement, plus dice; at most path level x 100 gems",))
def global_extra_gems(order: dict, ctx):
    """A global enchantment cast at its listed cost has no defence of its own against Dispel or a rival's cast: every
    gem above the minimum adds 1. A note, given only when the order adds none."""
    if not _ok(order) or not spells.is_global(order["spell"]):
        return None
    base = spells.gem_cost(order["spell"])
    if (order.get("gems") or base) > base:
        return None
    path = spells.primary_gem_path(order["spell"])
    level = (boosted_paths(ctx, order["cnr"])[0] or {}).get(path, 0) if ctx.commander(order["cnr"]) is not None else 0
    need = dict(spells.path_requirements(order["spell"])).get(path, 0)
    over = max(0, level - need)
    cap = f", up to {level * 100} in all for this caster" if level else ""
    return warn("GLOBAL_NO_EXTRA_GEMS", f"note: {STATIC.spell_name(order['spell'])} is cast with no extra gems: each gem above {base} adds "
                f"1 to its defence against Dispel and rival casts (now {over * 5} from the caster's levels){cap}",
                "`--gems N` sets the total", evidence=HYPOTHESIS, data={"minimum": base, "caster_bonus": over * 5, "max_gems": level * 100 or None})


def cord_spell(spell: int) -> bool:
    """The game's text for the spell names the astral cord (Astral Projection, Mind Hunt)."""
    d = STATIC.spell_descr.get(spell) or {}
    import re
    return re.search(r"\bcord\b", ((d.get("text") or "") + " " + (d.get("details") or "")).lower()) is not None


def astral_mages(nid: int) -> list[str]:
    """The nation's recruitable astral mages as 'Name S2' / 'Name S? (random)', strongest first."""
    from ...staticdata.decode import magic_of
    from ..knowledge.recruitment import national_units
    out = []
    for u in national_units(nid):
        row = STATIC.units.get(u) or {}
        fixed, random = magic_of(row)
        lvl = fixed.get("astral", 0)
        maybe = any("astral" in r["paths"] for r in random)
        if lvl or maybe:
            out.append((-(lvl + maybe), f"{row.get('name')} S{lvl}{'+' if maybe and lvl else ' (random pick)' if maybe else ''}"))
    return [t for _, t in sorted(set(out))]


@rule(RITUALS, "ASTRAL_CORD_RISK", severity="warning", tags=("ritual", "risk"),
      sources=("the game's spell text: the caster's mind and body are joined by a cord that unfriendly astral mages can "
               "detect and sever", "spell details: 'Astral cord detection chance = 40% * enemy mage's astral level'",
               "ulm60 T59: Odin, the pretender, cast Astral Projection at 45 and was feeble minded from T60"))
def astral_cord(order: dict, ctx):
    """Astral Projection and Mind Hunt send the caster's mind out on a cord. Every enemy astral mage in the target
    province has a 40% chance per astral level to detect and sever it, and the caster is then feeble minded: no
    spells, no research, no magic leadership. A warning; it names the pretender or the prophet when one casts."""
    if not _ok(order) or not cord_spell(order["spell"]):
        return None
    name = spells.row(order["spell"])["name"]
    prov = order.get("province")
    p = ctx.province(prov) if prov is not None else None
    owner = p["owner"]["id"] if p else None
    who = ""
    if owner is not None and owner != ctx.nation:
        if owner == 0:
            who = f" {prov} is independent: mages unknown."
        else:
            mages = astral_mages(owner)
            who = (f" {prov} belongs to {p['owner']['name']}, which recruits astral mages: {', '.join(mages[:3])}." if mages
                   else f" {prov} belongs to {p['owner']['name']}, which recruits no astral mage.")
    cnr = order["cnr"]
    vip = "pretender" if ctx.is_pretender(cnr).value else "prophet" if ctx.is_prophet(cnr).value else None
    msg = ((f"the caster is the {vip}: " if vip else "") + f"{name} can leave the caster feeble minded: each enemy astral mage "
           f"in the target province severs the cord at 40% per astral level.{who}")
    return warn("ASTRAL_CORD_RISK", msg, "use an expendable S1 mage" + (", not the " + vip if vip else ""), evidence=CONFIRMED,
                data={"spell": order["spell"], "province": prov, "owner": owner, "caster": vip or "mage"})
