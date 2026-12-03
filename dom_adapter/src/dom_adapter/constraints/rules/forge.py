"""Forging."""
from __future__ import annotations

from ...fileformat.kingdom import GEM_PATHS, PATH_LETTERS
from ...staticdata.loader import STATIC
from ..evidence import HYPOTHESIS, weakest
from ..finding import err
from ..knowledge.prices import forge_discount, forge_gems
from ..registry import rule
from .rituals import boosted_paths


@rule("forge", "NO_SUCH_ITEM", tags=("forge",))
def item_exists(order: dict, ctx):
    """The item id is in the data tables."""
    if STATIC.items.get(order["item"]) is None:
        return err("NO_SUCH_ITEM", f"item {order['item']} unknown")
    return None


def restricted_to(it: dict) -> set[int]:
    """Nations an item is restricted to (BaseI restricted1-6; mod #restricted); empty = every nation."""
    return {int(it[k]) for k in (f"restricted{i}" for i in range(1, 7)) if (it.get(k) or "").isdigit() and int(it[k])}


@rule("forge", "FORGE_RESTRICTED", tags=("forge",),
      sources=("modding manual #restricted: the item is restricted to this nation only (BaseI restricted1-6)",
               "hellenika T7: Heartland Convoy (T'ien Ch'i) and Astral Scholarch Mantle (Isphenople) offered to Makedon"))
def restricted(order: dict, ctx):
    """Another nation's national item cannot be forged."""
    it = STATIC.items.get(order["item"])
    nats = restricted_to(it) if it else set()
    if nats and ctx.nation not in nats:
        return err("FORGE_RESTRICTED", f"{it['name']} is restricted to {', '.join(dict.fromkeys(STATIC.nation_name(n) or str(n) for n in sorted(nats)))}",
                   "only those nations can forge it", evidence=HYPOTHESIS)
    return None


@rule("forge", "CONSTRUCTION_TOO_LOW", tags=("forge",), sources=("dom6inspector constlevel",))
def construction(order: dict, ctx):
    """Construction research must reach the item's level (`constlevel`: 1, 3, 5, 7, 9; 11 and more are unique
    or summoned items that cannot be forged). cc35: the Skull Staff is 5, as the manual says."""
    it = STATIC.items.get(order["item"])
    if it is None:
        return None
    try:
        lvl = int(it["constlevel"])
    except ValueError:
        return None
    if lvl >= 11:
        return err("CONSTRUCTION_TOO_LOW", f"{it['name']} cannot be forged (unique or summoned item)")
    if ctx.research.get("levels", {}).get("construction", 0) < lvl:
        return err("CONSTRUCTION_TOO_LOW", f"{it['name']} needs Construction {lvl}",
                   data={"needed": lvl, "have": ctx.research.get("levels", {}).get("construction", 0)})
    return None


@rule("forge", "FORGE_NEEDS_LAB", tags=("forge", "lab"),
      sources=("user 2026-11-08: every forge needs a lab", "host: measured/host_matrix.json FORGE_NEEDS_LAB (E19)"))
def lab(order: dict, ctx):
    """Items are forged only in a province with a laboratory."""
    loc = ctx.location(order["cnr"])
    f = ctx.facts(loc) if loc is not None else None
    if f is not None and f["lab"].value is False:
        return err("FORGE_NEEDS_LAB", f"commander {order['cnr']} is in province {loc}, which has no laboratory",
                   "move the mage to a province with a lab", evidence=f["lab"].evidence)
    return None


@rule("forge", ("NOT_ENOUGH_GEMS", "FORGE_PATH_TOO_LOW"), tags=("forge",),
      sources=("forge prices as the game screen shows them (user 2026-11-13, 2026-11-14): see knowledge.prices.forge_gems",
               "item path requirements (BaseI mainpath/mainlevel)"))
def gems_and_paths(order: dict, ctx):
    """The lab pool holds the forge gems of both paths, and the smith's magic (with boosters) reaches the item's paths."""
    it = STATIC.items.get(order["item"])
    if it is None:
        return None
    out = []
    d = ctx.commander(order["cnr"])
    disc, parts = forge_discount(((d or {}).get("unit") or {}).get("type", {}).get("id"),
                                 [i["id"] for i in ((d or {}).get("items") or {}).values() if not i.get("inactive")])
    main, sec = forge_gems(order["item"], disc, ctx.nation)
    for q, override in ((main, order.get("gems")), (sec, None)):
        if q is None or not q.known or q.currency not in GEM_PATHS:
            continue
        need = override if override is not None else q.amount
        have = ctx.gems_pool.get(q.currency, 0)
        if need > have:
            out.append(err("NOT_ENOUGH_GEMS", f"{it['name']} needs {need} {q.currency} gems, lab has {have}",
                           evidence=q.evidence, data={"gems": q.as_dict(), "pool": have}))
    lv, ev = boosted_paths(ctx, order["cnr"])
    short = []
    for p, l in (("mainpath", "mainlevel"), ("secondarypath", "secondarylevel")):
        path = PATH_LETTERS.get((it.get(p) or "").strip())
        try:
            level = int(it.get(l) or 0)
        except ValueError:
            level = 0
        if path and level and lv.get(path, 0) < level:
            short.append(f"{path} {level} (has {lv.get(path, 0)})")
    if short:
        out.append(err("FORGE_PATH_TOO_LOW", f"commander {order['cnr']} cannot forge {it['name']}: needs {', '.join(short)}",
                       evidence=weakest(HYPOTHESIS, ev)))
    return out
