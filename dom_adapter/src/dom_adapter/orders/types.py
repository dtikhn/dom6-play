"""Order kinds, code tables and their confirmation status.

Status values: "confirmed" = seen written by the GUI in a controlled diff
(docs/RE_LOG.md E12) or executed by the headless host (E11/E13);
"hypothesis" = code from the dom6-ai-assistant ORDER_CODES table or a
single observation, not yet confirmed. `dom write` refuses hypothesis
orders unless --allow-unconfirmed is given.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..fileformat.kingdom import GEM_PATHS, PATH_LETTERS  # noqa: F401  (re-exported; single definition)
from ..fileformat.nation import SCHOOLS  # noqa: F401


@dataclass(frozen=True)
class OrderKind:
    kind: str
    code: int
    status: str
    params: tuple[str, ...] = ()  # ledger fields the order needs
    note: str = ""


# Commander orders: exactly one per commander (the order byte at +164).
COMMANDER_ORDERS: dict[str, OrderKind] = {k.kind: k for k in [
    OrderKind("defend", 0, "confirmed"),
    OrderKind("move", 1, "confirmed", ("province",), "parameter = this month's stop; a destination further off in param2, the host picks the later stops (E40)"),
    OrderKind("sneak", 2, "confirmed", ("province",), "parameter = destination"),
    OrderKind("patrol", 3, "confirmed"),
    OrderKind("research", 4, "confirmed"),
    OrderKind("empower", 5, "confirmed", ("path",), "parameter = path index (fire 0 ... blood 8), the other parameters 0; the GUI "
              "takes the gems from the pool and stores no cost (ea t23: Hermos astral 1->2, pool -30)"),
    OrderKind("preach", 6, "confirmed"),
    OrderKind("search_sites", 7, "confirmed"),
    OrderKind("blood_hunt", 8, "confirmed", (), "ea t15: the pretender in own province 27; parameters 0"),
    OrderKind("cast_ritual", 9, "confirmed", ("spell",), "parameter = spell, param2 = gems, param3 = province, param4/5 = -1"),
    OrderKind("become_prophet", 10, "confirmed", (), "E19: the host appointed the prophet ('appointing N as prophet'); one per nation"),
    OrderKind("forge", 11, "confirmed", ("item",), "parameter = item, param2 = gem cost"),
    OrderKind("call_god", 14, "confirmed", (), "cc35: host-executed; the pretender returned after about 50 priest-level points"),
    OrderKind("build_lab", 18, "confirmed"),
    OrderKind("build_temple", 19, "confirmed"),
    OrderKind("build_fort", 20, "confirmed", (), "parameter = fort type to build (1 palisades; the host wrote 2 for an upgrade, E14)"),
    OrderKind("reanimate_ghouls", 21, "confirmed", (), "E49: host-executed by a Carrion Centaur (H1), 5 ghouls a month"),
    OrderKind("reanimate_soulless", 22, "hypothesis"),
    OrderKind("reanimate_warriors", 23, "confirmed", (), "cc35: host-executed by priests (longdead appeared)"),
    OrderKind("reanimate_horsemen", 24, "hypothesis"),
    OrderKind("reanimate_lictors", 25, "hypothesis"),
    OrderKind("awaken_manikins", 27, "confirmed", (), "Asphodel's carrion priests: GUI-captured (test_asph t1, Carrion "
              "Centaur, parameters 0); the host keeps it (E49)"),
    OrderKind("pillage", 30, "confirmed"),
    OrderKind("storm_castle", 31, "confirmed", (), "ea t23: Thymbraios at the breached fort of 12; parameters 0; every "
              "commander that should join needs the order"),
    OrderKind("break_siege", 32, "confirmed", (), "ea t23: Sulubu inside the besieged fort of 12; parameters 0"),
    OrderKind("instill_uprising", 34, "hypothesis"),
    OrderKind("demolish_fort", 44, "confirmed", (), "ea t23: Elohar in 38; scheduled, the fort goes when the turn is hosted"),
    OrderKind("demolish_lab", 45, "confirmed", (), "ea t23: Rhesos in 38; scheduled like demolish_fort"),
    OrderKind("assassinate", 48, "confirmed", (), "E32 host: The Lost One (Star Child, assassin) hidden in independent 56 "
              "and 46 'tried to assassinate' a commander there; no target in the file, the game picks the victim"),
    OrderKind("monthly_ritual", 60, "confirmed", ("spell",), "same parameters as cast_ritual"),
    OrderKind("claim_throne", 69, "confirmed", (), "cc35: host-executed three times (proclamations)"),
    OrderKind("defend_castle", 73, "confirmed", (), "Defend Castle: what the game's order menu calls defend inside an "
              "own fort (user, 2026-11-14). To the host 73 and plain defend (0) are the same: three commanders in the "
              "besieged fort of 12 gave siege defence 54 on 73 and on 0, and 52 with two of them researching; the host "
              "keeps 73 on a commander outside a fort and 0 on one inside without a word (E44, tools/oracle/"
              "exp_e44_castle.py)"),
    OrderKind("hide", 74, "confirmed", (), "Hide (user 2026-11-12; manual: the default order of a stealthy unit that is "
              "not moving). The host writes it on scouts; E32: written to a scout it stays, a non-stealthy commander's "
              "is rejected"),
    OrderKind("auto_search", 85, "confirmed", (), "Auto Search (user 2026-11-12): the mage searches its province, then "
              "walks to own provinces not yet searched at its levels; parameter = the province it is searching. E32 "
              "host: written with parameter = the commander's province (and with 0) the search was made"),
    OrderKind("seduce", 72, "confirmed", (), "ea t18: an Oreiad that had sneaked into 25; no target in the file, the game "
              "picks the victim"),
]}
ORDER_BY_CODE = {k.code: k.kind for k in COMMANDER_ORDERS.values()}
# There is no attack order: moving into a province that is not yours is the attack. Code 47 ("attack_province" in a
# published table) does nothing in 6.37: the host reverts it to defend (ai40, RE_LOG E29); storm castle is 31 and
# break siege 32 (E31). The kind was removed so that its name does not invite a try.
# Codes seen in turn files that have no order kind yet (shown as text, not writable).
READ_ONLY_ORDER_NAMES: dict[int, str] = {}

# Other order kinds handled by the writer (not exclusive per commander).
OTHER_ORDERS: dict[str, OrderKind] = {k.kind: k for k in [
    OrderKind("script", -1, "confirmed", ("cnr",), "5 script slots (left as they are when not given), own battle order and target"),
    OrderKind("squad", -1, "confirmed", ("cnr", "squad"), "formation, placement, battle order, target of one squad"),
    OrderKind("placement", -1, "confirmed", ("cnr", "x", "y"), "commander's own battlefield position"),
    OrderKind("gems", -1, "confirmed", ("cnr", "path", "amount"), "carried gems; negative returns to the lab"),
    OrderKind("give_gems", -1, "confirmed", ("cnr", "path", "amount", "to"),
              "carried gems -> another commander in the same province (bytes as the GUI's t21_31 pass)"),
    OrderKind("conservative_gems", -1, "confirmed", ("cnr", "on")),
    OrderKind("change_shape", -1, "confirmed", ("cnr",), "not an order code: the unit's monster number becomes its other "
              "shape (`shapechange`); the host takes it and rescales the hit points (host probe E52, no GUI capture)"),
    OrderKind("equip", -1, "confirmed", ("cnr", "item"), "lab item -> commander slot"),
    OrderKind("unequip", -1, "confirmed", ("cnr", "slot"), "commander slot -> lab"),
    OrderKind("give_item", -1, "confirmed", ("cnr", "slot", "to")),
    OrderKind("transfer", -1, "confirmed", ("units", "to"), "units -> a squad of another commander"),
    OrderKind("split", -1, "confirmed", ("cnr", "units"), "units -> a new squad of the same commander"),
    OrderKind("merge", -1, "confirmed", ("cnr", "squad", "into")),
    OrderKind("garrison", -1, "confirmed", ("units",), "units leave their squad"),
    OrderKind("recruit", -1, "confirmed", ("province", "unit", "count")),
    OrderKind("unrecruit", -1, "confirmed", ("province", "unit", "count")),
    OrderKind("pd", -1, "confirmed", ("province", "levels")),
    OrderKind("research_queue", -1, "confirmed", ("schools",)),
    OrderKind("message", -1, "confirmed", ("nation", "text")),
    OrderKind("gift_gold", -1, "confirmed", ("nation", "amount")),
    OrderKind("gift_gems", -1, "confirmed", ("nation", "path", "amount")),
    OrderKind("gift_item", -1, "confirmed", ("nation", "item")),
    OrderKind("alchemy", -1, "confirmed", ("path", "amount"), "2 gems of a path -> 1 astral pearl; immediate pool edit, no order"),
    OrderKind("nap", -1, "confirmed", ("nation",)),
    OrderKind("declare_war", -1, "confirmed", ("nation",),
              "diplomacy kind 3; host E22: the target replied 'Let the war begin!'; foxgame (lobby host, 6.39/6.40): "
              "Marignon's declarations at T32 and T85 turned the pact (-13) into a countdown -3, -2, -1 and then war "
              "(E86)"),
    OrderKind("nap_accept", -1, "confirmed", ("nation",), "diplomacy kind 5; host E22: the proposer is told the pact was "
              "accepted and both relation entries become negative (no GUI snapshot)"),
    OrderKind("nap_decline", -1, "confirmed", ("nation",), "diplomacy kind 6; host E22: the proposer gets its herald's head "
              "back (no GUI snapshot)"),
    OrderKind("merc_bid", -1, "confirmed", ("company", "gold", "province"),
              "kingdom bids[company] = gold, provinces[company] = where the company arrives; the GUI debits the bid "
              "(van3 t21_70, ea t10_02_2)"),
    OrderKind("merc_cancel", -1, "confirmed", ("company",), "bids[company] = 0, the gold comes back, the province "
              "stays (ea t10_03_1)"),
    OrderKind("end_turn", -1, "confirmed", ()),
]}
KINDS = {**COMMANDER_ORDERS, **OTHER_ORDERS}

# Battle script slot values: spell id, or a negative action.
SCRIPT_ACTIONS = {"hold": -3, "attack": -5, "fly_attack": -6, "none": -1}
SCRIPT_ACTION_NAMES = {v: k for k, v in SCRIPT_ACTIONS.items()}
# Commander's own battle order (default after the script) at +198.
OWN_STANCES = {"attack": 1, "cast_spells": 5, "retreat": 7, "stay_behind_troops": 10, "advance_and_cast": 13}
# 13 = "Advance and cast spells": GUI snapshot ea_diff_game t24_advance_cast, Mystic #52 own_stance 0 -> 13 (RE_LOG E39).
# Code 2 (31 commanders in the fixtures, non-mages with a target) looks like "Fire": not mapped.
# Squad battle order at +186+i.
SQUAD_STANCES = {"attack": 1, "fire": 2, "hold_and_attack": 6}
# Targets at +191+i / +199.
TARGETS = {"none": 0, "archers": 2, "closest": 5, "large_monsters": 8, "rearmost": 9}
FORMATIONS = {"box": 0, "line": 1, "sparse": 2, "skirmish": 3, "double_line": 4}
# Battlefield position (Army Setup, "Battle position"): two signed bytes, offsets from the centre of the setup box.
# x is the depth: positive towards the enemy. GUI snapshots: a squad "moved closer to enemy (to the right)" got x 8
# (van3 t07_15), a commander "moved to the very rear, still on centre on Y" got x -12, y 0 (van3 t21_55); the turn
# files of the fixtures hold -13..12 on both axes, mages mostly at negative x. y is the flank: which sign is the
# army's left is a hypothesis (negative = top of the setup box = left of an army that faces right). RE_LOG E37.
DEPTHS = {"front": 10, "front-middle": 5, "middle": 0, "back-middle": -5, "back": -10}
FLANKS = {"left": -9, "middle": 0, "right": 9}


def position_xy(depth: str | None, flank: str | None) -> tuple[int | None, int | None]:
    """Named depth and flank -> the stored offsets (None = leave that axis as it is). Raises KeyError on a bad name."""
    d = depth.lower().replace("_", "-").replace(" ", "-") if depth is not None else None
    f = flank.lower().replace("-flank", "").replace("_flank", "").replace(" flank", "").replace("centre", "middle") \
        .replace("center", "middle") if flank is not None else None
    return (DEPTHS[d] if d is not None else None), (FLANKS[f] if f is not None else None)


def position_name(x: int | None, y: int | None) -> str:
    """The stored offsets in words, by the nearest named level, with the raw pair: "front, left flank (10, -9)"."""
    x, y = x or 0, y or 0
    depth = min(DEPTHS, key=lambda k: (abs(DEPTHS[k] - x), k != "middle"))
    flank = "middle" if abs(y) < 5 else ("left flank" if y < 0 else "right flank")
    return f"{depth}, {flank} ({x}, {y})"
# Commander block item slots by item type (first free one is used).
SLOTS_BY_ITEM_TYPE = {
    "1-h wpn": ("hand1", "hand2"), "2-h wpn": ("hand1",), "shield": ("hand2", "hand1"),
    "missile": ("misc0",), "helm": ("head1",), "crown": ("head1",), "armor": ("body",), "boots": ("feet",),
    "barding": ("head2",), "misc": ("misc1", "misc2", "misc3"),
}


def name_of(table: dict[str, int], code: int) -> str:
    for k, v in table.items():
        if v == code:
            return k
    return str(code)
