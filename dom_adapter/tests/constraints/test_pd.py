"""Province defence line-ups and wall defenders against foxgame's battles (RE_LOG E89)."""
import json
from collections import Counter

import pytest

from dom_adapter.constraints.knowledge import pd as PD

from .conftest_paths import FIXTURES

CASES = json.loads((FIXTURES / "pd" / "foxgame_pd_battles.json").read_text(encoding="utf-8"))["cases"]
ULM, MARIGNON = 60, 61


def _predict(c: dict, pd: int) -> dict | None:
    d = PD.lineup(c["nation"], pd, fort=bool(c["fort_type"]), poptype=c["poptype"], underwater=c["underwater"],
                  enchantments=c["enchantments"], fort_type=c["fort_type"] or None)
    return (d or {}).get("storm") if c["kind"] == "storm" else d


def _composition(d: dict) -> Counter:
    out = Counter({r["unit"]: r["count"] for r in d["units"]})
    out.update(x["unit"] for x in d["commanders"])
    return out


@pytest.mark.parametrize("c", CASES, ids=[f"T{c['turn']}-{c['name']}-{c['kind']}" for c in CASES])
def test_lineup_matches_foxgame_battles(c):
    d = _predict(c, c["pd_fought"])
    assert d["defenders"] == c["total"]
    assert _composition(d) == Counter({int(u): n for u, n in c["defenders"].items()})


def test_storm_meets_the_walls_not_the_pd():
    """Ulm's capital at PD 25: the old estimate was the field PD (45); the storm met 48 + 48 on the walls."""
    d = PD.lineup(ULM, 25, fort=True, fort_type=4)
    assert d["defenders"] == 45 and d["storm"]["defenders"] == 98
    assert PD.lineup(ULM, 15, fort=True, fort_type=3)["storm"]["defenders"] == \
        PD.lineup(ULM, 35, fort=True, fort_type=3)["storm"]["defenders"] == 74
    walls_only = PD.lineup(MARIGNON, 0, fort=True, fort_type=2)       # a lost province, the fort still held
    assert walls_only["defenders"] == 0 and walls_only["storm"]["defenders"] == 64
    assert PD.short(d) == "~45 defenders, ~98 on the walls at a storm"
    assert PD.short(d, storm=False) == "~45 defenders" and PD.short(d, field=False) == "~98 on the walls at a storm"
    assert "a storm meets ~98 on the walls: 48 " in PD.text(d)
    one_off = PD.walls(ULM, 10)                                       # Bramble Fort: level guessed from its walls
    assert one_off["range"][0] < one_off["range"][1]


def test_raised_pd_fights_at_the_new_value():
    """Faircliff T95: the brief showed PD 30 (~84), Marignon raised it to 50 in the turn and 164 fought."""
    c = next(c for c in CASES if c["turn"] == 95 and c["province"] == 31)
    assert _predict(c, c["pd_shown"])["defenders"] == 84 and _predict(c, c["pd_fought"])["defenders"] == 164


def test_mechanical_militia_only_for_the_caster():
    row = {"spell": {"name": "Mechanical Militia"}, "nation": {"id": MARIGNON}}
    assert PD.lineup(MARIGNON, 50, fort=True, enchantments=[row])["defenders"] == 297
    assert PD.lineup(ULM, 50, fort=True, enchantments=[row])["defenders"] == PD.lineup(ULM, 50, fort=True)["defenders"]


def test_ranges_where_a_factor_is_not_measured():
    fata = PD.lineup(MARIGNON, 20, fort=True, enchantments=["Fata Morgana"])     # the manual only
    lo, hi = fata["range"]
    assert lo == fata["defenders"] == 44 + 40 + 20 + 1 and hi == lo + 41 + 21 + 2
    assert PD.short(fata) == f"~{lo}-{hi} defenders"
    unknown_pop = PD.lineup(ULM, 10, fort=False, poptype=None)
    assert unknown_pop["range"] == [1, 31] and PD.text(unknown_pop).startswith("~1-31 defenders")
    assert PD.short(PD.lineup(ULM, 25, fort=True)) == "~45 defenders"        # no spread: a single number


def test_of_province_reads_sea_fort_owner_and_enchantments():
    p = {"visible": True, "defence": 60, "owner": {"id": MARIGNON}, "fort_type": 0, "population_type": {"id": 72},
         "terrain_mask": 4}
    ench = [{"spell": {"name": "Mechanical Militia"}, "nation": {"id": MARIGNON}}]
    assert PD.of_province(p)["defenders"] == 122                      # 120 Mermen, 2 Merman Captains
    assert PD.of_province(p, ench)["defenders"] == 285
    fort = {"visible": True, "defence": 0, "owner": {"id": ULM}, "fort_owner": MARIGNON, "fort_type": 3,
            "terrain_mask": 0}
    assert PD.of_province(fort)["storm"]["defenders"] == 95          # Marignon's castle walls
