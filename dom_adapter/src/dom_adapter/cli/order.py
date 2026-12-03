"""`dom order ...` and `dom orders ...`: record orders in the ledger.

Every subcommand validates against the turn file and appends a JSON order
to `<trn>.orders.json`; `dom write` applies the ledger to the .2h.
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

from ..orders import ledger
from ..orders.types import COMMANDER_ORDERS, DEPTHS, FLANKS, FORMATIONS, OWN_STANCES, SCRIPT_ACTIONS, SQUAD_STANCES, TARGETS, GEM_PATHS, SCHOOLS
from ..orders.validate import validate_all, validate_order
from .output import CliError, emit
from .show import _state, _trn_path


def _current_2h_state(args, gs, replacing=()):
    """The .2h as it will look after the pending ledger orders: this turn's
    pristine base (see `dom write`) plus the ledger. Pending orders that one of `replacing` takes the place of are
    left out, so the new order is not judged against gems or gold its predecessor already took.

    Returns (state, warning): the state is None (validation falls back to the
    turn file alone) when the order file cannot be built or applied, and the
    warning says so, because gold, gems and items moved by earlier orders are
    then invisible to the checks."""
    from ..binio.cursor import Reader
    from ..fileformat.header import parse_header
    from ..fileformat.twoh import SynthError
    from ..orders.apply import ApplyError, apply_orders
    from .write import _base_2h, _state_of
    h2 = _trn_path(args).with_suffix(".2h")
    try:
        b = _base_2h(gs, h2, create=False) if h2.exists() else None
        if b is None or parse_header(Reader(b)).get("turn") != gs.turn:
            # missing or stale: validate against the file `dom init` would write
            from ..fileformat.twoh import build_2h
            b = build_2h(gs.doc).serialize()
        pending = ledger.load(_trn_path(args))
        todo = [o for o in pending["orders"] if not any(_replaces(n, o) for n in replacing)]             if pending.get("turn") == gs.turn else []
        if todo:
            b, _, _ = apply_orders(b, todo, gs)
        return _state_of(b, h2), None
    except (OSError, ValueError, KeyError, IndexError, TypeError, struct.error, ApplyError, SynthError) as e:
        return None, {"code": "STATE_FALLBACK", "message": f"order file state unavailable ({type(e).__name__}: {e}); "
                                                            "checked against the turn file only",
                      "hint": "gold, gems and items moved by earlier orders this turn are not counted; remove the failing "
                              "ledger order (`dom orders list`, `dom orders remove N`) or run `dom validate` for the full picture"}


def _replaces(new: dict, old: dict) -> bool:
    try:
        return ledger.same_slot(old, new)
    except (KeyError, TypeError):
        return False


def _warnings(probs, extra=None) -> list[dict]:
    out = [p.as_dict() for p in probs]
    if extra:
        out.append(extra)
    return out


def _tokens(values) -> list[str]:
    """The words of a list argument: commas and spaces both separate (`18,28 63` = `18 28 63` = `18,28,63`).
    foxgame: seats mixed the two often and got errors that pointed elsewhere."""
    vals = values if isinstance(values, (list, tuple)) else [values]
    return [t.strip() for v in vals for t in str(v).split(",") if t.strip()]


def _int_list(values, what: str = "commander number", example: str = "18,28,63 or 18 28 63") -> list[int]:
    """Numbers joined by commas or spaces, in order, without repeats."""
    out = []
    for t in _tokens(values):
        try:
            out.append(int(t))
        except ValueError:
            raise CliError("USAGE", f"{t!r} is not a {what}: give numbers joined by commas or spaces ({example})",
                           exit_code=2) from None
    if not out:
        raise CliError("USAGE", f"no {what} given", exit_code=2)
    return list(dict.fromkeys(out))


def _record_each(args, make) -> int:
    """One order per commander of `args.cnr` (a list): a single order goes the usual way, several are recorded
    together or not at all."""
    orders = [make(c) for c in args.cnr]
    if len(orders) == 1:
        return _record(args, orders[0])
    return _record_list(args, _state(args), orders)


def _target(o: dict) -> str:
    """What an order is about, in a few words: `to 31`, `spell 643`, `3 fire` ... (replacement warnings, `--brief`)."""
    from ..orders.idlist import compact_ids
    from ..orders.types import position_name
    k = o.get("kind")
    if k in ("move", "sneak"):
        return f"to {o.get('province')}" + (f" via {o['via']}" if o.get("via") is not None else "")
    parts = []
    if "spell" in o:
        parts.append(f"spell {o['spell']}" + (f" at {o['province']}" if o.get("province") else ""))
    elif "item" in o:
        parts.append(f"item {o['item']}")
    elif "unit" in o:
        parts.append(f"{o.get('count', 1)} x unit {o['unit']} in {o.get('province')}")
    elif k == "pd":
        parts.append(f"{o.get('levels')} levels in {o.get('province')}")
    elif "path" in o and "amount" in o:
        parts.append(f"{o['amount']} {o['path']}" + (f" to {o['to']}" if o.get("to") is not None else ""))
    elif k == "empower":
        parts.append(str(o.get("path")))
    elif k == "script":
        if o.get("slots") is not None:
            parts.append("slots " + (",".join(str(s) for s in o["slots"]) or "(empty)"))
        parts += [f"{w} {o[f]}" for w, f in (("default", "own_order"), ("target", "own_target")) if o.get(f) is not None]
    elif k == "placement" or (k == "squad" and ("x" in o or "y" in o)):
        if k == "squad":
            parts.append(f"squad {o.get('squad')}")
        parts.append(position_name(o.get("x"), o.get("y")))
    elif k == "squad":
        parts.append(f"squad {o.get('squad')} " + " ".join(f"{f}={o[f]}" for f in ("formation", "order", "target") if f in o))
    elif k == "research_queue":
        parts.append(" ".join(str(s) for s in o.get("schools") or []))
    elif "company" in o:
        parts.append(f"company {o['company']}" + (f" for {o['gold']} gold" if "gold" in o else ""))
    elif "nation" in o:
        parts.append(f"nation {o['nation']}")
    elif k in ("transfer", "split", "garrison"):
        if o.get("units"):
            parts.append(f"units {compact_ids(o['units'])}")
        elif o.get("type") is not None:
            parts.append(f"{o.get('count')} x type {o['type']}")
        if o.get("to") is not None:
            parts.append(f"to {o['to']}")
    elif k == "merge":
        parts.append(f"squad {o.get('squad')} into {o.get('into')}")
    elif k in ("give_item", "unequip"):
        parts.append(f"slot {o.get('slot')}" + (f" to {o['to']}" if o.get("to") is not None else ""))
    elif k == "build_fort" and o.get("fort_type") is not None:
        parts.append(f"type {o['fort_type']}")
    elif k == "conservative_gems":
        parts.append("on" if o.get("on") else "off")
    return " ".join(p for p in parts if p)


def _describe(o: dict) -> str:
    """`move to 31`, `research`, `gems 3 fire`: an order's kind and its main target."""
    t = _target(o)
    return f"{o.get('kind')} {t}" if t else str(o.get("kind"))


def _same(a: dict, b: dict) -> bool:
    return {k: v for k, v in a.items() if k != "created"} == {k: v for k, v in b.items() if k != "created"}


def _replaced_warning(old: dict, new: dict, merged: bool = False) -> dict:
    """ORDER_REPLACED: an earlier pending order that the new one took the place of (foxgame: 46 replacements, orders
    lost at T2 and T67-T69 because the reply showed them only in `data.replaced`)."""
    old = {k: v for k, v in old.items() if k != "created"}
    who = f"commander {old['cnr']}'s" if old.get("cnr") is not None else "the"
    w = {"code": "ORDER_REPLACED", "severity": "warning", "replaced": old}
    if _same(old, new):
        w.update(severity="info", message=f"{who} order {_describe(old)} was already pending, the same: it is kept once")
        return w
    if old.get("kind") in COMMANDER_ORDERS and new.get("kind") in COMMANDER_ORDERS:
        w["message"] = (f"{who} earlier order {_describe(old)} is replaced by {_describe(new)}: a commander has one "
                        "strategic order a month")
        w["hint"] = "to keep the earlier order, give it again; `dom orders list` shows what is pending"
    elif merged:
        w["message"] = (f"{who} earlier {old['kind']} order ({_target(old) or 'no fields'}) is merged into this one: "
                        f"the fields only the earlier one gave are kept")
    else:
        w["message"] = f"{who} earlier {_describe(old)} is replaced by {_describe(new)}"
        if old.get("kind") == "gems":
            w["hint"] = "a gems order is not added to an earlier one for the same commander and path: give the total"
    return w


def refuse_if_over(gs) -> None:
    """A finished game takes no orders (asph1 T53: the seat played on after its own victory)."""
    w = gs.winner()
    if w:
        raise CliError("GAME_OVER", f"the game is over: {w['name']} ({w['id']}) has won"
                       + (" - that is us" if w["ours"] else ""),
                       hint="nothing is recorded or written any more; there is no next turn to play", exit_code=3)


def besieged_moves(orders: list[dict], gs, od) -> tuple[list[dict], list[dict]]:
    """`move` out of an own besieged fort is against the game's rules (rule MOVE_BESIEGED). A commander that is
    stealthy and leads only stealthy units gets `sneak` instead; any other keeps its present order and stays.
    Returns (the orders to record, one warning per order changed or left out)."""
    if not any(o.get("kind") == "move" for o in orders):
        return orders, []
    from ..constraints import Context
    from ..constraints.knowledge.mapmove import mover
    from ..constraints.rules.siege import leaves_besieged_fort
    ctx = Context(gs, od)
    keep, warns = [], []
    for o in orders:
        f = leaves_besieged_fort(o, ctx) if o.get("kind") == "move" else None
        if f is None:
            keep.append(o)
            continue
        m = mover(ctx, o["cnr"])
        where = f"{f['id']} {f['name']}"
        if m is not None and m.stealthy:
            keep.append({**o, "kind": "sneak"})
            warns.append({"code": "MOVE_BESIEGED_SNEAK", "severity": "warning", "cnr": o["cnr"],
                          "message": f"commander {o['cnr']} is inside your besieged fort in {where}: a march out is "
                                     "not allowed there. It and its units are all stealthy, so the order was recorded "
                                     f"as `sneak` to {o.get('province')}",
                          "hint": "a sneaking army avoids battle and does not take a province; `dom order break_siege` "
                                  "fights the besiegers instead"})
        else:
            warns.append({"code": "MOVE_BESIEGED_STAYS", "severity": "warning", "cnr": o["cnr"],
                          "message": f"commander {o['cnr']} is inside your besieged fort in {where}: a march out is "
                                     "not allowed there and it cannot sneak (the commander or some of its units are "
                                     "not stealthy). NOT recorded: it keeps its present order and stays",
                          "hint": f"`dom order break_siege {o['cnr']}` sorties against the besiegers (every commander "
                                  "that should fight needs it); leave non-stealthy units behind to sneak"})
    return keep, warns


def _monthly_warnings(gs, od) -> list[dict]:
    """`end_turn`: gem pools that cannot renew the standing monthly rituals (report/brief.py monthly_shortfall)."""
    try:
        from ..constraints import Context
        from ..report.brief import monthly_shortfall
        return [{"code": "MONTHLY_SHORT", "severity": "warning", "path": s["path"],
                 "message": f"the {s['path']} pool is {s['pool']} after this turn's orders and {len(s['casters'])} monthly "
                            f"casts need {s['needed']} to renew at hosting (before the month's gem income): about "
                            f"{s['about_to_drop']} caster(s) fall back to defend with no message",
                 "hint": f"leave {s['short_by']} more {s['path']} gems unspent, or order the casts again next turn; "
                         f"casters: {' '.join(str(c) for c in s['casters'])}"} for s in monthly_shortfall(Context(gs, od))]
    except Exception:  # noqa: BLE001 - a convenience warning never blocks ending the turn
        return []


def _slots_that_are_commanders(order: dict, gs, probs) -> None:
    """`script 303 312` reads 312 as a spell (the first argument is the commander list): when a refused slot number
    is also one of your commanders, the hint says how to give several commanders (foxgame: "Contact Jorogumo is not
    among your known spells" for a seat that meant commanders 303 and 312)."""
    if order.get("kind") != "script":
        return
    bad = [p for p in probs if p.code in ("SPELL_NOT_KNOWN", "NO_SUCH_SPELL")]
    if not bad:
        return
    own = {c["cnr"] for c in gs.commanders(own_only=True)}
    hit = [s for s in order.get("slots") or [] if isinstance(s, int) and s in own]
    if hit:
        tip = (f"{', '.join(map(str, hit))} is also one of your commanders: the first argument is the commander list "
               f"(several joined by commas: `order script {order.get('cnr')},{hit[0]} ...`); the slots come after it")
        for p in bad:
            p.hint = tip


def _record(args, order: dict, extra=None) -> int:
    """Validate one order and record it. `extra(gs, od, order)` may add fields to the reply (od: the order file as
    the pending orders leave it, or None)."""
    from ..orders.select import SelectError, needs_resolution, resolve
    gs = _state(args)
    if not getattr(args, "check", False):
        refuse_if_over(gs)
    od, fallback = _current_2h_state(args, gs, [order])
    siege_warns: list[dict] = []
    if not getattr(args, "check", False):
        kept, siege_warns = besieged_moves([order], gs, od)
        if not kept:
            emit("order.add", {"order": order, "recorded": False, "pending": len(ledger.load(_trn_path(args))["orders"])},
                 warnings=siege_warns, game=gs.game_info(), pretty=args.pretty,
                 pretty_text="NOT recorded: " + siege_warns[0]["message"] + "\n")
            return 0
        order = kept[0]
        if order.get("kind") == "end_turn" and od is not None:
            siege_warns += _monthly_warnings(gs, od)
    if needs_resolution(order):
        try:
            order = resolve(order, gs, od)
        except SelectError as e:
            raise CliError(e.code, e.message, hint=e.hint, exit_code=3) from e
    probs = validate_order(order, gs, allow_unconfirmed=args.allow_unconfirmed, od=od, strict=getattr(args, "strict", False))
    _slots_that_are_commanders(order, gs, probs)
    errors = [p for p in probs if p.severity == "error"]
    if od is not None and not errors:
        # write it in memory on top of the pending orders: a writer error (a sixth squad, an empty slot ...) is
        # refused now, not found by `dom write` or a later command's STATE_FALLBACK (ai40 T41)
        from ..constraints.finding import Finding
        from ..orders.apply import ApplyError, Editor
        ed = Editor(od.doc.serialize(recompute_checksum=False), gs)
        try:
            ed.apply(dict(order))
        except (ApplyError, KeyError, ValueError) as e:
            f = Finding(getattr(e, "code", "APPLY_ERROR"), str(e), "the order file cannot take this order", rule="apply")
            probs.append(f)
            errors = [f]
        for w in ed.warnings:           # what the writer did differently from the order as given (a squad split)
            if w["code"] in ("SQUAD_MINDLESS_SPLIT", "SQUADS_BY_TYPE"):
                probs.append(Finding(w["code"], w["message"], w.get("hint", ""), "warning", w.get("evidence", "confirmed"),
                                     rule="apply", declared="warning"))
    desc = " ".join(f"{k}={v}" for k, v in order.items() if k != "kind")
    if getattr(args, "check", False):
        data = {"order": order, "ok": not errors, "findings": [p.as_dict() for p in probs]}
        emit("order.check", data, warnings=[fallback] if fallback else None, game=gs.game_info(), pretty=args.pretty,
             pretty_text=f"{'ok' if not errors else 'blocked'}: {order['kind']} {desc}\n" +
                         "".join(f"  {p.severity} {p.code} [{p.evidence}]: {p.message}\n" for p in probs))
        return 0 if not errors else 3
    if errors:
        e = errors[0]
        raise CliError(e.code, e.message, hint=e.hint, exit_code=3,
                       details=[p.as_dict() for p in probs] if len(probs) > 1 else None)
    led = ledger.add(_trn_path(args), gs.turn, order)
    index = len(led["orders"]) - 1      # the ledger appends (after dropping an order it replaces)
    old = [{k: v for k, v in o.items() if k != "created"} for o in led.pop("replaced", [])]
    # always a list (empty when nothing was replaced); the orders after a dropped one moved up: indices are those of
    # `dom orders list`
    data = {"order": order, "index": index, "pending": len(led["orders"]), "replaced": old}
    recorded = {k: v for k, v in led["orders"][-1].items() if k != "created"}
    merged = bool(old) and order["kind"] in ("script", "squad") and recorded != order
    if merged:
        data["recorded"] = recorded     # merged with the earlier order for the same slot: the fields it gave are kept
    if extra is not None:
        data.update(extra(gs, od, order) or {})
    replaced_warns = [_replaced_warning(o, order, merged) for o in old]
    emit("order.add", data, warnings=siege_warns + replaced_warns + _warnings(probs, fallback), game=gs.game_info(),
         pretty=args.pretty, pretty_text=f"recorded {order['kind']} {desc} as #{index} ({len(led['orders'])} pending; "
                                         f"`dom orders remove {index}` removes it)\n" +
                                         "".join(f"  {w['message']}\n" for w in replaced_warns) +
                                         (f"  {data['note']}\n" if data.get("note") else ""))
    return 0


def _id_or_name(v: str) -> int | str:
    """An id stays an int; anything else is a name the order resolves when it is recorded (orders/select.py)."""
    try:
        return int(v)
    except ValueError:
        return v


class _Words(argparse.Action):
    """`forge 7 Dwarven Hammer`: the words of a name without quotes; a single number stays an id."""
    def __call__(self, parser, ns, values, option_string=None):
        setattr(ns, self.dest, _id_or_name(" ".join(values) if isinstance(values, list) else values))


def _int_or_name(v: str, table: dict[str, int]) -> int | str:
    try:
        return int(v)
    except ValueError:
        return v if v in table else v


def _script_slot(v: str) -> int | str:
    try:
        return int(v)
    except ValueError:
        return v


# ---- commander orders ---------------------------------------------------
def _cmd_march(kind: str):
    """`move <cnr> <province>` for one commander, `move <cnr> <cnr> ... --to <province>` for several (all recorded,
    or none). A province that is not next door becomes a multi-turn move (orders/select.py resolve_move)."""
    def f(args) -> int:
        usage = (f"`order {kind} <cnr> <province>`; several commanders: `order {kind} 18,28,63 <province>` or "
                 f"`order {kind} 18 28 63 --to <province>`")
        if args.to is None:
            # without --to the last argument is the province: the commanders before it as one comma list (a third
            # number with spaces could be a route as well as a commander, so it is refused)
            if len(args.cnr) != 2:
                raise CliError("USAGE", usage, exit_code=2)
            cnrs, province = _int_list(args.cnr[0]), _int_list(args.cnr[1], "province number", usage)
            if len(province) != 1:
                raise CliError("USAGE", f"one destination province, not {args.cnr[1]!r}: {usage}", exit_code=2)
            province = province[0]
        else:
            cnrs, province = _int_list(args.cnr), args.to
        if args.via is not None and args.direct:
            raise CliError("USAGE", "--via and --direct exclude each other", exit_code=2)
        orders = []
        for c in cnrs:
            o = {"kind": kind, "cnr": c, "province": province}
            if args.via is not None:
                o["via"] = args.via
            if args.direct:
                o["direct"] = True
            orders.append(o)
        if len(orders) == 1:
            return _record(args, orders[0])
        return _record_list(args, _state(args), orders)
    return f


def cmd_simple(kind: str):
    """A commander order without parameters, for one commander or several (all recorded, or none)."""
    def f(args) -> int:
        cnrs = _int_list(args.cnr)
        if len(cnrs) == 1:
            return _record(args, {"kind": kind, "cnr": cnrs[0]})
        return _record_list(args, _state(args), [{"kind": kind, "cnr": c} for c in cnrs])
    return f


def cmd_empower(args) -> int:
    return _record(args, {"kind": "empower", "cnr": args.cnr, "path": args.path})


def cmd_fort(args) -> int:
    o = {"kind": "build_fort", "cnr": args.cnr}
    if args.type is not None:
        o["fort_type"] = args.type
    return _record(args, o)


def cmd_cast(args) -> int:
    o = {"kind": "monthly_ritual" if args.monthly else "cast_ritual", "cnr": args.cnr, "spell": args.spell}
    if args.province is not None:
        o["province"] = args.province
    if args.gems is not None:
        o["gems"] = args.gems
    return _record(args, o)


def cmd_forge(args) -> int:
    o = {"kind": "forge", "cnr": args.cnr, "item": args.item}
    if args.gems is not None:
        o["gems"] = args.gems
    return _record(args, o)


# ---- battle plan ----------------------------------------------------------
def cmd_script(args) -> int:
    """`script <cnr>[,<cnr>...] <slot> ...`: the first argument is the commander list (commas only), the slots after
    it are separated by commas or spaces (`script 303 312,313` = `script 303 312 313`). A commander list split by a
    space after a comma (`script 303, 312 ...`) is read as one list."""
    o = {"kind": "script"}
    head, rest = str(args.cnr), list(args.slots or [])
    while rest and (head.rstrip().endswith(",") or str(rest[0]).startswith(",")):
        head += "," + str(rest.pop(0))
    args.cnr = _int_list(head, example="303 or 303,312")
    slots = _tokens(rest)
    if slots:
        o["slots"] = [_script_slot(s) for s in slots]
    elif args.default is None and args.target is None:
        raise CliError("NOTHING_TO_SET", "give script slots, --default or --target", exit_code=2)
    if args.default is not None:
        o["own_order"] = _int_or_name(args.default, OWN_STANCES)
    if args.target is not None:
        o["own_target"] = _int_or_name(args.target, TARGETS)
    return _record_each(args, lambda c: {"kind": "script", "cnr": c, **{k: v for k, v in o.items() if k != "kind"}})


# words seats use for a depth that the game's names do not have
DEPTH_ALIASES = {"rear": "back", "rearmost": "back", "behind": "back", "centre": "middle", "center": "middle",
                 "mid": "middle", "forward": "front"}


def _depth_word(t) -> bool:
    from ..orders.types import position_xy
    if not isinstance(t, str) or t.lstrip("-").isdigit():
        return False
    try:
        position_xy(DEPTH_ALIASES.get(t.lower(), t), None)
        return True
    except KeyError:
        return False


def _flank_word(t) -> bool:
    from ..orders.types import position_xy
    if not isinstance(t, str) or t.lstrip("-").isdigit():
        return False
    try:
        position_xy(None, t)
        return True
    except KeyError:
        return False


def _position(depth: str | None, flank: str | None) -> tuple[int | None, int | None]:
    """`--position front --flank left` -> stored offsets. A number is taken as the raw offset."""
    from ..orders.types import position_xy
    out = []
    for value, axis, table in ((depth, 0, DEPTHS), (flank, 1, FLANKS)):
        if value is None:
            out.append(None)
            continue
        try:
            out.append(int(value))
            continue
        except ValueError:
            pass
        try:
            v = DEPTH_ALIASES.get(str(value).lower(), value) if axis == 0 else value
            out.append(position_xy(v if axis == 0 else None, v if axis == 1 else None)[axis])
        except KeyError:
            hint = f"one of {list(table)}"
            if axis == 1 and _depth_word(value):
                hint = (f"{value!r} is a position (how far forward), not a flank: one position, then a flank "
                        f"({list(FLANKS)}), e.g. `placement 18 back left` or `--position back --flank left`")
            elif axis == 0 and _flank_word(value):
                hint = (f"{value!r} is a flank, not a position: the position ({list(DEPTHS)}) comes first, e.g. "
                        f"`placement 18 middle {value}` or `--position middle --flank {value}`")
            raise CliError("BAD_POSITION", f"no {'position' if axis == 0 else 'flank'} {value!r}", hint=hint,
                           exit_code=2)
    return out[0], out[1]


PLACEMENT_USAGE = ("`order placement <cnr> <position> [flank]`: the commanders first (several joined by commas or "
                   "spaces), then a position word and an optional flank, e.g. `placement 154 back`, "
                   "`placement 154,246 back left`, `placement 154 246 front right`; raw offsets only after a single "
                   "commander argument: `placement 154 -12 0`")


def _placement_words(words: list[str]) -> tuple[list[int], str, str | None]:
    """`placement` arguments -> (commanders, depth, flank). A position word ends the commander list, so
    `placement 154 246 back` is two commanders at the back (foxgame: it was read as depth 246, flank "back").
    Without a position word the first argument (one commander or a comma list) is followed by raw offsets."""
    toks = _tokens(words)
    i = next((k for k, t in enumerate(toks) if _depth_word(t)), None)
    if i is not None:
        if i == 0:
            raise CliError("USAGE", f"no commander before the position {toks[0]!r}: {PLACEMENT_USAGE}", exit_code=2)
        rest = toks[i + 1:]
        if len(rest) > 1:
            raise CliError("USAGE", f"after the position {toks[i]!r} only a flank may follow, not {' '.join(rest)!r}: "
                           f"{PLACEMENT_USAGE}", exit_code=2)
        return _int_list(toks[:i]), toks[i], (rest[0] if rest else None)
    first = _tokens(words[0])
    cnrs, rest = _int_list(first), toks[len(first):]
    if not rest:
        raise CliError("USAGE", f"no position given: {PLACEMENT_USAGE}", exit_code=2)
    if len(rest) > 2:
        raise CliError("USAGE", f"too many numbers ({' '.join(rest)}) and no position word: {PLACEMENT_USAGE}",
                       exit_code=2)
    if not rest[0].lstrip("-").isdigit() and not _flank_word(rest[0]):
        return cnrs, rest[0], (rest[1] if len(rest) > 1 else None)      # an unknown word: BAD_POSITION names it
    if _flank_word(rest[0]):
        raise CliError("USAGE", f"{rest[0]!r} is a flank and no position is given: {PLACEMENT_USAGE}", exit_code=2)
    x = int(rest[0])
    if not -13 <= x <= 12:
        raise CliError("USAGE", f"{x} is not a depth offset (-13..12) and no position word follows the commanders: "
                       f"for several commanders put the position after them, e.g. "
                       f"`placement {' '.join(map(str, cnrs))} {x} back`", hint=PLACEMENT_USAGE, exit_code=2)
    return cnrs, rest[0], (rest[1] if len(rest) > 1 else None)


def _in_box(x: int | None, y: int | None) -> None:
    """Raw offsets must stay inside the setup box: -13..12 is what the turn files hold (RE_LOG E37)."""
    for name, v in (("x", x), ("y", y)):
        if v is not None and not -13 <= v <= 12:
            raise CliError("BAD_POSITION", f"{name} {v} is outside the battlefield setup box (-13..12)",
                           hint=f"use --position {list(DEPTHS)} and --flank {list(FLANKS)}", exit_code=2)


def cmd_squad(args) -> int:
    o = {"kind": "squad", "cnr": args.cnr, "squad": args.squad}
    if args.formation is not None:
        o["formation"] = _int_or_name(args.formation, FORMATIONS)
    x, y = _position(args.position, args.flank)
    x = args.x if args.x is not None else x
    y = args.y if args.y is not None else y
    _in_box(x, y)
    if x is not None:
        o["x"] = x
    if y is not None:
        o["y"] = y
    if args.order is not None:
        o["order"] = _int_or_name(args.order, SQUAD_STANCES)
    if args.target is not None:
        o["target"] = _int_or_name(args.target, TARGETS)
    if len(o) == 3:
        raise CliError("NOTHING_TO_SET", "give at least one of --formation --position --flank --order --target", exit_code=2)
    return _record(args, o)


def cmd_placement(args) -> int:
    args.cnr, depth, flank = _placement_words(args.words)
    x, y = _position(depth, flank or "middle")
    _in_box(x, y)
    return _record_each(args, lambda c: {"kind": "placement", "cnr": c, "x": x, "y": y})


GEMS_USAGE = ("`order gems <cnr> <path> <amount>`; several commanders joined by commas or spaces: "
              "`order gems 18,28 fire 2` or `order gems 18 28 fire 2`")
GEMS_NOTE = ("the amount is taken from the lab on top of what the commander carried at the start of the turn (negative: "
             "given back to the lab). A second `order gems` for the same commander and path replaces this one, it is "
             "not added to it: give the whole amount to take this turn")


def _gems_words(words: list[str]) -> tuple[list[int], str, int]:
    toks = _tokens(words)
    at = [i for i, t in enumerate(toks) if t.lower() in GEM_PATHS]
    if len(at) != 1:
        raise CliError("USAGE", (f"no gem path among {' '.join(toks)!r}" if not at else "one gem path per order") +
                       f" (one of {', '.join(GEM_PATHS)}): {GEMS_USAGE}", exit_code=2)
    i = at[0]
    if i == 0 or len(toks) != i + 2:
        raise CliError("USAGE", GEMS_USAGE, exit_code=2)
    try:
        amount = int(toks[i + 1])
    except ValueError:
        raise CliError("USAGE", f"amount {toks[i + 1]!r} is not a number: {GEMS_USAGE}", exit_code=2) from None
    return _int_list(toks[:i]), toks[i].lower(), amount


def _gems_reply(gs, od, order: dict) -> dict:
    """What the commander will carry: what it has before this order (the turn file, plus gems passed by earlier
    pending orders) plus the amount (orders/apply.py Editor.gems adds the amount to the commander's gems)."""
    def held(st):
        return next(((c.get("gems") or {}).get(order["path"]) or 0 for c in st.commanders(own_only=True)
                     if c["cnr"] == order["cnr"]), 0)
    start = held(gs)
    before = held(od) if od is not None else start
    return {"note": GEMS_NOTE, "carried_at_turn_start": start, "carries_after": before + int(order["amount"])}


def cmd_gems(args) -> int:
    args.cnr, path, amount = _gems_words(args.words)
    make = lambda c: {"kind": "gems", "cnr": c, "path": path, "amount": amount}   # noqa: E731
    if len(args.cnr) == 1:
        return _record(args, make(args.cnr[0]), extra=_gems_reply)
    return _record_list(args, _state(args), [make(c) for c in args.cnr], extra={"note": GEMS_NOTE})


def cmd_setup(args) -> int:
    """Copy one commander's battle setup to others: script, own order and target, position, and carried gems."""
    gs = _state(args)
    od, _ = _current_2h_state(args, gs)
    by = {c["cnr"]: c for c in (od or gs).commanders(own_only=True)}
    start = {c["cnr"]: c for c in gs.commanders(own_only=True)}
    src = by.get(args.like)
    if src is None:
        raise CliError("NOT_OWN_COMMANDER", f"commander {args.like} is not one of your commanders", exit_code=3)
    b = src["battle"]
    # a code with no name (0: no order set, hellenika2 T19) is copied as the number it is
    raw = lambda v: int(v) if isinstance(v, str) and v.lstrip("-").isdigit() else v
    orders = []
    for c in _int_list(args.cnr):
        if c == args.like:
            continue
        orders.append({"kind": "script", "cnr": c, "slots": [s["id"] if isinstance(s, dict) else s for s in b["script"]],
                       "own_order": raw(b["own_order"]), "own_target": raw(b["own_target"])})
        orders.append({"kind": "placement", "cnr": c, "x": b["placement"][0], "y": b["placement"][1]})
        if not args.no_gems:
            have = (start.get(c) or {}).get("gems") or {}    # a gems order replaces the earlier one for the path
            for path, n in (src.get("gems") or {}).items():
                if n - (have.get(path) or 0) > 0:
                    orders.append({"kind": "gems", "cnr": c, "path": path, "amount": n - (have.get(path) or 0)})
    if not orders:
        raise CliError("NOTHING_TO_SET", "no commander to set up besides the model", exit_code=2)
    return _record_list(args, gs, orders)


def cmd_give_gems(args) -> int:
    return _record(args, {"kind": "give_gems", "cnr": args.cnr, "path": args.path, "amount": args.amount, "to": args.to})


def cmd_conservative(args) -> int:
    return _record(args, {"kind": "conservative_gems", "cnr": args.cnr, "on": not args.off})


# ---- items ----------------------------------------------------------------
def cmd_equip(args) -> int:
    o = {"kind": "equip", "cnr": args.cnr, "item": args.item}
    if args.slot:
        o["slot"] = args.slot
    return _record(args, o)


def cmd_unequip(args) -> int:
    return _record(args, {"kind": "unequip", "cnr": args.cnr, "slot": args.slot})


def cmd_give(args) -> int:
    return _record(args, {"kind": "give_item", "cnr": args.cnr, "slot": args.slot, "to": args.to})


# ---- squads / units -------------------------------------------------------
def _ids(tokens) -> list[int]:
    from ..orders.idlist import parse_ids
    try:
        return parse_ids(tokens or [])
    except ValueError as e:
        raise CliError("USAGE", f"unit ids: {e}", "give ids such as 4822 4825 or ranges such as 4822-4832", exit_code=2) from e


def _types(tokens) -> list[str]:
    """`--type Carrion Wolf` is one name of two words; `--type 313 715 4027` is three ids; a comma separates names:
    `--type Manikin, Carrion Wolf` (asph1 T7: `--type Carrion Wolf` was a usage error and the ids went into the
    notes for 30 turns)."""
    toks = [str(t) for t in (tokens if isinstance(tokens, list) else [tokens])]
    if all(t.strip(",").isdigit() for t in toks):
        out = [t.strip(",") for t in toks]
    else:
        out = [p.strip() for p in " ".join(toks).split(",")]
    out = [t for t in dict.fromkeys(out) if t]
    if not out:
        raise CliError("USAGE", "--type: a unit type id or name", exit_code=2)
    return out


def cmd_transfer(args) -> int:
    units = _ids(args.units)
    o = {"kind": "transfer", "units": units, "to": args.to}
    if args.unled:
        if units or args.type is not None:
            raise CliError("USAGE", "--unled takes every unled unit the commander can lead: no ids, no --type", exit_code=2)
        o = {"kind": "transfer", "to": args.to, "type": "*", "count": "all", "from": "unled"}
        if args.squad is None:
            # one squad per unit type: a squad that holds only that type, else a new one while a slot is free; the
            # rest join squad 0 (by kind)
            o["squad"] = 0
            o["by_type"] = True
    elif args.type is not None:
        if units:
            raise CliError("USAGE", "give unit ids or --type/--count, not both", exit_code=2)
        types = _types(args.type)
        default = "all" if len(types) > 1 else 1          # several types: all of each unless a count is given
        raw = default if args.count is None else args.count
        count = raw if raw == "all" else int(raw) if str(raw).isdigit() else 0
        if count != "all" and count < 1:
            raise CliError("USAGE", f"--count {args.count}: a number of 1 or more, or `all`", exit_code=2)
        o = {"kind": "transfer", "to": args.to, "type": types[0] if len(types) == 1 else types, "count": count,
             "from": args.from_}
        if args.squad is None:
            # join the receiver's squad of that type when it has one (hellenika_test2 T7: shamblers sent three times
            # made three squads and a morale penalty); else a new squad, as before
            o["by_type"] = True
    elif not units:
        raise CliError("USAGE", "give unit ids (ranges allowed), --type T --count N, or --unled", exit_code=2)
    if args.squad is not None:
        o["squad"] = args.squad
    return _record(args, o)


def cmd_split(args) -> int:
    return _record(args, {"kind": "split", "cnr": args.cnr, "units": _ids(args.units)})


def cmd_merge(args) -> int:
    return _record(args, {"kind": "merge", "cnr": args.cnr, "squad": args.squad, "into": args.into})


def cmd_garrison(args) -> int:
    return _record(args, {"kind": "garrison", "units": _ids(args.units)})


# ---- provinces ------------------------------------------------------------
def cmd_recruit(args) -> int:
    kind = "unrecruit" if args.remove else "recruit"
    want = {args.province: args.count}
    for t in _tokens(args.also or []):     # `34` takes --count, `34:5` its own count; commas or spaces between
        p, _, n = str(t).partition(":")
        if not p.isdigit() or (n and not n.isdigit()):
            raise CliError("USAGE", f"--also {t}: a province, or province:count (34:5)", exit_code=2)
        want.setdefault(int(p), int(n) if n else args.count)
    orders = [{"kind": kind, "province": p, "unit": args.unit, "count": n} for p, n in want.items()]
    if len(orders) == 1:
        return _record(args, orders[0])
    gs = _state(args)
    left_out: list[dict] = []
    if kind == "recruit" and not getattr(args, "check", False):
        orders, left_out = _what_gold_allows(args, gs, orders)
    return _record_list(args, gs, orders, extra_warnings=left_out)


def _what_gold_allows(args, gs, orders: list[dict]) -> tuple[list[dict], list[dict]]:
    """`recruit --also`: the entries that fit in the treasury, in the order given; the ones refused only for gold
    are left out with a warning (foxgame: the whole call was refused on NOT_ENOUGH_GOLD). Any other error leaves the
    list as it is, so the usual refusal names it."""
    od, _ = _current_2h_state(args, gs, orders)
    kept: list[dict] = []
    out: list[tuple[dict, object]] = []
    for o in orders:
        res = validate_all([dict(x) for x in kept + [o]], gs, allow_unconfirmed=args.allow_unconfirmed, od=od,
                           strict=getattr(args, "strict", False))
        errs = [p for p in res[-1][1] if p.severity == "error"]
        if errs and all(p.code == "NOT_ENOUGH_GOLD" for p in errs):
            out.append((o, errs[0]))
            continue
        if errs:
            return orders, []   # another fault: the whole list is refused with every error named, as before
        kept.append(o)
    if not out or not kept:
        return orders, []       # everything fits, or nothing does: the usual reply
    return kept, [{"code": "RECRUIT_LEFT_OUT", "severity": "warning",
                   "message": f"not queued for lack of gold: {o['count']} in province {o['province']} ({p.message})",
                   "hint": "the entries that fit are queued; free gold or queue fewer, then give this province again",
                   "province": o["province"], "count": o["count"]}
                  for o, p in out]


def cmd_pd(args) -> int:
    return _record(args, {"kind": "pd", "province": args.province, "levels": args.levels})


# ---- nation ---------------------------------------------------------------
def cmd_research(args) -> int:
    """Schools, spell ids, and spell names; an unquoted multi-word spell name (`Stellar Strike`) is one entry. Commas
    separate entries as spaces do (`fire,water` = `fire water`), and a comma also ends a spell name."""
    entries: list = []
    words: list[str] = []
    toks: list[str] = []
    for t in args.schools:
        parts = str(t).split(",")
        for j, part in enumerate(parts):
            if part.strip():
                toks.append(part.strip())
            if j < len(parts) - 1:
                toks.append(",")
    for tok in toks:
        if tok == ",":
            if words:
                entries.append(" ".join(words))
                words = []
            continue
        if tok.lstrip("-").isdigit() or tok.lower() in SCHOOLS:
            if words:
                entries.append(" ".join(words))
                words = []
            entries.append(int(tok) if tok.lstrip("-").isdigit() else tok.lower())
        else:
            words.append(tok)
    if words:
        entries.append(" ".join(words))
    return _record(args, {"kind": "research_queue", "schools": entries})


def cmd_message(args) -> int:
    return _record(args, {"kind": "message", "nation": args.nation, "text": args.text})


def cmd_gift(args) -> int:
    if args.gold is not None:
        return _record(args, {"kind": "gift_gold", "nation": args.nation, "amount": args.gold})
    if args.gems is not None:
        return _record(args, {"kind": "gift_gems", "nation": args.nation, "path": args.gems[0], "amount": int(args.gems[1])})
    if args.item is not None:
        return _record(args, {"kind": "gift_item", "nation": args.nation, "item": args.item})
    raise CliError("NOTHING_TO_GIVE", "give --gold N, --gems PATH N or --item ID", exit_code=2)


def cmd_alchemy(args) -> int:
    return _record(args, {"kind": "alchemy", "path": args.path, "amount": args.amount})


def cmd_merc(args) -> int:
    if args.cancel:
        if args.gold is not None or args.province is not None:
            raise CliError("USAGE", "--cancel takes only --company", exit_code=2)
        return _record(args, {"kind": "merc_cancel", "company": _id_or_name(args.company)})
    if args.gold is None:
        raise CliError("USAGE", "a bid needs --gold (and --province, except to renew your own company), or --cancel",
                       exit_code=2)
    # no province: a renewal (the GUI writes -2 and the company stays where it is); a new hire is refused by the rules
    return _record(args, {"kind": "merc_bid", "company": _id_or_name(args.company), "gold": args.gold,
                          "province": args.province if args.province is not None else -2})


def cmd_war(args) -> int:
    o = {"kind": "declare_war", "nation": args.nation}
    if args.text:
        o["text"] = args.text
    return _record(args, o)


def cmd_nap(args) -> int:
    kind = "nap_accept" if args.accept else "nap_decline" if args.decline else "nap"
    o = {"kind": kind, "nation": args.nation}
    if args.text:
        o["text"] = args.text
    return _record(args, o)


def cmd_end_turn(args) -> int:
    return _record(args, {"kind": "end_turn"})


# ---- ledger ---------------------------------------------------------------
def cmd_list(args) -> int:
    led = ledger.load(_trn_path(args))
    try:
        gs = _state(args)
        led["trn_turn"] = gs.turn
        led["stale"] = led.get("turn") is not None and led["turn"] != gs.turn
    except Exception:  # noqa: BLE001 - the ledger is listable without a readable trn
        pass
    if getattr(args, "brief", False):
        lines = [_brief_line(i, o) for i, o in enumerate(led["orders"])]
        data = {k: v for k, v in led.items() if k != "orders"}
        data.update(count=len(lines), orders=lines)
    else:
        lines = [f"{i}: " + " ".join(f"{k}={v}" for k, v in o.items() if k != "created") for i, o in enumerate(led["orders"])]
        data = led
    if led.get("stale"):
        lines = [f"STALE: ledger is for turn {led['turn']}, the turn file is turn {led['trn_turn']}"] + lines
    emit("orders.list", data, pretty=args.pretty, pretty_text="\n".join(lines) + "\n")
    return 0


def _brief_line(i: int, o: dict) -> str:
    """`3: move cnr=212 to 31`: index, kind, commander and the main target (`orders list --brief`)."""
    who = f" cnr={o['cnr']}" if o.get("cnr") is not None else ""
    t = _target(o)
    return f"{i}: {o.get('kind')}{who}" + (f" {t}" if t else "")


def cmd_clear(args) -> int:
    ledger.clear(_trn_path(args))
    emit("orders.clear", {"cleared": True}, pretty=args.pretty, pretty_text="cleared\n")
    return 0


def cmd_remove(args) -> int:
    p = _trn_path(args)
    led = ledger.load(p)
    if not 0 <= args.index < len(led["orders"]):
        raise CliError("NO_SUCH_ORDER", f"no order at index {args.index}", exit_code=3)
    gone = {k: v for k, v in led["orders"].pop(args.index).items() if k != "created"}
    ledger.save(p, led)
    # only the removed order and the count (foxgame: the whole ledger, 20-25 KB late in the game, came back each time)
    emit("orders.remove", {"removed": {"index": args.index, "order": gone}, "pending": len(led["orders"])},
         pretty=args.pretty,
         pretty_text=f"removed #{args.index}: {_describe(gone)} ({len(led['orders'])} pending; the orders after it "
                     f"moved up one: `dom orders list --brief`)\n")
    return 0


def cmd_apply(args) -> int:
    """Add orders from a JSON file: {"orders": [...]} or a bare list.

    The whole file is validated first (each order against the state left by
    the orders before it); nothing is recorded unless every order passes.
    """
    gs = _state(args)
    try:
        data = json.loads(sys.stdin.read() if args.file == "-" else Path(args.file).read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise CliError("BAD_ORDER", f"{args.file} is not valid JSON: {e}", exit_code=3) from e
    orders = data.get("orders") if isinstance(data, dict) else data
    if not isinstance(orders, list) or not all(isinstance(o, dict) for o in orders):
        raise CliError("BAD_ORDER", "expected {\"orders\": [...]} or a list of order objects", exit_code=3)
    return _record_list(args, gs, [_as_subcommand(x) for o in orders for x in _per_commander(o)])


def _per_commander(o: dict) -> list[dict]:
    """A JSON order whose `cnr` is a list (`[41, 58]`) or a comma string (`"41,58"`) is one order per commander, as
    the subcommands take several (foxgame: a list `cnr` crashed the rules with "unhashable type: 'list'"). A
    numeric string is the number. Anything else is left for the BAD_CNR rule to name."""
    c = o.get("cnr")
    if isinstance(c, str) and c.strip():
        parts = [t.strip() for t in c.replace(" ", ",").split(",") if t.strip()]
        if parts and all(t.lstrip("-").isdigit() for t in parts):
            c = [int(t) for t in parts] if len(parts) > 1 else int(parts[0])
    if isinstance(c, list):
        if c and all(isinstance(x, int) and not isinstance(x, bool) or isinstance(x, str) and x.strip().lstrip("-").isdigit()
                     for x in c):
            return [{**o, "cnr": int(x)} for x in dict.fromkeys(c)]
        return [o]
    return [{**o, "cnr": c}] if "cnr" in o else [o]


def _as_subcommand(o: dict) -> dict:
    """A JSON order takes the words the subcommands take: `index` for a squad, `position`/`flank` names for a squad
    or a commander's place, a recruit without `count` is one unit (srvtest T1, T2: two lists refused for these)."""
    o = dict(o)
    from ..constraints.rules.structural import INT_FIELDS
    for f in INT_FIELDS:                 # "33" is 33, as on the command line
        v = o.get(f)
        if isinstance(v, str) and v.strip().lstrip("-").isdigit():
            o[f] = int(v)
    if o.get("kind") == "cast":          # the subcommand's name (`order cast`); foxgame_test T3: a list refused for it
        o["kind"] = "monthly_ritual" if o.pop("monthly", False) else "cast_ritual"
    if o.get("kind") == "merc":          # the subcommand's name; hellenika_test2 T8: a list refused for it
        o["kind"] = "merc_cancel" if o.pop("cancel", False) else "merc_bid"
    kind = o.get("kind")
    if kind in ("gems", "give_gems") and "amount" not in o:     # hellenika_test2 T2: `n` refused
        for alias in ("n", "count", "gems"):
            if alias in o:
                o["amount"] = o.pop(alias)
                break
    if kind == "transfer" and not o.get("units"):
        # the subcommand's words (hellenika2 T15, T19: `"unled": true` refused as "transfer needs units")
        if o.pop("unled", False) and o.get("type") is None:
            o.update({"type": "*", "count": "all", "from": "unled"})
            if o.get("squad") is None:
                o.update({"squad": 0, "by_type": True})
        elif o.get("type") is not None and o.get("squad") is None and "by_type" not in o:
            o["by_type"] = True         # as `order transfer --type` without --squad: join that type's squad
    if kind == "script":
        # the subcommand's flags `--default` / `--target` (hellenika2 T27, T32: "default": "cast_spells" was dropped and
        # the commander fought on "attack")
        for word, key in (("default", "own_order"), ("target", "own_target")):
            if word in o and key not in o:
                o[key] = o.pop(word)
        # a spell id as a string ("938") is the spell (foxgame: BAD_SCRIPT "unknown script action '938'"); a comma
        # string is a list of slots, as on the command line
        slots = o.get("slots")
        if isinstance(slots, (str, int)):
            slots = _tokens(slots)
        if isinstance(slots, list):
            o["slots"] = [_script_slot(s.strip()) if isinstance(s, str) else s for s in slots]
    if kind == "squad" and "squad" not in o and "index" in o:
        o["squad"] = o.pop("index")
    if kind in ("squad", "placement") and ("position" in o or "flank" in o) and "x" not in o and "y" not in o:
        flank = o.pop("flank", None)
        x, y = _position(o.pop("position", None), flank or ("middle" if kind == "placement" else None))
        o.update({k: v for k, v in (("x", x), ("y", y)) if v is not None})
    if kind == "recruit" and "count" not in o:
        o["count"] = 1
    return o


def _add_many(trn: Path, turn: int, orders: list[dict]) -> tuple[dict, list[tuple[int, dict, dict, bool]], list[int]]:
    """`ledger.add_many`, keeping who replaced whom: (ledger, [(batch index, old order, new order, old was given
    earlier in this batch)], ledger indices of this batch's orders that remain)."""
    led = ledger.load(trn)
    if led.get("turn") != turn:
        led = {"turn": turn, "orders": []}
    mine: set[int] = set()          # ids of the ledger entries this batch added
    pairs = []
    for i, o in enumerate(orders):
        for d in ledger._insert(led, o):
            pairs.append((i, d, o, id(d) in mine))
        mine.add(id(led["orders"][-1]))
    ledger.save(trn, led)
    return led, pairs, [k for k, o in enumerate(led["orders"]) if id(o) in mine]


GROUP_FROM = 3      # a warning code raised by this many orders of one call is shown once (plans/17 A11)


def _group_repeats(warns: list[dict]) -> list[dict]:
    """One entry for a warning code that many orders of one call raise (foxgame: 34 STORM_ALONE for one storm, 832
    MOVE_MULTI_TURN over the game): the first message, the count and the order numbers. ORDER_REPLACED stays per
    order: each names a different order lost."""
    import re
    by: dict[str, list[dict]] = {}
    for w in warns:
        by.setdefault(w.get("code"), []).append(w)
    out, done = [], set()
    for w in warns:
        code = w.get("code")
        group = by[code]
        if code == "ORDER_REPLACED" or len(group) < GROUP_FROM:
            out.append(w)
            continue
        if code in done:
            continue
        done.add(code)
        idx = [int(m.group(1)) for x in group if (m := re.match(r"order (\d+): ", x.get("message") or ""))]
        out.append({**{k: v for k, v in w.items() if k != "message"},
                    "message": f"{len(group)} orders ({', '.join(map(str, idx)) or '...'}): "
                               + re.sub(r"^order \d+: ", "", w.get("message") or ""),
                    "count": len(group)})
    return out


def _record_list(args, gs, orders: list[dict], extra: dict | None = None, extra_warnings: list[dict] | None = None) -> int:
    """Validate a list of orders (each against the state the ones before it leave) and record all of them, or none.
    `extra` adds fields to the reply, `extra_warnings` warnings (made by the caller)."""
    if not getattr(args, "check", False):
        refuse_if_over(gs)
    od, fallback = _current_2h_state(args, gs, orders)
    siege_warns: list[dict] = list(extra_warnings or [])
    if not getattr(args, "check", False):
        orders, more = besieged_moves(orders, gs, od)
        siege_warns += more
        if not orders:
            emit("orders.apply", {"added": 0, "replaced": [], "pending": len(ledger.load(_trn_path(args))["orders"]), "indices": []},
                 warnings=siege_warns, game=gs.game_info(), pretty=args.pretty,
                 pretty_text="nothing recorded:\n" + "".join(f"  {w['message']}\n" for w in siege_warns))
            return 0
    results = validate_all(orders, gs, allow_unconfirmed=args.allow_unconfirmed, od=od, strict=getattr(args, "strict", False))
    for o, ps in results:
        _slots_that_are_commanders(o, gs, ps)
    errors = [(i, o, p) for i, (o, ps) in enumerate(results) for p in ps if p.severity == "error"]
    if getattr(args, "check", False):
        data = {"ok": not errors, "orders": [{"index": i, "order": o, "findings": [p.as_dict() for p in ps]} for i, (o, ps) in enumerate(results)]}
        emit("orders.check", data, warnings=[fallback] if fallback else None, game=gs.game_info(), pretty=args.pretty,
             pretty_text="".join(f"{i} {o['kind']}: " + ("ok" if not any(p.is_error for p in ps) else "blocked") + "\n" +
                                 "".join(f"  {p.severity} {p.code} [{p.evidence}]: {p.message}\n" for p in ps)
                                 for i, (o, ps) in enumerate(results)))
        return 0 if not errors else 3
    if errors:
        i, o, p = errors[0]
        detail = "; ".join(f"order {i} ({o.get('kind')}): {p.message}" for i, o, p in errors)
        raise CliError(p.code, detail, hint=p.hint or "nothing was recorded", exit_code=3,
                       details=[{"index": i, **p.as_dict()} for i, o, p in errors])
    warns = siege_warns + [{**p.as_dict(), "message": f"order {i}: {p.message}"} for i, (o, ps) in enumerate(results) for p in ps]
    if fallback:
        warns.append(fallback)
    led, pairs, indices = _add_many(_trn_path(args), gs.turn, orders)
    replaced = []
    for i, old, new, in_batch in pairs:
        old = {k: v for k, v in old.items() if k != "created"}
        replaced.append(old)
        w = _replaced_warning(old, new, merged=new.get("kind") in ("script", "squad"))
        w["message"] = f"order {i}: " + w["message"] + (" (given earlier in this list)" if in_batch else "")
        warns.append(w)
    data = {"added": len(orders), "replaced": replaced, "pending": len(led["orders"]), "indices": indices}
    data.update(extra or {})
    warns = _group_repeats(warns)
    emit("orders.apply", data, warnings=warns, game=gs.game_info(), pretty=args.pretty,
         pretty_text=f"added {len(orders)} orders ({len(replaced)} replaced, {len(led['orders'])} pending)\n" +
                     "".join(f"  {w['message']}\n" for w in warns if w.get("code") == "ORDER_REPLACED") +
                     (f"  {data['note']}\n" if data.get("note") else ""))
    return 0


SIMPLE_HELP = {
    "storm_castle": "assault the enemy fort you besiege (walls at 0); every commander that should join needs the order",
    "break_siege": "sortie from your besieged fort against the army outside",
    "blood_hunt": "hunt blood slaves in your own province every month until another order (any commander; odds grow "
                  "with the Blood level; unrest rises; the hunter carries the slaves)",
    "seduce": "seduce an enemy commander in a province that is not yours (units with Seduction; sneak in first)",
    "demolish_fort": "destroy your fort in this province when the turn is hosted (not while it is besieged)",
    "demolish_lab": "destroy the laboratory in this province when the turn is hosted",
    "defend": "stay and defend; also cancels the commander's current order",
    "hide": "Hide: a stealthy commander stays hidden where it is and takes no part in battles there",
    "auto_search": "Auto Search: the mage searches its province for magic sites, then walks on its own to provinces of "
                   "yours not yet searched at its levels, month after month; it goes back to defend when nothing is left",
    "assassinate": "assassinate an enemy commander in a province that is not yours (units with the Assassin ability; "
                   "sneak in first, without troops); the game picks the victim and the assassin fights it alone",
    "defend_castle": "Defend Castle: the game's name for defend inside a fort you hold. The same as `defend` to the "
                     "host: a commander inside a besieged fort helps repair the walls unless it has another order",
}


def _common(p) -> None:
    p.add_argument("--trn")
    p.add_argument("--game")
    p.add_argument("--nation-file")
    p.add_argument("--allow-unconfirmed", action="store_true", help="accept order kinds not yet confirmed with the game")
    p.add_argument("--check", action="store_true", help="validate only: report every finding, record nothing")
    p.add_argument("--strict", action="store_true", help="treat rules the game is only suspected to enforce as errors too")


def _flags_after(subparsers) -> None:
    """Accept --check, --strict and --allow-unconfirmed after the subcommand too (`order recruit 20 1354 --check`),
    where callers naturally put them; SUPPRESS keeps the value given before the subcommand."""
    import argparse
    for q in subparsers.choices.values():
        q.add_argument("--check", action="store_true", default=argparse.SUPPRESS, help="validate only: report every finding, record nothing")
        q.add_argument("--strict", action="store_true", default=argparse.SUPPRESS, help="rules the game is only suspected to enforce block too")
        q.add_argument("--allow-unconfirmed", action="store_true", default=argparse.SUPPRESS, help="accept order kinds not yet confirmed")


def register(sub) -> None:
    p = sub.add_parser("order", help="record an order for a commander, province or the nation")
    _common(p)
    s = p.add_subparsers(dest="order_cmd", required=True)

    for kind, text in (("move", "move to a province: `move <cnr> <province>`, or several commanders at once with "
                                "`move <cnr> <cnr> ... --to <province>`. A province that is not next door is fine: the "
                                "army goes one province this month and the game continues the march by itself, month "
                                "by month. Moving into a province you do not own IS the attack (there is no attack "
                                "order)"),
                       ("sneak", "move hidden (stealthy commanders without non-stealthy troops); arguments as for move")):
        m = s.add_parser(kind, help=text)
        m.add_argument("cnr", nargs="+", help="<cnr> <province> (several commanders joined by commas: 18,28 31), or "
                                              "with --to: the commanders, joined by commas or spaces")
        m.add_argument("--to", type=int, help="the destination, when several commanders are given")
        m.add_argument("--via", type=int, help="this month's stop on the way to a destination further off (default: "
                                               "the neighbour on the shortest way). A stop that is not next door "
                                               "works only within the army's map move")
        m.add_argument("--direct", action="store_true",
                       help="a plain move the whole way this month to a province that is not next door: only within "
                            "the army's map move (fast commanders, two plains provinces); the game drops the order "
                            "when it is too far")
        m.set_defaults(func=_cmd_march(kind))
    for kind, k in COMMANDER_ORDERS.items():
        if kind in ("move", "sneak", "cast_ritual", "monthly_ritual", "forge", "build_fort", "empower"):
            continue
        q = s.add_parser(kind, help=SIMPLE_HELP.get(kind) or f"order code {k.code} ({k.status})")
        q.add_argument("cnr", nargs="+", help="one commander, or several joined by commas or spaces: all are recorded "
                                              "or none")
        q.set_defaults(func=cmd_simple(kind))
    q = s.add_parser("empower", help="raise one magic path of a commander by a level, in a laboratory: 50 gems of the "
                                     "path for a first level, else 15 x the new level (blood: slaves); --check shows the cost")
    q.add_argument("cnr", type=int)
    q.add_argument("path", choices=GEM_PATHS)
    q.set_defaults(func=cmd_empower)
    q = s.add_parser("build_fort")
    q.add_argument("cnr", type=int)
    q.add_argument("--type", type=int, help="fort type to build (default: the next one this nation builds here, see `show buildable`)")
    q.set_defaults(func=cmd_fort)
    q = s.add_parser("cast", help="cast a ritual")
    q.add_argument("cnr", type=int)
    q.add_argument("spell", type=int, help="spell id (see `dom show spells`)")
    q.add_argument("--province", type=int, help="target province for province-targeted rituals")
    q.add_argument("--gems", type=int, help="gems to spend when the spell allows more than the minimum")
    q.add_argument("--monthly", action="store_true", help="repeat every month")
    q.set_defaults(func=cmd_cast)
    q = s.add_parser("forge", help="forge an item")
    q.add_argument("cnr", type=int)
    q.add_argument("item", nargs="+", action=_Words, help="item id or name, quotes not needed (see `dom static search <words> --kind item`)")
    q.add_argument("--gems", type=int, help="override the gem cost written to the file")
    q.set_defaults(func=cmd_forge)

    q = s.add_parser("setup", help="copy a commander's battle setup (script, own order and target, position, carried gems) "
                     "to other commanders in one call")
    q.add_argument("cnr", nargs="+", help="the commanders to set up: 18, or 18,28,63 or 18 28 63")
    q.add_argument("--like", type=int, required=True, help="the commander whose setup is copied")
    q.add_argument("--no-gems", action="store_true", help="do not take gems from the lab to match the model's")
    q.set_defaults(func=cmd_setup)
    q = s.add_parser("script", help="battle script: up to 5 slots, then the default order. The first argument is the "
                                    "commander, or several joined by commas (18,28,63); the slots follow, joined by "
                                    "commas or spaces: `script 303 312,313` or `script 303 312 313`")
    q.add_argument("cnr", help="commander, or several joined by commas (no spaces: a second number is a slot)")
    q.add_argument("slots", nargs="*", help=f"spell ids or {sorted(SCRIPT_ACTIONS)}, joined by commas or spaces")
    q.add_argument("--default", help=f"own battle order after the script: {sorted(OWN_STANCES)} or a code")
    q.add_argument("--target", help=f"own target: {sorted(TARGETS)} or a code")
    q.set_defaults(func=cmd_script)
    q = s.add_parser("squad", help="formation, starting position (front .. back, flank), battle order and target of one squad")
    q.add_argument("cnr", type=int)
    q.add_argument("squad", type=int, help="squad index from `dom show commander`")
    q.add_argument("--formation", help=f"{sorted(FORMATIONS)}")
    q.add_argument("--position", help=f"how far forward the squad starts: {list(DEPTHS)}")
    q.add_argument("--flank", help=f"which side: {list(FLANKS)} (left and right as the army faces the enemy)")
    q.add_argument("--x", type=int, help="raw depth offset instead of --position (-12 rear edge .. 12 front edge)")
    q.add_argument("--y", type=int, help="raw side offset instead of --flank (-12 .. 12)")
    q.add_argument("--order", help=f"{sorted(SQUAD_STANCES)}")
    q.add_argument("--target", help=f"{sorted(TARGETS)}")
    q.set_defaults(func=cmd_squad)
    q = s.add_parser("placement", help="where the commander itself starts the battle: `placement <cnr> <position> "
                                       "[flank]`. Several commanders joined by commas or spaces before the position "
                                       "word: `placement 154,246 back left` = `placement 154 246 back left`",
                     usage="dom order placement <cnr>[,<cnr> ...] <position> [flank] [--check]")
    q.add_argument("words", nargs="+", metavar="ARG",
                   help=f"the commanders, then how far forward: {list(DEPTHS)} (rear = back), then which side: "
                        f"{list(FLANKS)}, default middle. Raw offsets instead of words only after a single commander "
                        "argument: `placement 154 -12 0`")
    q.set_defaults(func=cmd_placement)
    q = s.add_parser("gems", help="take gems from the lab this turn (negative: give them back). The amount is ADDED to "
                                  "what the commander carried at the start of the turn; a second order for the same "
                                  "commander and path REPLACES the first (not added to it). Several commanders joined "
                                  "by commas or spaces, each takes the amount: `gems 18,28 fire 2` = `gems 18 28 fire 2`",
                     usage="dom order gems <cnr>[,<cnr> ...] <path> <amount> [--check]")
    q.add_argument("words", nargs="+", metavar="ARG",
                   help=f"the commanders, a gem path ({', '.join(GEM_PATHS)}) and the amount to take this turn")
    q.set_defaults(func=cmd_gems)
    q = s.add_parser("give_gems", help="hand carried gems to another commander in the same province")
    q.add_argument("cnr", type=int)
    q.add_argument("path", choices=GEM_PATHS)
    q.add_argument("amount", type=int)
    q.add_argument("to", type=int, help="receiving commander")
    q.set_defaults(func=cmd_give_gems)
    q = s.add_parser("change_shape", help="change a shapechanger into its other shape (a dragon pretender's wizard and "
                                          "dragon forms, a Sorgina's cat ...): done when the turn is hosted; not a "
                                          "commander order, so it goes along with move, research, cast. `show commander` "
                                          "lists it under special_orders when the commander can")
    q.add_argument("cnr", nargs="+", help="one commander, or several joined by commas or spaces: all are recorded or none")
    q.set_defaults(func=cmd_simple("change_shape"))
    q = s.add_parser("conservative_gems", help="toggle conservative gem usage")
    q.add_argument("cnr", type=int)
    q.add_argument("--off", action="store_true")
    q.set_defaults(func=cmd_conservative)

    q = s.add_parser("equip", help="take an item from the lab (id or name)")
    q.add_argument("cnr", type=int)
    q.add_argument("item", nargs="+", action=_Words, help="item id, or its name (or part of it) as the lab lists it; quotes not needed")
    q.add_argument("--slot", help="force a slot (hand1 hand2 head1 body feet misc1..3 ...)")
    q.set_defaults(func=cmd_equip)
    q = s.add_parser("unequip", help="put an item back into the lab")
    q.add_argument("cnr", type=int)
    q.add_argument("slot")
    q.set_defaults(func=cmd_unequip)
    q = s.add_parser("give_item", help="hand an item to another commander in the same province")
    q.add_argument("cnr", type=int)
    q.add_argument("slot")
    q.add_argument("to", type=int)
    q.set_defaults(func=cmd_give)

    q = s.add_parser("transfer", help="move units to another commander (new squad unless --squad); pick them by id "
                                      "(ranges allowed: 4822-4832), by type: --type T --count N [--from unled|any|CNR], "
                                      "or --unled for every unled unit there the commander can lead. Mindless units and "
                                      "others never share a squad: the misfits get a squad of their own")
    q.add_argument("to", type=int, help="receiving commander")
    q.add_argument("units", nargs="*", help="unit numbers or ranges, e.g. 4822-4832 4840")
    q.add_argument("--type", nargs="+",
                   help="instead of ids: a unit type id or name in the commander's province. Names may have several "
                        "words (--type Carrion Wolf); several types: ids (--type 313 715) or names with commas "
                        "(--type Manikin, Carrion Wolf). A name that is a type's full name takes only that type")
    q.add_argument("--count", default=None, help="with --type: how many units of each type (default 1; with several "
                                                 "types `all`), or `all`")
    q.add_argument("--unled", action="store_true",
                   help="every unit in the commander's province that is in no squad, as far as the commander's "
                        "leadership of each kind (troops, undead, magic beings) goes")
    q.add_argument("--from", dest="from_", default="unled",
                   help="with --type: take them from units outside any squad (unled, the default), from anyone but the "
                        "receiver (any), or from one commander's squads (its cnr)")
    q.add_argument("--squad", type=int, help="squad index of the receiving commander to join; an index it does not "
                                             "have makes a new squad")
    q.set_defaults(func=cmd_transfer)
    q = s.add_parser("split", help="move units into a new squad of the same commander")
    q.add_argument("cnr", type=int)
    q.add_argument("units", nargs="+", help="unit numbers or ranges")
    q.set_defaults(func=cmd_split)
    q = s.add_parser("merge", help="merge one squad into another of the same commander")
    q.add_argument("cnr", type=int)
    q.add_argument("squad", type=int)
    q.add_argument("into", type=int)
    q.set_defaults(func=cmd_merge)
    q = s.add_parser("garrison", help="remove units from their squad (province garrison)")
    q.add_argument("units", nargs="+", help="unit numbers or ranges")
    q.set_defaults(func=cmd_garrison)

    q = s.add_parser("recruit", help="queue units or a commander in a province; --also P[:N] ... queues the same in "
                                     "further provinces: the ones the gold allows are queued, in the order given, and "
                                     "a warning names the ones left out")
    q.add_argument("province", type=int)
    q.add_argument("unit", type=int, help="unit id")
    q.add_argument("--count", type=int, default=1)
    q.add_argument("--also", nargs="+", metavar="PROVINCE[:COUNT]",
                   help="further provinces that get the same unit: `34` with --count, `34:5` with its own count; "
                        "joined by spaces or commas")
    q.add_argument("--remove", action="store_true", help="remove from the queue instead")
    q.set_defaults(func=cmd_recruit)
    q = s.add_parser("pd", help="buy province defence levels")
    q.add_argument("province", type=int)
    q.add_argument("levels", type=int)
    q.set_defaults(func=cmd_pd)

    q = s.add_parser("research_queue", help="set the research queue (first entry is researched now); entries joined "
                     "by spaces or commas; level 9 is researched one spell at a time: give the spell's id")
    q.add_argument("schools", nargs="+", metavar="SCHOOL_OR_SPELL",
                   help=f"a school {SCHOOLS} (one entry = one level), or a level 9 (legendary) spell by id or exact "
                        "name: a school at level 8 (not construction) moves on only by its level 9 spells, one per "
                        "entry, 8100 points each; a school name there wastes the points (RE_LOG E81)")
    q.set_defaults(func=cmd_research)
    q = s.add_parser("message", help="send a message to another nation")
    q.add_argument("nation", type=int)
    q.add_argument("text")
    q.set_defaults(func=cmd_message)
    q = s.add_parser("gift", help="send gold, gems or an item to another nation")
    q.add_argument("nation", type=int)
    q.add_argument("--gold", type=int)
    q.add_argument("--gems", nargs=2, metavar=("PATH", "N"))
    q.add_argument("--item", nargs="+", action=_Words, help="lab item id or name")
    q.set_defaults(func=cmd_gift)
    q = s.add_parser("alchemy", help="turn an even number of gems of one path into half as many astral pearls (immediate, irreversible)")
    q.add_argument("path", help="gem path, not astral")
    q.add_argument("amount", type=int, help="gems to convert (even)")
    q.set_defaults(func=cmd_alchemy)
    q = s.add_parser("merc", help="bid for a mercenary company (the bid leaves the treasury now; a losing bid comes "
                                  "back), renew your own company in its last month (half price, no --province), "
                                  "or withdraw a bid with --cancel")
    q.add_argument("--company", required=True, nargs="+", action=_Words, help="index or name (part of it) from `dom show mercs`")
    q.add_argument("--gold", type=int, help="the bid: at least the company's asking price for your nation")
    q.add_argument("--province", type=int, help="your province where the company arrives if it wins; leave it out "
                                                 "to renew your own company in its last month (it stays where it is)")
    q.add_argument("--cancel", action="store_true", help="withdraw the bid on this company")
    q.set_defaults(func=cmd_merc)
    q = s.add_parser("nap", help="propose a non-aggression pact, or answer one with --accept / --decline")
    q.add_argument("nation", type=int)
    q.add_argument("--text")
    g = q.add_mutually_exclusive_group()
    g.add_argument("--accept", action="store_true", help="accept the pact this nation proposed (hypothesis encoding)")
    g.add_argument("--decline", action="store_true", help="decline the pact this nation proposed (hypothesis encoding)")
    q.set_defaults(func=cmd_nap)
    q = s.add_parser("war", help="declare war on a nation: a binding pact ends about 3 months after the declaration arrives")
    q.add_argument("nation", type=int)
    q.add_argument("--text")
    q.set_defaults(func=cmd_war)
    s.add_parser("end_turn", help="mark the turn as finished (the End Turn button)").set_defaults(func=cmd_end_turn)

    p2 = sub.add_parser("orders", help="list/clear pending orders")
    _common(p2)
    s2 = p2.add_subparsers(dest="orders_cmd", required=True)
    r = s2.add_parser("list", help="the pending orders (all fields; --brief: one line each)")
    r.add_argument("--brief", action="store_true", help="one line per order: index, kind, commander and main target")
    r.set_defaults(func=cmd_list)
    s2.add_parser("clear").set_defaults(func=cmd_clear)
    r = s2.add_parser("remove", help="remove one pending order by its index; replies with that order and the count left")
    r.add_argument("index", type=int)
    r.set_defaults(func=cmd_remove)
    r = s2.add_parser("apply", help="append orders from a JSON file, or from standard input with `-`")
    r.add_argument("file")
    r.set_defaults(func=cmd_apply)
    _flags_after(s)
    _flags_after(s2)
