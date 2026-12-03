"""Named accessors over attributes_by_nation.csv.

The inspector labels these attributes "<Unknown Attribute>"; the meanings
below were matched against the modding manual's nation commands and the
manual's prose (2026-11-08):

  133  #templecost   Ind/Man/Marverni/... 300, Uruk 900, Ragha and Gath 1200 (manual 3.4.4; Ind confirmed E17)
  134  #labcost      the three Arcoscephales and EA Pyrene 300 (manual 3.4.5 names Arcoscephale)
  136  #castleprod   Ulm 25 in every era (the inspector's own comment)
  271  #merccost     percent added to mercenary prices: 25 on 18 nations (Muspelheim measured: Guifre 99 -> 123,
                     Dante 250 -> 312, GUI 2026-11-11, E30), 50 Pangaea EA / Asphodel, 100 Ashen Ermor / Lemuria
                     (the manual: Ermor pays more for most bands)
  138  #templepic    (not a fort type)
  351  #fortera      0-3 on 32 nations; the others use the era default (hypothesis)
  353  #homefort     the capital's fort type; matched the capital fort byte in every fixture
  354  #buildfort    the first fort the nation builds instead of Palisades (all palisade-tier ids)
  52/100 #startsite  the capital sites (their hmon/hcom are the capital-only recruits)
  427  (temple Holy) value 1 on exactly Ind and Piconye, the two nations whose manual entries (17.53, 17.97)
       say "every temple adds one to the sacred recruit limit"; other nations get one per five temples
"""
from __future__ import annotations

from ...staticdata.loader import STATIC
from ..evidence import CONFIRMED, HYPOTHESIS, Fact

TEMPLE_COST = 133
LAB_COST = 134
CASTLE_PROD = 136
FORT_ERA = 351
HOME_FORT = 353
BUILD_FORT = 354
START_SITES = (52, 100)
TEMPLE_HOLY = 427
MERC_COST = 271
MERC_COST_MEASURED = {34: 25}     # nation -> value seen in the GUI's asking price (E30, ea_diff_game t10)


def values(nation: int | None, attr: int) -> list[int]:
    out = []
    for a, v in STATIC.nation_attributes.get(nation or -1, []):
        if a == attr:
            try:
                out.append(int(v))
            except ValueError:
                continue
    return out


def first(nation: int | None, attr: int) -> int | None:
    v = values(nation, attr)
    return v[0] if v else None


def temple_cost(nation: int | None) -> Fact | None:
    v = first(nation, TEMPLE_COST)
    return None if v is None else Fact(v, HYPOTHESIS, "nation attribute 133 (#templecost)" + _vanilla_note(
        "; matches the manual for Man, Marverni, Gath and E17 for Ind"))


def lab_cost(nation: int | None) -> Fact | None:
    v = first(nation, LAB_COST)
    return None if v is None else Fact(v, HYPOTHESIS, "nation attribute 134 (#labcost)" + _vanilla_note(
        "; matches the manual for Arcoscephale"))


def _vanilla_note(text: str) -> str:
    """The manual comparison only holds for vanilla data (a mod nation's price is the mod's: hellenika T1)."""
    from ...staticdata import datasets
    return text if datasets.current().is_vanilla else " from the mod's nation data"


def merc_cost_percent(nation: int | None) -> Fact:
    """Percent added to every mercenary company's price for this nation (0 without the attribute)."""
    v = first(nation, MERC_COST)
    if v is None:
        return Fact(0, CONFIRMED, "no nation attribute 271 (#merccost): the asking price is the turn file's price "
                                  "(GUI: Ind t21, Arcoscephale t10)")
    if MERC_COST_MEASURED.get(nation) == v:
        return Fact(v, CONFIRMED, f"nation attribute 271 (#merccost) {v}%: the GUI's asking prices agree (E30)")
    return Fact(v, HYPOTHESIS, f"nation attribute 271 (#merccost) {v}%; measured for Muspelheim only (E30)")


def castle_prod(nation: int | None) -> int:
    return first(nation, CASTLE_PROD) or 0


def home_fort(nation: int | None) -> Fact | None:
    v = first(nation, HOME_FORT)
    return None if v is None else Fact(v, HYPOTHESIS, "nation attribute 353 (#homefort); equals the capital fort byte in the fixtures")


def first_fort(nation: int | None) -> Fact:
    v = first(nation, BUILD_FORT)
    if v is None:
        return Fact(1, HYPOTHESIS, "Palisades: no #buildfort attribute (354) for this nation; Ind built type 1 (E13)")
    return Fact(v, HYPOTHESIS, "nation attribute 354 (#buildfort)")


def fort_era(nation: int | None) -> int | None:
    return first(nation, FORT_ERA)


def temples_per_holy(nation: int | None) -> int:
    """Temples per +1 to the Holy limit: 1 for nations with attribute 427 (Ind, Piconye), 5 otherwise."""
    return 1 if first(nation, TEMPLE_HOLY) else 5


def start_sites(nation: int | None) -> list[int]:
    out = []
    for a in START_SITES:
        out += values(nation, a)
    return out
