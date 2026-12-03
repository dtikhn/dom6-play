"""Storm castle and break siege (manual "Storm Castle", "Break Siege"; GUI snapshots ea t23, RE_LOG E31)."""
from __future__ import annotations

from ..evidence import CONFIRMED, HYPOTHESIS
from ..finding import err, warn
from ..knowledge import forts
from ..knowledge.measured import rule_evidence
from ..registry import GROUP_ADVISORY, rule

STORM_CODE = 31
DEFEND_CASTLE_CODE = 73


@rule("storm_castle", ("STORM_NO_ENEMY_FORT", "STORM_WALLS_UP"), evidence=CONFIRMED, tags=("siege",),
      sources=("manual Storm Castle: only available once the castle's defences are reduced to zero",
               "ea t23: Thymbraios in province 12 (ours, fort held by Muspelheim, walls 0) got order 31 (RE_LOG E31)",
               "user, game screen 2026-11-14: with walls above 0 Storm Castle is not in the order list"))
def storm(order: dict, ctx):
    """Storming needs a commander outside an enemy-held fort (you hold the province, another nation the fort)
    whose walls are down to 0."""
    cnr = order["cnr"]
    loc = ctx.location(cnr)
    f = ctx.facts(loc) if loc is not None else None
    if f is None:
        return None
    if not f["besieging"]:
        why = ("you hold this fort yourself" if f["fort"] and f["fort_owner"] == ctx.nation else
               "there is no fort here" if not f["fort"] else "you do not hold the province around the fort")
        hint = ("use `dom order break_siege` to sortie from a besieged fort" if f["besieged"] else
                "move the army into the fort's province first; the siege starts once you hold the province")
        return err("STORM_NO_ENEMY_FORT", f"commander {cnr} is in province {loc} {f['name']}: no enemy fort to storm ({why})",
                   hint, evidence=rule_evidence("STORM_NO_ENEMY_FORT", HYPOTHESIS), data={"province": loc})
    if f["walls"]:
        w = forts.walls(ctx.province(loc)) or {}
        return err("STORM_WALLS_UP", f"the walls of the fort in {loc} {f['name']} still stand ({f['walls']}"
                   + (f"/{w['max']}" if w.get("max") else "") + "): the game offers Storm Castle only at 0",
                   "keep besieging: the walls come down a little every month",
                   evidence=CONFIRMED, data={"province": loc, "walls": w or f["walls"]})
    return None


@rule("storm_castle", "STORM_ALONE", severity="warning", evidence=CONFIRMED, group=GROUP_ADVISORY, tags=("siege",),
      sources=("the order is per commander (ea t23: only Thymbraios' order byte changed)",))
def storm_alone(order: dict, ctx):
    """Only commanders that carry the order storm; the others stay outside."""
    cnr = order["cnr"]
    loc = ctx.location(cnr)
    f = ctx.facts(loc) if loc is not None else None
    if f is None or not f["besieging"]:
        return None
    rest = sorted(c for c, cmd in ctx.commanders.items() if c != cnr and cmd["unit"] and cmd["unit"]["location"] == loc
                  and cmd["order"]["code"] != STORM_CODE)
    if rest:
        return warn("STORM_ALONE", f"commanders {rest} in province {loc} do not have the storm order and will not join",
                    f"`dom order storm_castle {cnr} {' '.join(map(str, rest))}` orders them together",
                    data={"province": loc, "without_order": rest})
    return None


LAB_ORDERS = ("research", "cast_ritual", "monthly_ritual", "forge", "search_sites")


@rule(LAB_ORDERS, "FORT_ENEMY_HELD", evidence=CONFIRMED, tags=("siege", "lab", "ritual"),
      sources=("ulm60 T23: five research orders and one site search by commanders in province 11 (ours, fort held by "
               "C'tis, lab bit set) were rejected by the host (`invalid host_order 4` / `7`, myfort 0)",
               "user 2026-11-13: mages inside their own besieged fort research and cast rituals as usual"))
def enemy_fort(order: dict, ctx):
    """While another nation holds the fort of a province you own (you besiege it), its laboratory is not yours:
    research, rituals, forging and site searches by your commanders there are rejected. The reverse case is fine:
    commanders inside your own besieged fort research, cast rituals and forge as usual."""
    cnr = order["cnr"]
    loc = ctx.location(cnr)
    f = ctx.facts(loc) if loc is not None else None
    if f is None or not f["besieging"]:
        return None
    return err("FORT_ENEMY_HELD", f"commander {cnr} stands outside the fort of province {loc} {f['name']}, which another "
               f"nation holds: its lab is not yours, the host rejects {order['kind']} there",
               "take the fort first (`dom order storm_castle` once the walls are down), or move the commander to a "
               "province with your own lab",
               evidence=CONFIRMED if order["kind"] != "forge" else HYPOTHESIS, data={"province": loc})


@rule("defend_castle", "NO_FORT", severity="warning", evidence=CONFIRMED, group=GROUP_ADVISORY, tags=("siege",),
      sources=("user 2026-11-14: the order menu says Defend Castle inside an own fort, the order then reads defend",
               "E44 (tools/oracle/exp_e44_castle.py): in the besieged fort of 12 three commanders on 73 and on 0 gave the "
               "same siege defence (host log `fortsiege ... ds 54`); 73 on a commander in fortless 8 was kept, no log line",
               "manual Sieges: everyone inside a besieged fort who is not doing something else helps repair the walls"))
def defend_castle(order: dict, ctx):
    """Defend Castle is plain defend inside a fort you hold; elsewhere the host takes it as defend."""
    cnr = order["cnr"]
    loc = ctx.location(cnr)
    f = ctx.facts(loc) if loc is not None else None
    if f is None or (f["fort"] and f["fort_owner"] == ctx.nation):
        return None
    return warn("NO_FORT", f"commander {cnr} is in province {loc} {f['name']}, where you hold no fort: this is plain defend",
                evidence=CONFIRMED, data={"province": loc})


@rule("break_siege", "NOT_BESIEGED", evidence=rule_evidence("NOT_BESIEGED", HYPOTHESIS), tags=("siege",),
      sources=("manual Break Siege: orders units besieged in a fortress to fight the enemy units in that province",
               "ea t23: Sulubu inside Muspelheim's fort in province 12 (held by Arcoscephale) got order 32 (RE_LOG E31)"))
def break_siege(order: dict, ctx):
    """Break siege is for commanders inside your own fort while another nation holds the province around it."""
    cnr = order["cnr"]
    loc = ctx.location(cnr)
    f = ctx.facts(loc) if loc is not None else None
    if f is None or f["besieged"]:
        return None
    hint = "use `dom order storm_castle` to assault a fort you besiege" if f["besieging"] else ""
    return err("NOT_BESIEGED", f"commander {cnr} is in province {loc} {f['name']}, where you are not besieged: the "
               "order would do nothing", hint, evidence=rule_evidence("NOT_BESIEGED", HYPOTHESIS), data={"province": loc})


def leaves_besieged_fort(order: dict, ctx) -> dict | None:
    """Facts of the besieged own fort a move or sneak order would leave, or None."""
    loc = ctx.location(order.get("cnr"))
    f = ctx.facts(loc) if loc is not None else None
    if f is None or not f["besieged"] or order.get("province") == loc:
        return None
    return {**f, "id": loc}


@rule("move", "MOVE_BESIEGED", evidence=rule_evidence("MOVE_BESIEGED", HYPOTHESIS), tags=("move", "siege"),
      sources=("the game's interface offers no Move to a commander inside a besieged fort (user, 2026-11-15)",
               "E13/E19: Peitevins moving out of besieged 40, walls standing: 'invalid host_order 1 (lnr 40, myland 1, "
               "myfort 1 ...)'",
               "asph1 T30: the headless host carried out a plain move for 15 commanders out of the breached Bramble "
               "Fort at 41 (walls 0). The host does not police it once the walls are down; the game's rules still "
               "forbid it, so the CLI refuses it in both cases",
               "sneaking out is allowed by the game for a stealthy commander with only stealthy units (user, "
               "2026-11-15; not measured on the host yet)"))
def move_besieged(order: dict, ctx):
    """A commander inside your besieged fort cannot march out: the way out is `break_siege` (fight the besiegers),
    or `sneak` for a stealthy commander leading only stealthy units. `order move` given there is turned into a
    sneak for such a commander and not recorded for any other (the commander keeps its order and stays)."""
    f = leaves_besieged_fort(order, ctx)
    if f is None:
        return None
    return err("MOVE_BESIEGED", f"commander {order['cnr']} is inside your besieged fort in {f['id']} {f['name']}: "
               "a besieged army cannot march out",
               f"`dom order break_siege {order['cnr']}` sorties against the besiegers; a stealthy commander with only "
               "stealthy units can `sneak` out",
               evidence=rule_evidence("MOVE_BESIEGED", HYPOTHESIS), data={"province": f["id"]})
