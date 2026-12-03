"""Shape of an order: kind, confirmation status, parameters, ownership of the commander."""
from __future__ import annotations

from ...orders.types import COMMANDER_ORDERS, KINDS
from ..finding import err
from ..registry import GROUP_OWNERSHIP, GROUP_STRUCTURAL, rule


@rule("*", ("UNKNOWN_ORDER", "UNCONFIRMED_ORDER", "REFUTED_ORDER", "MISSING_PARAM", "BAD_CNR",
                "BAD_PARAM"), group=GROUP_STRUCTURAL,
      sources=("docs/MANUAL.md",))
def order_shape(order: dict, ctx):
    """The order kind exists, is confirmed with the game (or --allow-unconfirmed was given) and carries its parameters."""
    kind = KINDS.get(order.get("kind"))
    if not kind:
        return err("UNKNOWN_ORDER", f"unknown order kind {order.get('kind')!r}", f"one of {sorted(KINDS)}")
    out = []
    if kind.status == "refuted":
        return err("REFUTED_ORDER", f"order {kind.kind} does not do anything in this game version: {kind.note}",
                   "it is refused even with --allow-unconfirmed")
    if kind.status != "confirmed" and not ctx.allow_unconfirmed:
        out.append(err("UNCONFIRMED_ORDER", f"order {kind.kind} has not been confirmed with the game yet",
                       "pass --allow-unconfirmed to write it anyway"))
    for p in kind.params:
        if p not in order:
            out.append(err("MISSING_PARAM", f"order {kind.kind} needs {p}"))
    if kind.kind in COMMANDER_ORDERS and "cnr" not in order:
        out.append(err("MISSING_PARAM", f"order {kind.kind} needs cnr", "see `dom show commanders`"))
    if "cnr" in order and not _is_int(order["cnr"]):
        out.append(err("BAD_CNR", f"cnr must be one commander number, not {order['cnr']!r}",
                       "one order per commander; `dom orders apply` turns a list cnr into one order each"))
    for f in INT_FIELDS:
        v = order.get(f)
        if v is not None and not _is_int(v) and not (f == "count" and v == "all"):
            out.append(err("BAD_PARAM", f"{f} must be a whole number, not {v!r}",
                           f"see `dom order {kind.kind} --help`"))
    return out


# fields that are numbers in every order kind that has them (a JSON order with "province": "abc" was recorded and
# then broke every later command that builds the order file)
INT_FIELDS = ("province", "levels", "nation", "x", "y", "via", "unit", "spell", "squad", "into", "to", "amount", "gold",
              "count", "fort_type")


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


@rule("*", "NOT_OWN_COMMANDER", group=GROUP_OWNERSHIP)
def own_commander(order: dict, ctx):
    """`cnr` must be one of your commanders."""
    if "cnr" in order and ctx.commander(order["cnr"]) is None:
        return err("NOT_OWN_COMMANDER", f"commander {order.get('cnr')} is not one of your commanders", "see `dom show commanders`")
    return None


@rule("*", "COMMANDER_NOT_ON_MAP", group=GROUP_OWNERSHIP, sources=("docs/RE_LOG.md E21",))
def commander_on_map(order: dict, ctx):
    """A commander whose location is negative is not in any province (an imprisoned or dormant pretender that has not
    arrived, a dead pretender awaiting a call): the host rejects every order given to it (cc20: 11 rejections of one
    research order, lnr -7)."""
    if order.get("kind") in COMMANDER_ORDERS and "cnr" in order and ctx.commander(order["cnr"]) is not None:
        loc = ctx.location(order["cnr"])
        if loc is not None and loc < 0:
            c = ctx.commander(order["cnr"])
            if c.get("status") == "dead":
                return err("COMMANDER_NOT_ON_MAP", f"commander {order['cnr']} is dead (location {loc}, hit points "
                           f"{(c['unit'] or {}).get('hp')}): the host drops its orders",
                           "a dead pretender comes back through `call_god` priests; other dead commanders are gone",
                           data={"status": "dead", "location": loc})
            return err("COMMANDER_NOT_ON_MAP", f"commander {order['cnr']} is not in any province yet (location {loc}): "
                       "a dormant or imprisoned pretender that has not arrived; the host drops its orders",
                       "give it orders once it appears in a province", data={"status": "not_arrived", "location": loc})
    return None
