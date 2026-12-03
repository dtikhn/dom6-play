"""The research order (manual 8.8)."""
from __future__ import annotations

from ...staticdata import afflictions as AFF
from ..evidence import CONFIRMED, HYPOTHESIS
from ..finding import err, warn
from ..knowledge.measured import rule_evidence
from ..registry import rule


@rule("research", ("RESEARCH_NEEDS_LAB", "RESEARCH_NEEDS_MAGE", "RESEARCH_NON_MAGE"), evidence=rule_evidence("RESEARCH_NEEDS_LAB", HYPOTHESIS), tags=("lab",),
      sources=("manual 8.8: research needs a friendly laboratory in the commander's province; normally only mages research",
               "host: measured/host_matrix.json RESEARCH_NEEDS_LAB, RESEARCH_NEEDS_MAGE (E19)"))
def research(order: dict, ctx):
    """Research needs a laboratory in the commander's province and, normally, a mage."""
    out = []
    loc = ctx.location(order["cnr"])
    f = ctx.facts(loc) if loc is not None else None
    if f is not None and f["lab"].value is False:
        out.append(err("RESEARCH_NEEDS_LAB", f"commander {order['cnr']} is in province {loc}, which has no laboratory",
                       evidence=f["lab"].evidence))
    m = ctx.is_mage(order["cnr"])
    if not m.value:
        row = ctx.unit_row(order["cnr"])
        how = non_mage_researcher(row)
        if how:
            # E73 host: Karanaac's Cairn (Fixed Research 20, Divinely Inspired) researched on this order, 28 a month
            fixed = (row.get("fixedresearch") or "0") not in ("", "0")
            out.append(warn("RESEARCH_NON_MAGE", f"commander {order['cnr']} has no magic path but researches by its "
                            f"ability ({how})", "Divine Insight researchers count only up to the province's dominion "
                            "strength per lab (manual 8.8)", evidence=CONFIRMED if fixed else HYPOTHESIS))
        else:
            out.append(err("RESEARCH_NEEDS_MAGE", f"commander {order['cnr']} has no magic path and cannot research",
                           "only units with a research ability (Fixed Research, Researches Without Magic, Sloth "
                           "Research: philosophers, monks, Divine Insight) research without magic", evidence=m.evidence))
    return out


RESEARCH_ABILITIES = (("fixedresearch", "Fixed Research"), ("researchwithoutmagic", "Researches Without Magic"),
                      ("slothresearch", "Sloth Research"), ("inspiringres", "Inspiring Researcher"))


def non_mage_researcher(row: dict) -> str:
    """The research abilities that let a unit without magic research (manual 8.8: philosophers, Divine Insight
    units; vanilla Monk, Philosopher, Cloistered Lady; Hellenika's Cairn and Dolmen): their names, or ''."""
    out = []
    for col, name in RESEARCH_ABILITIES:
        v = (row.get(col) or "").strip()
        if v and v != "0":
            out.append(name if v == "1" and col == "researchwithoutmagic" else f"{name} {v}")
    return ", ".join(out)


def _divine(row: dict) -> bool:
    return (row.get("divineins") or "0").strip() not in ("", "0")


@rule("research", ("RESEARCH_NO_DOMINION", "RESEARCH_DIVINE_LIMIT"), evidence=CONFIRMED, tags=("lab", "divine"),
      sources=("manual 8.8 and modding manual #divineins: divinely inspired researchers work in a lab only up to the "
               "province's dominion strength",
               "hellenika2 T32, T33 (RE_LOG E80): the host rejected research by Karanaac's Cairn (Divinely Inspired) "
               "in a province under Makedon's dominion; 269 such orders under Karanaac's own dominion were all accepted"))
def divine_researcher(order: dict, ctx):
    """A divinely inspired researcher needs its own nation's dominion in the province (host-confirmed); more of them
    than the dominion strength add nothing (manual, not measured)."""
    cnr = order["cnr"]
    if not _divine(ctx.unit_row(cnr)):
        return None
    loc = ctx.location(cnr)
    p = ctx.province(loc) if loc is not None else None
    if p is None or p.get("dominion_nation") is None:
        return None
    strength = (p.get("dominion") or 0) if p.get("dominion_nation") == ctx.nation else 0
    if strength <= 0:
        return err("RESEARCH_NO_DOMINION", f"commander {cnr} is a divinely inspired researcher and province {loc} has "
                   f"none of our dominion (dominion of nation {p.get('dominion_nation')}): the host rejects the order",
                   "research in a lab province under our own dominion; preaching or temples raise it", evidence=CONFIRMED)
    others = [c for c in ctx.commanders if c != cnr and ctx.location(c) == loc and ctx.order_code(c) == 4
              and _divine(ctx.unit_row(c))]
    if len(others) + 1 > strength:
        return warn("RESEARCH_DIVINE_LIMIT", f"{len(others) + 1} divinely inspired researchers in province {loc}, "
                    f"which has our dominion {strength}: only {strength} of them add research (manual 8.8)",
                    "move the others to a lab with more of our dominion", evidence=HYPOTHESIS)
    return None


def _mask(ctx, cnr) -> int:
    c = ctx.commander(cnr)
    return ((c or {}).get("unit") or {}).get("afflictions_mask") or 0


@rule("research", ("RESEARCH_FEEBLEMINDED", "RESEARCH_DEMENTIA"), evidence=CONFIRMED, tags=("lab", "afflictions"),
      sources=("cc35 T25: the host rejected the research order of feebleminded Shui-guan (`invalid host_order 4`), "
               "affliction bit 0x2000000 (RE_LOG E27)", "manual 8.8: dementia halves research"))
def afflicted_researcher(order: dict, ctx):
    """A feebleminded commander cannot research (host-confirmed); dementia halves its research points."""
    m = _mask(ctx, order["cnr"])
    if m & AFF.FEEBLE_MINDED:
        return err("RESEARCH_FEEBLEMINDED", f"commander {order['cnr']} is feeble minded: it cannot research and the host "
                   "rejects the order", "use it for orders that need no magic (build_fort is accepted, cc35); a healer "
                   "can cure the affliction", evidence=CONFIRMED)
    if m & AFF.DEMENTIA:
        return warn("RESEARCH_DEMENTIA", f"commander {order['cnr']} has dementia: its research points are halved",
                    evidence=HYPOTHESIS)
    return None


@rule(("cast_ritual", "monthly_ritual", "forge", "search_sites"), ("MAGIC_FEEBLEMINDED", "MAGIC_MUTE"), severity="error",
      evidence=CONFIRMED, tags=("afflictions", "ritual", "lab"),
      sources=("feeblemindedness takes a mage's magic (manual 7.10 major head affliction; player knowledge); the host "
               "rejected research by a feebleminded mage (cc35, E27)",
               "ulm60 T59-T75: the pretender, feeble minded after a severed astral cord, had no magic and no magic "
               "leadership until cured"))
def afflicted_mage(order: dict, ctx):
    """A feebleminded commander has no usable magic: rituals, forging and site searches fail. A mute one casts
    with reduced paths (hypothesis, warning)."""
    m = _mask(ctx, order["cnr"])
    if m & AFF.FEEBLE_MINDED:
        return err("MAGIC_FEEBLEMINDED", f"commander {order['cnr']} is feeble minded: it has no usable magic for "
                   f"{order['kind']}", "give the order to another mage", evidence=CONFIRMED)
    if m & AFF.MUTE and order["kind"] in ("cast_ritual", "monthly_ritual"):
        return warn("MAGIC_MUTE", f"commander {order['cnr']} is mute: its spellcasting is impaired and the ritual may "
                    "not be cast", "give the order to another mage", evidence=HYPOTHESIS)
    return None
