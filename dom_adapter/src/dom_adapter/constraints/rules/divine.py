"""Priestly orders the cc35 host executed: claiming a throne, calling the god back, reanimating (RE_LOG E27)."""
from __future__ import annotations

from ..evidence import HYPOTHESIS
from ..finding import err
from ..registry import rule

REANIMATE = ("reanimate_ghouls", "reanimate_soulless", "reanimate_warriors", "reanimate_horsemen", "reanimate_lictors",
             "awaken_manikins")


@rule("claim_throne", ("NO_THRONE_HERE", "THRONE_NOT_OWN", "NOT_A_CLAIMANT"), evidence=HYPOTHESIS, tags=("divine",),
      sources=("manual 9.3.2: a throne can only be claimed by a pretender, prophet, or level 3 priest",
               "land throne_level (cc35 seats: unk_b0 = throne level, E27)",
               "cc35: the host executed claim_throne (69) three times: the Azure Dragon (pretender) twice, Agartha's "
               "prophet once", "E27: a non-claimant ordered to claim in a province without a throne: 'invalid host_order 69'"))
def claim_throne(order: dict, ctx):
    """The commander stands in a province of yours that holds a Throne of Ascension, and is the pretender, the
    prophet or a priest of level 3 or more."""
    out = []
    cnr = order["cnr"]
    loc = ctx.location(cnr)
    p = ctx.province(loc) if loc is not None and loc >= 0 else None
    if p is not None and not p.get("throne_level"):
        out.append(err("NO_THRONE_HERE", f"province {loc} {p['name']} holds no Throne of Ascension",
                       "`dom show thrones` lists every throne and who of yours can claim it"))   # E27 host, E42 GUI
    elif p is not None and p["owner"]["id"] != ctx.nation:
        out.append(err("THRONE_NOT_OWN", f"province {loc} is not yours: take it first", evidence=HYPOTHESIS))
    holy = ctx.magic(cnr).value.get("holy") or 0
    if not (ctx.is_pretender(cnr).value or ctx.is_prophet(cnr).value or holy >= 3):
        out.append(err("NOT_A_CLAIMANT", f"commander {cnr} is not the pretender, the prophet or a level-3 priest (holy {holy})",
                       "send the pretender or the prophet", evidence=HYPOTHESIS))
    return out


@rule("claim_throne", "CLAIM_FORT_ENEMY_HELD", tags=("divine",),
      sources=("E84 host probe: under an enemy fort the pretender's claim is refused ('nothing to be claimed here'); "
               "a level-3 priest's is proclaimed to everyone, then 'throne in 12 declaimed': the holder's claim is "
               "wiped and none is set (foxgame T40, T62: the same with High Inquisitors); a fort holder's claim "
               "stands for months with the field lost and goes when the fort is stormed",
               "user decision 2026-12-02: a throne is claimed only by the holder of its fort; the order is illegal "
               "otherwise (the priest case is a game bug) and the CLI refuses it"),
      name="divine.claim_fort")
def claim_fort(order: dict, ctx):
    """Only the holder of a throne province's fort claims its throne. Holding the field around an enemy fort is not
    enough: the pretender's claim is refused there, and a priest's is mishandled by the game (it wipes the holder's
    claim without setting yours and tells every nation you claimed it)."""
    loc = ctx.location(order["cnr"])
    p = ctx.province(loc) if loc is not None and loc >= 0 else None
    if p is None or not p.get("throne_level") or not p.get("fort_type"):
        return None
    holder = p.get("fort_owner")
    if holder == ctx.nation:
        return None
    from ...staticdata.loader import STATIC
    who = STATIC.nation_name(holder) or f"nation {holder}"
    return err("CLAIM_FORT_ENEMY_HELD",
               f"the fort at {loc} {p['name']} is held by {who}: a throne is claimed only by the holder of its fort",
               "take the fort first (storm it or starve it out), then claim; until it falls their claim stands. A claim "
               "order now is illegal: the game refuses the pretender's and mishandles a priest's")


@rule("call_god", ("NOT_A_PRIEST", "GOD_NOT_DEAD"), evidence=HYPOTHESIS, tags=("divine",),
      sources=("manual 4.1.7.2: each priest level on Call God adds a point; about 50 bring the dead pretender back",
               "cc35: the host executed call_god (14); the Wise Dragon returned on turn 10"))
def call_god(order: dict, ctx):
    """Only priests call the god back, and only while the pretender is dead."""
    out = []
    if not (ctx.magic(order["cnr"]).value.get("holy") or 0):
        out.append(err("NOT_A_PRIEST", f"commander {order['cnr']} is not a priest", evidence=HYPOTHESIS))
    alive = [c for c in ctx.commanders.values() if c["unit"] and c["unit"].get("pretender") and c.get("status") != "dead"
             and (c["unit"].get("location") if c["unit"].get("location") is not None else -1) >= 0]
    if alive:
        out.append(err("GOD_NOT_DEAD", f"your pretender #{alive[0]['cnr']} {alive[0]['name']} is alive and on the map",
                       evidence=HYPOTHESIS))
    return out


@rule(REANIMATE, "NOT_A_PRIEST", evidence=HYPOTHESIS, tags=("divine",),
      sources=("manual 6.3.0.15: an order of undead priests and some nations' units",
               "cc35: reanimate_warriors (23) executed by an Attendant of the Dead (H1) and a Servant of the Oracles (H2)"),
      name="divine.reanimate")
def reanimate(order: dict, ctx):
    """Reanimation is a priest's order."""
    if not (ctx.magic(order["cnr"]).value.get("holy") or 0):
        return err("NOT_A_PRIEST", f"commander {order['cnr']} is not a priest: only (undead) priests reanimate",
                   evidence=HYPOTHESIS)
    return None
