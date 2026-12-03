"""The single source of truth for what an order costs.

Every answer is a PriceQuote: the amount (None when unknown), the currency
(gold or a gem path), the evidence and where the number came from. The writer
(`orders.apply`) deducts from the quotes, the rules compare them with the
treasury, and the affordances show them.

Evidence: `confirmed` when the game was observed charging it (a GUI snapshot,
a measured value) or when two independent official sources agree (the exe's
data tables, decoded, and the manual's nation chapter); `hypothesis` for a
single source; `unknown` when nothing is known.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from ...fileformat.kingdom import PATH_LETTERS
from ...staticdata import terrain as T
from ...staticdata.costs import unit_gold_cost
from ...staticdata.loader import STATIC
from ..evidence import CONFIRMED, HYPOTHESIS, UNKNOWN
from . import forts, manual, measured, nation_attrs, spells


@dataclass(frozen=True)
class PriceQuote:
    amount: int | None
    currency: str = "gold"
    evidence: str = UNKNOWN
    source: str = ""
    note: str = ""

    @property
    def known(self) -> bool:
        return self.amount is not None

    @property
    def confirmed(self) -> bool:
        return self.known and self.evidence == CONFIRMED

    def as_dict(self) -> dict:
        d = {"amount": self.amount, "currency": self.currency, "evidence": self.evidence, "source": self.source}
        if self.note:
            d["note"] = self.note
        return d


UNKNOWN_QUOTE = PriceQuote(None, "gold", UNKNOWN, "", "no price known")


# ---- recruits --------------------------------------------------------------
def queue_price(unit: int, states) -> int | None:
    """The price the GUI already wrote for this unit in any recruitment queue of the given files."""
    for src in states:
        if src is None or not src._has("lands"):
            continue
        for l in src.doc.body.child("lands").records("land"):
            for ids, costs in (("commanders_recruiting", "commander_goldcosts"), ("units_recruiting", "troop_goldcosts")):
                for u, g in zip(l.child(ids).fields().values(), l.child(costs).fields().values()):
                    if u == unit and g:
                        return g
    return None


def recruit_price(unit: int, nation: int | None, states=()) -> PriceQuote:
    """Gold per unit. Order: a price already in a queue (the GUI wrote it) > a measured
    price > the manual's nation entry (confirmed when the inspector formula agrees) >
    the inspector formula (exact for troops, rounded for commanders) > basecost."""
    g = queue_price(unit, states)
    if g is not None:
        return PriceQuote(g, "gold", CONFIRMED, "price the GUI wrote into a recruitment queue")
    m = measured.get("prices", f"recruit:{nation}:{unit}")
    if m is not None:
        return PriceQuote(m.value, "gold", m.evidence, m.source)
    from . import recruitment               # the queue an independent or site recruit goes to (E33)
    kind = recruitment.measured_kinds().get(unit) if manual.unit(nation, unit) is None else None
    est = unit_gold_cost(unit, nation, commander=(kind == "commander") if kind else None)
    row = STATIC.units.get(unit) or {}
    try:
        fixed = int(row.get("basecost") or 0) < 5000
    except ValueError:
        fixed = False
    is_cmdr = (kind == "commander") if kind else STATIC.is_commander(unit, nation)
    e = manual.unit(nation, unit)
    if e is not None:
        agree = est == e["gold"]
        return PriceQuote(e["gold"], "gold", CONFIRMED if agree else HYPOTHESIS,
                          f"{manual.source(nation)}: {e['gold']} gold" + (" (the inspector formula agrees)" if agree else
                                                                         f" (inspector formula: {est})"))
    if est is not None:
        if fixed:
            return PriceQuote(est, "gold", CONFIRMED, "fixed basecost (BaseU.csv)")
        if is_cmdr:
            return PriceQuote(est, "gold", HYPOTHESIS, "inspector gold formula x1.4, rounded down to 5 (RE_LOG E17 hypothesis)",
                              "commander prices are a hypothesis: the host charges its own price")
        return PriceQuote(est, "gold", CONFIRMED, "inspector gold formula (RE_LOG E17: exact for troops)")
    if row:
        try:
            bc = int(row["basecost"])
            if bc < 10000:
                return PriceQuote(bc, "gold", HYPOTHESIS, "basecost column")
        except ValueError:
            pass
    return UNKNOWN_QUOTE


# ---- buildings -------------------------------------------------------------
@lru_cache(maxsize=None)
def _defaults() -> dict:
    return measured.load_json("buildings.json")["defaults"]


_TERRAIN_WORDS = {"forests": "forest", "wastes": "waste", "caves": "cave", "swamps": "swamp", "highlands": "highlands",
                  "mountains": "mountains"}


# a mod's terrain-specific building costs (modding manual: #forestlabcost, #cavetemplecost ...; "mount" = highlands)
_MOD_TERRAIN = {"forest": ("forest",), "cave": ("cave",), "swamp": ("swamp",), "mount": ("highlands", "mountains"),
                "waste": ("waste",)}


def mod_nation_extras(nation: int | None) -> dict:
    """The mod's nation commands that have no table column (#fortcost, #forestlabcost ...); empty for vanilla."""
    from ...staticdata import datasets
    ds = datasets.current()
    return {} if ds.is_vanilla or nation is None else ds.extras("nation", nation)


def building_price(nation: int | None, kind: str, province: dict | None = None) -> PriceQuote:
    """Temple or lab price for a nation (and province, for the manual's terrain variants)."""
    if kind not in ("temple", "lab"):
        return UNKNOWN_QUOTE
    b = manual.buildings(nation)
    # a terrain variant the manual names ("temples cost 300 in forests") applies first
    variants = {k[len(kind) + 6:]: v for k, v in b.items() if k.startswith(f"{kind}_cost_")}
    if variants:
        mask = (province or {}).get("terrain_mask")
        for word, price in variants.items():
            t = _TERRAIN_WORDS.get(word)
            if t is None:
                continue
            if mask is None:
                return PriceQuote(None, "gold", UNKNOWN, manual.source(nation),
                                  f"{kind} costs {price} in {word} for this nation; the province's terrain is needed")
            if T.has(mask, t):
                m = measured.get("prices", f"{kind}:{nation}:{t}")
                if m is not None:
                    return PriceQuote(m.value, "gold", m.evidence, m.source)
                return PriceQuote(price, "gold", HYPOTHESIS, f"{manual.source(nation)}: {kind}s cost {price} in {word}")
    for word, terrains in _MOD_TERRAIN.items():
        price = mod_nation_extras(nation).get(f"{word}{kind}cost")
        if not isinstance(price, int):
            continue
        mask = (province or {}).get("terrain_mask")
        if mask is None:
            return PriceQuote(None, "gold", UNKNOWN, f"the mod's #{word}{kind}cost",
                              f"{kind} costs {price} in {word} terrain for this nation; the province's terrain is needed")
        if any(T.has(mask, t) for t in terrains):
            return PriceQuote(price, "gold", HYPOTHESIS, f"the mod's #{word}{kind}cost {price} (this province is {word} terrain)")
    m = measured.get("prices", f"{kind}:{nation}")
    if m is not None:
        return PriceQuote(m.value, "gold", m.evidence, m.source)
    attr = nation_attrs.temple_cost(nation) if kind == "temple" else nation_attrs.lab_cost(nation)
    man = b.get(f"{kind}_cost")
    has_entry = manual.nation(nation) is not None
    if attr is not None and man is not None:
        ev = CONFIRMED if attr.value == man else HYPOTHESIS
        return PriceQuote(man, "gold", ev, f"{manual.source(nation)} and nation attribute {133 if kind == 'temple' else 134}"
                          + ("" if ev == CONFIRMED else f" disagree ({attr.value})"))
    if man is not None:
        return PriceQuote(man, "gold", HYPOTHESIS, f"{manual.source(nation)}: {kind}s cost {man}")
    if attr is not None:
        return PriceQuote(attr.value, "gold", attr.evidence, attr.source)
    default = _defaults()[kind]
    from ...staticdata import datasets
    if not datasets.current().is_vanilla and not has_entry:
        return PriceQuote(default, "gold", HYPOTHESIS, f"the mod gives this nation no #{kind}cost: the game's default "
                          f"{default} (modding manual)")
    if has_entry:
        return PriceQuote(default, "gold", CONFIRMED, f"the game's default {default} (manual 3.4.4/3.4.5); neither the data "
                          f"tables nor {manual.source(nation)} give this nation another price")
    return PriceQuote(default, "gold", HYPOTHESIS, "the game's default (manual 3.4.4/3.4.5)", "this nation's price is not confirmed")


def _surcharge_source(nation: int | None) -> str:
    return manual.source(nation) if manual.nation(nation) is not None else "the mod's #fortcost"


def fort_price(nation: int | None, current_type: int, target_type: int | None = None, era: int | None = None,
               mason: bool = False) -> PriceQuote:
    """Gold for the next fort in a province that has `current_type` (0 = none)."""
    nxt = forts.next_fort(nation, current_type or 0, era, mason) if target_type is None else None
    target = target_type if target_type is not None else nxt.value
    if target is None:
        return PriceQuote(None, "gold", UNKNOWN, nxt.source if nxt else "", "no fort can be built here")
    m = measured.get("prices", f"fort:{nation}:{current_type or 0}->{target}")
    if m is not None:
        return PriceQuote(m.value, "gold", m.evidence, m.source)
    t = forts.tier(target)
    if t is None:
        if not current_type:      # a one-off first fort (Fortified village ...): priced as the first tier
            t = forts.tier(1)
        else:
            return PriceQuote(None, "gold", UNKNOWN, "", f"{forts.name(target)}: price not known")
    pct = forts.surcharge_pct(nation)
    gold = t["gold"] * (100 + pct) // 100
    first_palisades = not current_type and target == 1 and not pct
    ev = CONFIRMED if first_palisades else HYPOTHESIS
    src = ("user 2026-11-07 and manual 3.4.3.1: Palisades 1000 gold" if first_palisades else
           f"manual tier table: {t['name']} {t['gold']} gold" + (f" {pct:+d}% ({_surcharge_source(nation)})" if pct else ""))
    return PriceQuote(gold, "gold", ev, src, "" if ev == CONFIRMED else "not yet measured against the host")


# ---- gems -----------------------------------------------------------------
def ritual_gems(spell: int, requested: int | None = None) -> PriceQuote:
    """Gems a ritual takes: the listed cost is the minimum; more is legal (limited-duration rituals)."""
    base = spells.gem_cost(spell)
    path = spells.primary_gem_path(spell)
    amount = requested if requested is not None else base
    note = ""
    if requested is not None and requested < base:
        note = f"below the spell's minimum of {base}"
    elif requested is not None and requested > base:
        note = "above the listed minimum: " + spells.extra_gems_note(spell)
    if path is None:
        return PriceQuote(amount, "none", CONFIRMED if base == 0 else UNKNOWN, "spells.csv gemcost", "spell has no gem path")
    return PriceQuote(amount, path, CONFIRMED, "spells.csv gemcost (minimum; user 2026-11-08)", note)


FORGE_COST = {1: 5, 2: 10, 3: 15, 4: 25, 5: 40, 6: 60, 7: 80, 8: 100, 9: 120}
LION_PELT = 240   # 3 N + 2 E on the game screen (user 2026-11-14)


def _num(v) -> int:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return 0


def forge_discount(unit_type: int | None, item_ids=()) -> tuple[int, list[str]]:
    """Gems a forger saves on every item: its own Forge Bonus (BaseU `fixforgebonus`: Master Smith 2, Priest Smith 1)
    plus that of the items it carries (BaseI `fixforge`: Dwarven Hammer 2, Hammer of the Forge Lord 4). They add up
    (user, game screen 2026-11-13: a 5-gem fire item costs a Master Smith 3, and 1 with a Dwarven Hammer)."""
    total, parts = 0, []
    u = STATIC.units.get(unit_type or -1) or {}
    n = _num(u.get("fixforgebonus"))
    if n:
        total += n
        parts.append(f"{u.get('name')} {n}")
    for iid in item_ids or ():
        it = STATIC.items.get(iid) or {}
        n = _num(it.get("fixforge"))
        if n:
            total += n
            parts.append(f"{it.get('name')} {n}")
    return total, parts


def forge_gems(item: int, discount: int = 0, nation: int | None = None) -> tuple[PriceQuote, PriceQuote | None]:
    """(main path quote, secondary path quote or None), as the game's forge screen shows it.

    - The list price per path level is FORGE_COST, times (1 + itemcost/100) from the item's row (six items have one:
      Kithaironic Lion Pelt, 5 + 5 with -40% and -60%, costs 3 N + 2 E). User, game screen 2026-11-14: Robe of the
      Magi (A5 B5) 40 + 40, level 6 is 60, level 7 is 80, the Lion Pelt 3 + 2.
    - 20% off for a nation named in the item's `nationrebate` columns (user 2026-11-13).
    - The forger's `discount` (see `forge_discount`) in gems. On a two-path item it is spread over both; an odd
      discount gives the extra gem to the path that comes first on the gem panel (F A W E S D N G B). User, game
      screen: Fire Brand (5 F + 5 E) costs a Priest Smith (1) 4 F + 5 E, with a Dwarven Hammer (3) 3 F + 4 E, a
      Master Smith with a hammer (4) 3 + 3. Fire is both the main path and the first on the panel there: which of
      the two decides is the user's reading, so an odd discount on an item whose main path comes later is a hypothesis.
    - Never below 1 gem a path (manual; user: a 5-gem item at 1 gem seen).

    Hypotheses besides that: a price that is not a multiple of 5 (other than the Lion Pelt's), a rebate and a forge
    bonus together where the order of the two changes the price, path levels 8 and 9. The host does not check a forge price against the
    forger: it compares the gem pool with the cost written in the order (RE_LOG E41). Not modelled (the CLI then
    charges more than the game, never less): the percent bonus of a few units, sites and Forge of the Ancients."""
    r = STATIC.items.get(item)
    if r is None:
        return UNKNOWN_QUOTE, None
    order = list(PATH_LETTERS.values())
    paths = []
    for p, lv in (("mainpath", "mainlevel"), ("secondarypath", "secondarylevel")):
        path = PATH_LETTERS.get((r.get(p) or "").strip())
        paths.append(path if path is not None and _num(r.get(lv)) > 0 else None)
    two = paths[0] is not None and paths[1] is not None
    first = min((x for x in paths if x), key=order.index, default=None)
    out = []
    for path, lv, mult in zip(paths, ("mainlevel", "secondarylevel"), ("itemcost1", "itemcost2")):
        if path is None:
            out.append(None)
            continue
        level = _num(r.get(lv))
        amount = round(FORGE_COST.get(level, 5 * level) * (1 + _num(r.get(mult)) / 100))
        sure = level <= 7 and (amount % 5 == 0 or item == LION_PELT)
        src, note = "forge cost table by path level (manual, game screen)", ""
        rebate = nation is not None and nation in (_num(r.get("nationrebate1")), _num(r.get("nationrebate2")))
        full = amount
        if rebate:
            sure = sure and amount % 5 == 0
            amount = amount * 4 // 5
            src += ", national rebate 20%"
        share = discount if not two else (discount + 1) // 2 if path == first else discount // 2
        if discount and not _num(r.get("noforgebonus")):
            if two and discount % 2 and paths[0] != first:
                sure, note = False, "odd forge bonus: which path saves the extra gem is not measured for this item"
            if share:
                # rebate first or bonus first: sure only where both give the same price
                sure = sure and (not rebate or max(1, amount - share) == max(1, (full - share) * 4 // 5))
                amount = max(1, amount - share)
                src += f", forge bonus -{share}"
        out.append(PriceQuote(amount, path, CONFIRMED if sure else HYPOTHESIS, src, note))
    main = out[0] or PriceQuote(0, "none", UNKNOWN, "", "item has no forge path")
    return main, out[1]


PD_CONFIRMED_UP_TO = 30   # highest level a measurement covers (GUI snapshot t07_10: 25 -> 30)


def pd_cost(old: int, new: int) -> PriceQuote:
    """Each new level costs its own number: old -> new costs (old+1) + ... + new.
    GUI snapshots t07_06 -> t07_10 (25 -> 30 debited 140) and t21_42 -> t21_43 (1 -> 2 debited 2). The host
    neither charges nor checks it (E22), so only a GUI snapshot can measure levels above 30."""
    amount = sum(range(old + 1, new + 1))
    if new <= PD_CONFIRMED_UP_TO:
        return PriceQuote(amount, "gold", CONFIRMED, "pd: each level costs its number (GUI snapshots t07_10, t21_43)")
    return PriceQuote(amount, "gold", HYPOTHESIS, "pd: each level costs its number",
                      f"measured up to level {PD_CONFIRMED_UP_TO} only")


def empower_gems(level: int, path: str) -> PriceQuote:
    """Gems (blood slaves for blood) to raise a path from `level` by one: 50 for the first level, then
    15 x the target level (manual "Empowerment"; user: 1->2 30, 2->3 45, 3->4 60, 4->5 75). Measured (RE_LOG
    E31): the GUI took 30 astral pearls for 1->2 (ea t23). First level: the game screen says 50 (user 2026-11-14);
    the host's cheat line said 25 for it, and that line is not a price oracle."""
    amount = 50 if level <= 0 else 15 * (level + 1)
    ev = CONFIRMED if level <= 2 else HYPOTHESIS
    return PriceQuote(amount, path, ev, f"empower {level} -> {level + 1}: " + ("50 for the first level" if level <= 0 else
                      f"15 x {level + 1}") + " (manual; game screen for a first level, 1 -> 2 and 2 -> 3)")


def merc_ask(price: int, nation: int | None) -> PriceQuote:
    """The lowest bid the GUI accepts from this nation for a company whose turn-file price is `price`:
    floor(price x (100 + #merccost) / 100). Muspelheim (+25): Guifre 99 -> 123, Dante 250 -> 312 (E30).
    The manual's per-band discounts for some nations are not modelled."""
    pct = nation_attrs.merc_cost_percent(nation)
    amount = price * (100 + pct.value) // 100
    return PriceQuote(amount, "gold", pct.evidence, f"merc ask: price {price} + {pct.value}% ({pct.source})",
                      "some nations get a discount on certain bands (manual); not modelled")


def merc_renewal_ask(price: int, nation: int | None) -> PriceQuote:
    """Renewing an own company in the last month of its contract: half the nation's asking price, rounded down.
    The manual: "the previous employer's bid counts double". E30: Arcoscephale renewed Guifre's Swordsmen (price 99)
    with 50 (the GUI) and with 49; lower bids were not tried."""
    q = merc_ask(price, nation)
    return PriceQuote(q.amount // 2, "gold", HYPOTHESIS, f"merc renewal: half of {q.amount} ({q.source})",
                      "49 and 50 renewed a company asking 99 (E30); your renewal counts double against other bids, "
                      "so a rival bidding more than twice it takes the company (foxgame Ulm T84: 328 on a 657 company "
                      "lost it); bid more than the minimum when a rival may want it")
