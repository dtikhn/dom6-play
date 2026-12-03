"""Pick units by type for `transfer` (`--type T --count N [--from unled|any|<cnr>]`), resolved to unit ids.

The ledger only ever stores concrete unit ids: the selection is resolved against the order-file state when the
order is recorded (and, in `orders apply`, against the state the earlier orders of the file leave behind).
"""
from __future__ import annotations

from ..model.commander_info import is_mount


class SelectError(ValueError):
    def __init__(self, code: str, message: str, hint: str = ""):
        super().__init__(message)
        self.code, self.message, self.hint = code, message, hint


ITEM_FROM_LAB = ("equip", "gift_item")


def _named_item(order: dict) -> bool:
    v = order.get("item")
    return order.get("kind") in ITEM_FROM_LAB + ("forge",) and isinstance(v, str) and not v.strip().lstrip("-").isdigit()


def _named_company(order: dict) -> bool:
    v = order.get("company")
    return order.get("kind") in ("merc_bid", "merc_cancel") and isinstance(v, str)


def _far_move(order: dict) -> bool:
    return order.get("kind") in ("move", "sneak") and order.get("via") is None and not order.get("direct")


def resolve_move(order: dict, gs, od=None) -> dict:
    """A move to a province that is not next door gets this month's stop (`via`): the neighbour on the shortest
    way over open borders. The host picks the later stops itself (RE_LOG E40)."""
    from ..constraints import Context
    from ..constraints.knowledge.routes import plan
    ctx = Context(gs, od)
    loc, end = ctx.location(order.get("cnr")), order.get("province")
    if ctx.map is None or loc is None or end == loc or not ctx.province_exists(end):
        return order
    if end in ctx.map.adjacent(loc):
        # next door, but behind a border nothing ever crosses: go round it, as for a far province (asph1 T19:
        # `move --to 54` was refused with BORDER_IMPASSABLE and the hint's `--via 50` then worked). Rivers and
        # passes are left to the rule: they open with the season and the way round can be long
        from ..constraints.knowledge.borders import crossing
        x = crossing(ctx, order["cnr"], loc, end)
        if not (x.verdict == "blocked" and x.border == "impassable"):
            return order
        r = plan(ctx, order["cnr"], loc, end)
        return {**order, "via": r.first} if r.path and r.first is not None else order
    r = plan(ctx, order["cnr"], loc, end)
    if not r.path:
        raise SelectError("NO_ROUTE", f"no way from {loc} to {end} over borders open this month: " + "; ".join(r.blocked),
                          "name this month's stop yourself with --via <province>, or --direct for a plain move the "
                          "whole way (only within the army's map move)")
    return {**order, "via": r.first}


def _named_research(order: dict) -> bool:
    """A research queue naming a spell (a legendary, level 9 spell) or a school in other letter case."""
    from ..fileformat.nation import SCHOOLS
    return order.get("kind") == "research_queue" and any(
        isinstance(s, str) and s not in SCHOOLS for s in order.get("schools") or [])


def resolve_research(order: dict) -> dict:
    """Spell names in a research queue become spell ids (RE_LOG E81: the queue takes a level 9 spell by id); an
    unknown word is left for the order check to report."""
    from ..fileformat.nation import SCHOOLS
    from ..model.research import resolve_entry
    return {**order, "schools": [resolve_entry(s, SCHOOLS) for s in order.get("schools") or []]}


def needs_resolution(order: dict) -> bool:
    if _named_item(order) or _named_company(order) or _far_move(order) or _named_research(order):
        return True
    return order.get("kind") == "transfer" and order.get("type") is not None and not order.get("units")


def resolve_item(order: dict, gs, od=None) -> dict:
    """`equip`/`gift` take the item from the lab, `forge` names any item: a name (or part of it) becomes the id."""
    from ..staticdata.loader import STATIC, search_names
    text = order["item"].strip()
    if order["kind"] in ITEM_FROM_LAB:
        lab = {i["id"]: {"name": i["name"] or f"item {i['id']}"} for i in (od or gs).lab_items()}
        hits = search_names(text, lab)
        where = "in the lab"
        listing = ", ".join(f"{i} {v['name']}" for i, v in lab.items()) or "the lab is empty"
    else:
        hits = search_names(text, STATIC.items)
        where, listing = "among the items", "`dom static search <words> --kind item`"
    exact = [h for h in hits if h[1].lower() == text.lower()]
    if len(exact) == 1 or len({n.lower() for _, n in hits}) == 1 and hits:
        return {**order, "item": (exact or hits)[0][0]}
    if not hits:
        raise SelectError("NO_SUCH_ITEM", f"no item named {text!r} {where}", f"items {where}: {listing}")
    raise SelectError("ITEM_AMBIGUOUS", f"{len(hits)} items {where} match {text!r}: "
                      + ", ".join(f"{i} {n}" for i, n in hits[:8]), "give the id or the full name")


def resolve_company(order: dict, gs) -> dict:
    """A mercenary company named by its index (as text) or by a name or part of it becomes its index."""
    from ..staticdata.loader import search_names
    text = order["company"].strip()
    if text.lstrip("-").isdigit():
        return {**order, "company": int(text)}
    rows = {m["index"]: {"name": m["name"]} for m in gs.mercenaries()}
    listing = ", ".join(f"{i} {r['name']}" for i, r in sorted(rows.items())) or "none this turn"
    hits = search_names(text, rows)
    exact = [h for h in hits if h[1].lower() == text.lower()]
    if len(exact) == 1 or len(hits) == 1:
        return {**order, "company": (exact or hits)[0][0]}
    if not hits:
        raise SelectError("NO_SUCH_COMPANY", f"no mercenary company named {text!r} this turn", f"companies: {listing}")
    raise SelectError("COMPANY_AMBIGUOUS", f"{len(hits)} companies match {text!r}: " + ", ".join(f"{i} {n}" for i, n in hits),
                      "give the index or more of the name")


def resolve(order: dict, gs, od=None) -> dict:
    """The order with `units` filled in from `type`/`count`/`from` (the selection keys removed), or a named item
    or mercenary company replaced by its id."""
    if not needs_resolution(order):
        return order
    if _named_research(order):
        return resolve_research(order)
    if _named_item(order):
        return resolve_item(order, gs, od)
    if _named_company(order):
        return resolve_company(order, gs)
    if _far_move(order):
        return resolve_move(order, gs, od)
    st = od or gs
    cmdrs = {c["cnr"]: c for c in st.commanders(own_only=True)}
    to = cmdrs.get(order.get("to"))
    if to is None or not to["unit"]:
        raise SelectError("NOT_OWN_COMMANDER", f"commander {order.get('to')} is not one of your commanders")
    loc = to["unit"]["location"]
    frm = str(order.get("from") or "unled")
    owner = {s["id"]: cnr for cnr, c in cmdrs.items() for s in c["squads"]}
    cmd_units = {c["unit"]["id"] for c in cmdrs.values() if c["unit"]}
    here = [u for u in st.units() if u["nation"] == gs.nation and u["location"] == loc and u["id"] not in cmd_units
            and not is_mount(u)]
    if frm == "unled":
        # a squad no commander of ours holds is unled too: a mercenary leader who left keeps his squad id on the
        # troops he led (hellenika2 T17: 24 Sacred Band Hoplites after the Farstrikers' captain went)
        pool = [u for u in here if u["squad"] in (None, -1) or u["squad"] not in owner]
    elif frm == "any":
        # with --squad, the receiver's other squads count too: a misfit in its squad 0 moves to squad 1
        # (hellenika_test T5: only the unled Barbarians moved, the one in squad 0 stayed with the slingers)
        target = next((s["id"] for s in to["squads"] if order.get("squad") is not None and s["index"] == int(order["squad"])), None)
        pool = [u for u in here if owner.get(u["squad"]) != to["cnr"]
                or (order.get("squad") is not None and u["squad"] != target)]
    else:
        try:
            src = int(frm)
        except ValueError as e:
            raise SelectError("BAD_ORDER", f"--from {frm!r}: use unled, any, or a commander number") from e
        pool = [u for u in here if owner.get(u["squad"]) == src]
    out = {k: v for k, v in order.items() if k not in ("type", "count", "from")}
    if order["type"] == "*":
        out["units"] = _all_unled(to, pool, here, owner, gs, od, loc)
        return out
    types = [str(x).strip() for x in (order["type"] if isinstance(order["type"], list) else [order["type"]])]
    names = {(u["type"]["name"] or "").lower() for u in here}
    picked: list[int] = []
    missing = []
    for t in types:
        if t.isdigit():
            # an id also stands for the types of the same name: weapon variants and population-specific ids (ulm60:
            # Black Plate Infantry is 68 or 72, Heavy Cavalry 19 or 21); the exact id is taken first
            from ..staticdata.loader import STATIC
            family = (STATIC.unit_name(int(t)) or "").lower()
            match = lambda u, t=t, family=family: u["type"]["id"] == int(t) or (family and (u["type"]["name"] or "").lower() == family)
        elif t.lower() in names:
            # a type's full name takes that type only: `Manikin` is not also `Harpy Manikin` (asph1 T16)
            match = lambda u, t=t: (u["type"]["name"] or "").lower() == t.lower()
        else:
            match = lambda u, t=t: t.lower() in (u["type"]["name"] or "").lower()
        cands = [u for u in pool if match(u) and u["id"] not in picked]
        cands.sort(key=lambda u: (t.isdigit() and u["type"]["id"] != int(t), u["id"]))
        count = order.get("count") or 1
        if count == "all":
            count = len(cands)
            if not cands:
                missing.append(t)
        count = int(count)
        if len(cands) < count:
            mine = sum(1 for u in here if match(u) and owner.get(u["squad"]) == to["cnr"] and u not in pool)
            raise SelectError("NOT_ENOUGH_UNITS", f"only {len(cands)} unit(s) of type {t} ({frm}) stand in province {loc} with "
                              f"commander {to['cnr']}; {count} asked" + (f" ({mine} more in its own squads)" if mine else ""),
                              "`dom show units --prov <p>` lists what is there; lower --count or use --from any (with "
                              "--squad N it also takes units out of the receiver's other squads)")
        picked += [u["id"] for u in cands[:count]]
    if not picked:
        mine = sum(1 for u in here if owner.get(u["squad"]) == to["cnr"] and u not in pool
                   and any(str(t).lower() in (u["type"]["name"] or "").lower() or str(t) == str(u["type"]["id"]) for t in types))
        raise SelectError("NOT_ENOUGH_UNITS", f"no unit of type {', '.join(types)} ({frm}) stands in province {loc} with "
                          f"commander {to['cnr']}" + (f" outside its own squads ({mine} in them)" if mine else ""),
                          "`dom show units --prov <p>` lists what is there; --from any takes units out of other "
                          "commanders' squads, and with --squad N out of the receiver's other squads too")
    out["units"] = picked
    return out


def _all_unled(to: dict, pool: list[dict], here: list[dict], owner: dict, gs, od, loc: int) -> list[int]:
    """`transfer --unled`: the unled units of the province, as many of each leadership kind as the commander can
    still lead. Mindless and other units are sorted into squads by the writer."""
    from collections import Counter
    from ..constraints import Context
    from ..model import commander_info as CI
    ctx = Context(gs, od)
    d = ctx.commander(to["cnr"])
    ldr = CI.leadership(d["unit"]["type"]["id"], ctx.magic(to["cnr"]).value,
                        [i["id"] for i in d["items"].values() if not i.get("inactive")], d["unit"].get("afflictions_mask") or 0,
                        ctx.bless_leadership)
    led = Counter(CI.needs(u["type"]["id"]) for u in here if owner.get(u["squad"]) == to["cnr"])
    out, left_out = [], Counter()
    for u in sorted(pool, key=lambda u: u["id"]):
        k = CI.needs(u["type"]["id"])
        if ldr.get(k, 0) > 0 and led[k] < ldr[k]:
            led[k] += 1
            out.append(u["id"])
        else:
            left_out[k] += 1
    if not out:
        why = ("no unit stands unled there" if not pool else
               "its leadership is used up or it has none of the kind needed: " +
               ", ".join(f"{n} needing {k} leadership (has {ldr.get(k, 0)}, leads {led[k]})" for k, n in left_out.items()))
        raise SelectError("NOT_ENOUGH_UNITS", f"commander {to['cnr']} in province {loc} can take no unled unit: {why}",
                          "`dom show units --prov <p>` lists what is there")
    return out
