"""Items and gems moving between the lab and commanders, and between commanders."""
from __future__ import annotations

from ...fileformat.commander import ITEM_SLOTS
from ...fileformat.kingdom import GEM_PATHS
from ..evidence import CONFIRMED, HYPOTHESIS
from ..finding import err, warn
from ..registry import rule


@rule("gems", ("BAD_PATH", "NOT_ENOUGH_GEMS"), tags=("gems",))
def gems(order: dict, ctx):
    """Taking gems needs them in the lab pool; returning them needs the commander to carry them."""
    path = order["path"]
    if path not in GEM_PATHS:
        return err("BAD_PATH", f"unknown path {path!r}", f"one of {GEM_PATHS}")
    amt = order["amount"]
    c = ctx.commander(order["cnr"])
    if amt > 0 and ctx.gems_pool.get(path, 0) < amt:
        return err("NOT_ENOUGH_GEMS", f"lab has {ctx.gems_pool.get(path, 0)} {path} gems")
    if amt < 0 and c["gems"].get(path, 0) < -amt:
        return err("NOT_ENOUGH_GEMS", f"commander carries {c['gems'].get(path, 0)} {path} gems")
    return None


@rule("gems", "GEMS_NEED_LAB", evidence=CONFIRMED, tags=("gems", "lab"),
      sources=("manual 3.4.5: labs enable transfer of gems from the national inventory",
               "user, game screen 2026-11-14: no gems from the pool without a lab; commanders in one province still pass them",
               "host: accepts it (E19 X8): a GUI rule the host does not police"))
def gems_lab(order: dict, ctx):
    """Gems move between the national pool and a commander only in a province with a laboratory."""
    loc = ctx.location(order["cnr"])
    f = ctx.facts(loc) if loc is not None else None
    if f is not None and f["lab"].value is False:
        # the host gives the gems anyway (host_matrix GEMS_NEED_LAB: accepted): never an error, whatever the lab bit
        return warn("GEMS_NEED_LAB", f"note: no laboratory in {loc}; the game's screen would not allow this, the host "
                    "carries it out (E19, ulm60 T15, T58)", evidence=CONFIRMED)
    return None


@rule("give_gems", ("BAD_PATH", "NOT_ENOUGH_GEMS", "NOT_OWN_COMMANDER", "NOT_SAME_PROVINCE"), tags=("gems",),
      sources=("user 2026-11-08: commanders pass gems only in the same province", "snapshot t21_31 (GUI commander-to-commander gems)",
               "host: accepts a pass across provinces (E19 X8): a GUI rule the host does not police"))
def give_gems(order: dict, ctx):
    """A commander hands carried gems to another of your commanders in the same province."""
    path, amt = order["path"], order["amount"]
    if path not in GEM_PATHS:
        return err("BAD_PATH", f"unknown path {path!r}", f"one of {GEM_PATHS}")
    out = []
    c, d = ctx.commander(order["cnr"]), ctx.commander(order["to"])
    if not isinstance(amt, int) or amt <= 0:
        out.append(err("BAD_AMOUNT", f"amount must be a positive number, got {amt!r}"))
    elif c["gems"].get(path, 0) < amt:
        out.append(err("NOT_ENOUGH_GEMS", f"commander {order['cnr']} carries {c['gems'].get(path, 0)} {path} gems"))
    if d is None:
        out.append(err("NOT_OWN_COMMANDER", f"commander {order['to']} is not one of your commanders"))
    elif c["unit"] and d["unit"] and c["unit"]["location"] != d["unit"]["location"]:
        out.append(err("NOT_SAME_PROVINCE", "both commanders must be in the same province",
                       "it happens now, before any move this turn: the province is where each stands at the start of "
                       "the turn (foxgame Ulm T42)",
                       data={"from": c["unit"]["location"], "to": d["unit"]["location"]}))
    return out


@rule("equip", "ITEM_NOT_IN_LAB", tags=("items",))
def equip(order: dict, ctx):
    """The item must be in the lab."""
    if order["item"] not in ctx.lab_items:
        return err("ITEM_NOT_IN_LAB", f"item {order['item']} is not in the lab", "see `dom show items`")
    return None


@rule(("unequip", "give_item"), ("BAD_SLOT", "SLOT_EMPTY", "NOT_OWN_COMMANDER", "NOT_SAME_PROVINCE"), tags=("items",),
      sources=("RE_LOG E12 t21_23", "user 2026-11-08: items pass only in the same province"))
def slot_and_receiver(order: dict, ctx):
    """The slot exists and holds an item; an item is handed only to your own commander in the same province."""
    c = ctx.commander(order["cnr"])
    out = []
    if order["slot"] not in ITEM_SLOTS:
        out.append(err("BAD_SLOT", f"unknown slot {order['slot']!r}", f"one of {sorted(ITEM_SLOTS)}"))
    elif order["slot"] not in c["items"]:
        out.append(err("SLOT_EMPTY", f"commander {c['cnr']} has nothing in {order['slot']}"))
    if order["kind"] == "give_item":
        d = ctx.commander(order["to"])
        if d is None:
            out.append(err("NOT_OWN_COMMANDER", f"commander {order['to']} is not one of your commanders"))
        elif c["unit"] and d["unit"] and c["unit"]["location"] != d["unit"]["location"]:
            out.append(err("NOT_SAME_PROVINCE", "both commanders must be in the same province",
                           "it happens now, before any move this turn: the province is where each stands at the start "
                           "of the turn (foxgame Ulm T42)",
                           data={"from": c["unit"]["location"], "to": d["unit"]["location"]}))
    return out
