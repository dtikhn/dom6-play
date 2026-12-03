"""Semantic validation of orders against the player's GameState.

The rules live in `dom_adapter.constraints` (one module per family, each rule
tagged with the evidence that the game enforces it). This module keeps the
entry points the CLI and the tests use and adds the one thing the rules cannot
do on their own: replaying a sequence through the writer so each order is
judged against the state the orders before it leave behind.

Errors block `dom write`; warnings are reported. A rule that rests on a
hypothesis only warns until an oracle fixture confirms it (`strict` promotes
those to errors). The host remains the final referee.
"""
from __future__ import annotations

from ..constraints import Context, Finding, check_order
from ..constraints.evidence import HYPOTHESIS
from ..constraints.finding import WARNING
from ..model.game import GameState

Problem = Finding   # the historical name


def validate_order(order: dict, gs: GameState, allow_unconfirmed: bool = False,
                   od: GameState | None = None, strict: bool = False) -> list[Problem]:
    """`gs` is the turn file; `od` (optional) the current .2h state, which knows
    about items, gems, gold and squads moved earlier this turn and is preferred for
    those checks."""
    return check_order(order, Context(gs, od), allow_unconfirmed=allow_unconfirmed, strict=strict)


def validate_all(orders: list[dict], gs: GameState, allow_unconfirmed: bool = False,
                 od: GameState | None = None, strict: bool = False) -> list[tuple[dict, list[Problem]]]:
    """Validate a sequence: each order is checked against the .2h state after the
    orders before it (when `od` is given), so an item equipped by order 1 can be
    handed on by order 2. The writer's own warnings (COST_DEFAULT, COST_UNKNOWN)
    are attached to the order that caused them."""
    # the turn file does not change while the list is checked: its views are built once, not once per order
    # (foxgame T92: 232 orders took 324 s, over the harness's 300 s tool limit)
    with gs.frozen():
        return _validate_all(orders, gs, allow_unconfirmed, od, strict)


def _validate_all(orders, gs, allow_unconfirmed, od, strict):
    from .apply import ApplyError, Editor
    out = []
    ed = Editor(od.doc.serialize(recompute_checksum=False), gs) if od is not None else None
    from contextlib import nullcontext
    from .select import SelectError, needs_resolution, resolve
    for o in orders:
        # the order file changes only when an order is applied: while one order is judged its views are built once
        with ed.od.frozen() if ed is not None else nullcontext():
            if needs_resolution(o):
                try:
                    r = resolve(o, gs, ed.od if ed else od)
                except SelectError as e:
                    out.append((o, [Finding(e.code, e.message, e.hint, rule="select")]))
                    continue
                if r is not o:
                    r = dict(r)
                    o.clear()
                    o.update(r)      # the caller records the resolved order (concrete unit ids, this month's stop)
            probs = validate_order(o, gs, allow_unconfirmed, ed.od if ed else None, strict)
        out.append((o, probs))
        if ed is not None and not any(p.is_error for p in probs):
            n = len(ed.warnings)
            try:
                ed.apply(o)
            except (ApplyError, KeyError, ValueError, TypeError) as e:      # a wrong type in a JSON order is an error, not a crash
                probs.append(Finding(getattr(e, "code", "APPLY_ERROR"), str(e), rule="apply"))
            for w in ed.warnings[n:]:
                probs.append(Finding(w["code"], w["message"], w.get("hint", ""), WARNING, w.get("evidence", HYPOTHESIS),
                                     rule="apply.cost", declared=WARNING))
    _storm_together(out)
    if ed is not None:
        _squads_at_the_end(out, ed.od)
    return out


def _squads_at_the_end(results: list[tuple[dict, list[Problem]]], od: GameState) -> None:
    """SQUAD_MORALE_PENALTY is judged on the squads the commander has after the whole list: a later `order merge`
    (or a transfer out) takes the warning away (ulm60 T26, T33, T38, T46)."""
    from ..model import commander_info as CI
    by = None
    for o, probs in results:
        for p in list(probs):
            if p.code != "SQUAD_MORALE_PENALTY":
                continue
            if by is None:
                by = {c["cnr"]: c for c in od.commanders(own_only=True)}
            c = by.get(o.get("to") if o.get("kind") == "transfer" else o.get("cnr"))
            if not c or not c.get("unit"):
                continue
            m = CI.squad_morale(c["unit"]["type"]["id"], len(c["squads"]))
            if m and m["squads"] <= m["squads_without_penalty"]:
                probs.remove(p)


def _storm_together(results: list[tuple[dict, list[Problem]]]) -> None:
    """STORM_ALONE is judged over the whole list: a commander that gets its storm order later in the same list
    does join (ulm60: 49 warnings, almost all for commanders named in the same call)."""
    storming = {o.get("cnr") for o, _ in results if o.get("kind") == "storm_castle"}
    for _, probs in results:
        for p in list(probs):
            if p.code != "STORM_ALONE":
                continue
            rest = [c for c in p.data.get("without_order", []) if c not in storming]
            if not rest:
                probs.remove(p)
            elif len(rest) != len(p.data["without_order"]):
                p.data["without_order"] = rest
                p.message = f"commanders {rest} in province {p.data.get('province')} do not have the storm order and will not join"
