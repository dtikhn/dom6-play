"""Become prophet (manual 6.3.0.19, 9.3.2): one prophet at a time, never the pretender."""
from __future__ import annotations

from ..evidence import HYPOTHESIS
from ..finding import err, warn
from ..knowledge.measured import rule_evidence
from ..registry import rule

PROPHET_CODE = 10


@rule("become_prophet", ("PROPHET_EXISTS", "PROPHET_DEAD", "PROPHET_IS_PRETENDER", "PROPHET_ALREADY"),
      evidence=rule_evidence("PROPHET_EXISTS", HYPOTHESIS), tags=("prophet",),
      sources=("manual 6.3.0.19: the one and only prophet; a new one only 6 months after the old one died",
               "unit status bits +15 prophet, +21 pretender (E18)", "host: measured/host_matrix.json PROPHET_EXISTS, PROPHET_IS_PRETENDER (E19)"))
def prophet(order: dict, ctx):
    """Only one prophet: none may exist and no other commander may be ordered to become one; the pretender cannot."""
    cnr = order["cnr"]
    out = []
    me = ctx.is_prophet(cnr)
    if me.value:
        out.append(warn("PROPHET_ALREADY", f"commander {cnr} already is the prophet", evidence=me.evidence))
        return out
    released = _released(ctx)
    for c in ctx.commanders:
        if c == cnr:
            continue
        p = ctx.is_prophet(c)
        if p.value and ctx.commander(c).get("status") == "dead":
            # foxgame T11-T21: the dead prophet #140 kept its flag; the game said "You can now appoint a new prophet"
            # at T16 and appointed one at T21. The turn file does not say when a prophet died.
            if not released:
                out.append(warn("PROPHET_DEAD", f"commander {c} ({ctx.commander(c)['name']}), the old prophet, is dead: a new "
                                "prophet is appointed only once the game says 'You can now appoint a new prophet' (about 6 "
                                "months after the death); before that the order is dropped", evidence=HYPOTHESIS))
        elif p.value:
            out.append(err("PROPHET_EXISTS", f"commander {c} ({ctx.commander(c)['name']}) is already the prophet", evidence=p.evidence))
        elif ctx.order_code(c) == PROPHET_CODE:
            out.append(err("PROPHET_EXISTS", f"commander {c} ({ctx.commander(c)['name']}) is already ordered to become the prophet this turn; "
                           "the host appoints only one", evidence=HYPOTHESIS))
    pt = ctx.is_pretender(cnr)
    if pt.value:
        out.append(err("PROPHET_IS_PRETENDER", "the pretender cannot be its own prophet", evidence=pt.evidence))
    return out


def _released(ctx) -> bool:
    """This turn's news says a new prophet may be appointed (the old one has been dead long enough)."""
    try:
        return any("You can now appoint a new prophet" in (m.get("text") or "") for m in ctx.gs.messages())
    except Exception:  # noqa: BLE001 - no message block
        return False
