"""Mercenary bids (E30): one bid slot per company of the turn file's list, the bid is taken from the treasury at
once. Host (E30 probe): the winner pays the bid once (no monthly wage) and its company stands in the bid province
the next turn for three months; a losing bid, a bid below the nation's asking price and a bid naming a province
of another nation all come back and hire nothing; bids compete after each nation's surcharge (Arcoscephale's 110
beat Muspelheim's 123, which counts as 98; Muspelheim's 140, counting 112, beat 110). Renewal: in the last month of
its contract the employer renews a company for half the asking price; the GUI writes province -2 and the company stays
where it is (a province given is ignored); Arcoscephale renewed with 49 and 50 (E30)."""
from __future__ import annotations

from ...fileformat.kingdom import MERC_SLOTS
from ..evidence import HYPOTHESIS
from ..finding import err, warn
from ..knowledge.prices import merc_ask, merc_renewal_ask
from ..registry import GROUP_STRUCTURAL, rule

MERC_ORDERS = ("merc_bid", "merc_cancel")
HINT = "`dom show mercs` lists the companies, their asking price for your nation and your bids"
STAY = -2       # the GUI's province for a renewal: the company stays where it is


def renewable(m: dict, nation: int) -> bool:
    """Own company in the last month of its contract: the employer may renew it now (E30)."""
    return (m["hired_by"] or {}).get("id") == nation and m["months"] == 1


def _companies(ctx) -> dict[int, dict]:
    return {m["index"]: m for m in ctx.gs.mercenaries()}


def _current_bid(ctx, company: int) -> int:
    for b in ctx.treasury.get("mercenary_bids") or []:
        if b["slot"] == company:
            return b["bid"]
    return 0


@rule(MERC_ORDERS, ("NO_SUCH_COMPANY", "NO_MERC_SLOT"), group=GROUP_STRUCTURAL, tags=("mercs",),
      sources=("GUI: the bid slot is the company's index (van3 t21_70, t15; ea t10_02_2)",))
def company(order: dict, ctx):
    """The company is in this turn's list and its index fits the order file's 10 bid slots."""
    c = order.get("company")
    if not isinstance(c, int) or c not in _companies(ctx):
        listing = ", ".join(f"{i} {m['name']}" for i, m in sorted(_companies(ctx).items())) or "none this turn"
        return err("NO_SUCH_COMPANY", f"company {c!r} is not in this turn's mercenary list", f"companies: {listing}")
    if not 0 <= c < MERC_SLOTS:
        return err("NO_MERC_SLOT", f"company {c}: the order file has bid slots 0-{MERC_SLOTS - 1} only")
    return None


@rule("merc_bid", ("BAD_BID", "COMPANY_HIRED", "BID_BELOW_ASK", "NOT_ENOUGH_GOLD", "NO_SUCH_PROVINCE",
                   "MERC_PROVINCE_NOT_OWNED"), tags=("mercs",),
      sources=("GUI: asking price, debit at once (van3 t21_70; ea t10_02_1, t10_02_2)", "nation attribute 271 (#merccost)",
               "host E30: a bid below the ask or naming another nation's province hires nothing and comes back",
               "host E30: renewal in the last month (49 and 50 on a 99 company, province -2 or any: it stays)"))
def bid(order: dict, ctx):
    """A positive bid of at least the nation's asking price, paid from the treasury (a bid it replaces comes back
    first), for a company nobody holds, arriving in a province of this nation; or the renewal of an own company in
    its last month for half the ask (no province needed)."""
    out = []
    m = _companies(ctx)[order["company"]]
    gold, pid = order.get("gold"), order.get("province")
    if not isinstance(gold, int) or gold <= 0:
        return err("BAD_BID", f"bid {gold!r}: a bid is a positive amount of gold")
    renewal = renewable(m, ctx.nation)
    if m["hired_by"] is not None and not renewal:
        out.append(err("COMPANY_HIRED", f"{m['name']} is under contract to {m['hired_by']['name']}",
                       "a company becomes free again when its contract ends; " + HINT, evidence=HYPOTHESIS))
    else:
        q = merc_renewal_ask(m["price"], ctx.nation) if renewal else merc_ask(m["price"], ctx.nation)
        if gold < q.amount:
            what = "renewing" if renewal else "a bid for"
            out.append(err("BID_BELOW_ASK", f"{what} {m['name']} takes at least {q.amount} gold from your nation; bid "
                           f"{gold} (the host ignores a lower bid)", HINT, evidence=q.evidence, data={"price": q.as_dict()}))
    have = ctx.gold + _current_bid(ctx, order["company"])
    if have < gold:
        out.append(err("NOT_ENOUGH_GOLD", f"treasury has {ctx.gold} gold" +
                       (f" (+{have - ctx.gold} from the bid this replaces)" if have > ctx.gold else ""), HINT))
    if renewal:
        return out          # the company stays where it is whatever the province (E30)
    if pid == STAY:
        out.append(err("NO_SUCH_PROVINCE", f"a bid for {m['name']} needs --province: the company arrives there",
                       "only a renewal of your own company in its last month leaves the province out"))
    elif not ctx.province_exists(pid):
        out.append(err("NO_SUCH_PROVINCE", f"province {pid!r} is not on the map"))
    elif pid not in ctx.own_provinces:
        out.append(err("MERC_PROVINCE_NOT_OWNED", f"province {pid} is not yours: the host ignores a bid naming another "
                       "nation's province (the gold comes back, no company)", "bid with one of your provinces"))
    return out


@rule("merc_cancel", "MERC_NO_BID", severity="warning", tags=("mercs",), sources=("GUI: ea t10_03_1",))
def cancel(order: dict, ctx):
    """Cancelling needs a bid in the order file; without one nothing changes."""
    if not _current_bid(ctx, order["company"]):
        return warn("MERC_NO_BID", f"no bid on company {order['company']} to cancel; nothing changes",
                    "a bid recorded earlier this turn is replaced by the cancel (`dom orders list`)")
    return None
