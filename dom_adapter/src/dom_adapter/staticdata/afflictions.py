"""Afflictions: the unit record's u64 mask (RE_LOG E27) decoded with the dom6inspector table.

`afflictions.csv` gives one bit per affliction; the same mask also carries a few battle-only states (burn,
sleep, webbed ...) that should not survive a battle. `EFFECTS` says what an affliction does to a commander's
strategic use, with the evidence behind each statement.
"""
from __future__ import annotations

import csv
from functools import lru_cache

from .loader import VANILLA

DISEASE = 1
STARVING = 4
FEEBLE_MINDED = 0x2000000
MUTE = 0x400000
DEMENTIA = 0x2000000000

# name -> (what it means for a commander, evidence, source)
EFFECTS: dict[str, tuple[str, str, str]] = {
    "feeble minded": ("no magic: no research, rituals, forging, site searches or battle spells, and no magic or undead "
                      "leadership from its paths (it cannot lead magic beings or undead)",
                      "confirmed for research and leadership", "cc35 T25: the host rejected a feebleminded mage's "
                      "research (E27); ulm60 T69: 45 magic beings transferred to a feeble-minded pretender stayed behind; "
                      "the rest: manual 7.10 and player knowledge"),
    "mute": ("magic impaired (spellcasting and path levels reduced)", "hypothesis", "user 2026-11-09"),
    "dementia": ("research points halved", "hypothesis", "manual 8.8"),
    "disease": ("loses hit points every month until healed (undead are not affected)", "hypothesis",
                "manual 3.4.1.10.1, 5.0.3"),
    "limp": ("commander: -4 map move", "hypothesis", "manual 7.10"),
    "crippled": ("commander: loses 75% of its map move", "hypothesis", "manual 7.10"),
    "starving": ("-4 morale; 5% chance a month to become diseased, 50% when starving again", "hypothesis",
                 "manual 3.4.1.10.1"),
    "blind": ("fights blind", "hypothesis", "manual 7.10"),
    "battle fright": ("lower morale in battle", "hypothesis", "manual 7.10"),
}


@lru_cache(maxsize=None)
def table() -> tuple[tuple[int, str], ...]:
    with open(VANILLA / "afflictions.csv", encoding="utf-8", errors="replace", newline="") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    return tuple((int(r["bit_value"]), r["bit_name"].strip()) for r in rows if r.get("bit_value", "").isdigit())


def names(mask: int | None) -> list[str]:
    """The afflictions in a mask. Bits the table has no name for (2048, which comes with disease on ai40, 2^35,
    2^38, 2^40) are left out: `afflictions_mask` on the unit still has them."""
    if not mask:
        return []
    return [n for bit, n in table() if mask & bit and not n.lower().startswith("unknown")]


def tag(name: str) -> str:
    """Short tag for compact listings: 'feeble minded' -> 'feeble_minded'."""
    return "_".join(name.lower().split())


def effects(mask: int | None) -> list[dict]:
    out = []
    for n in names(mask):
        e = EFFECTS.get(n)
        out.append({"name": n, **({"effect": e[0], "evidence": e[1], "source": e[2]} if e else {})})
    return out
