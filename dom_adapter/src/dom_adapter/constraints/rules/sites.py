"""The site-search order (manual 3.4.6)."""
from __future__ import annotations

from ..evidence import HYPOTHESIS
from ..finding import warn
from ..registry import GROUP_ADVISORY, rule
from .rituals import boosted_paths

# manual 3.4.6: "a mage must have skill in the magic path of the site equal to the difficulty level of the site".
# The manual adds that no search needs more than level 4, but MagicSites.csv has sites at levels 5 and 6, so the
# commander's level is not capped. A site-revealing spell records its path(s) at 9, the maximum (RE_LOG E25).
LETTERS = dict(zip(("fire", "air", "water", "earth", "astral", "death", "nature", "glamour", "blood", "holy"), "FAWESDNGBH"))


def short(levels: dict) -> str:
    """Path levels as letters in the game's order (F1E2H1), "-" when none."""
    return "".join(f"{L}{levels[p]}" for p, L in LETTERS.items() if levels.get(p)) or "-"


@rule("search_sites", "SEARCH_NOTHING_NEW", severity="warning", evidence=HYPOTHESIS, group=GROUP_ADVISORY, tags=("sites",),
      sources=("manual 3.4.6: a search finds every site of a path up to the searcher's level",
               "province search levels in the turn file (RE_LOG E25: 12 of 12 searches recorded the searcher's paths)",
               "user 2026-11-08: site-revealing spells raise the path(s) they reveal to 9, the maximum",
               "user 2026-11-08: path boosters from items count for the search, as for rituals"))
def nothing_new(order: dict, ctx):
    """A search finds nothing new when the province was already searched at the commander's level or higher in
    every path the commander has (a path revealed by a spell stands at 9)."""
    cnr = order["cnr"]
    loc = ctx.location(cnr)
    p = ctx.province(loc) if loc is not None and loc >= 0 else None
    if p is None or "searched" not in p:
        return None
    done = p["searched"]
    lv, _ = boosted_paths(ctx, cnr)
    lv = {path: n for path, n in lv.items() if n}
    if any(n > done.get(path, 0) for path, n in lv.items()):
        return None
    if not lv:
        return warn("SEARCH_NOTHING_NEW", f"commander {cnr} has no magic path and no priest level: a search finds nothing",
                    "send a mage or a priest", evidence=HYPOTHESIS, data={"province": loc, "searched": done})
    return warn("SEARCH_NOTHING_NEW",
                f"commander {cnr} ({short(lv)}) cannot find a new site in province {loc} {p['name']}: it was already "
                f"searched at {short(done)}",
                "a search finds the sites of each path up to the searcher's level; send a commander with a higher level "
                "or another path", evidence=HYPOTHESIS, data={"province": loc, "searched": done, "commander_paths": lv})
