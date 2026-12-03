"""Dominions 6 terrain bits.

Source: Dominions 6 Map Making Manual, "Terrain Type in the Map File" (the
common and rare terrain mask tables). The same 64-bit mask is stored in the
turn file's province record and in the .map `#terrain` lines.

The turn file has two masks per province (RE_LOG E53). `terrain` is the map
file's mask; a random map's has no forest, swamp, waste, farm or highlands,
the game deals those out when it creates the game. `terrain_cur` is the
terrain the game plays with and shows, but only for provinces the player has
seen: in the others it is blanked down to bit 32 (and the sea bit). So the
terrain of a province is `terrain_cur` when seen, else the map mask with the
land type unknown: `effective()`.
`map_terrain_types.csv` from the inspector carries older labels (it calls
2^23 "(Internal) Darkness"; in Dominions 6 it is Mountains, and 2^4 is
Highlands), so names come from here.
"""
from __future__ import annotations

SMALL, LARGE, SEA, FRESHWATER = 1, 2, 4, 8
HIGHLANDS, SWAMP, WASTE, FOREST, FARM = 16, 32, 64, 128, 256
NOSTART, MANY_SITES, DEEP, CAVE = 512, 1024, 2048, 4096
MOUNTAINS = 1 << 23
UNSEEN = 1 << 32           # terrain_cur only: the player has not seen the province, the mask is blanked
CAVE_WALL = 1 << 36

NAMES: dict[int, str] = {
    SMALL: "Small Province", LARGE: "Large Province", SEA: "Sea", FRESHWATER: "Freshwater",
    HIGHLANDS: "Highlands", SWAMP: "Swamp", WASTE: "Waste", FOREST: "Forest", FARM: "Farm",
    NOSTART: "No Start", MANY_SITES: "Many Sites", DEEP: "Deep Sea", CAVE: "Cave",
    1 << 13: "Fire Sites (map-making hint)", 1 << 14: "Air Sites (map-making hint)", 1 << 15: "Water Sites (map-making hint)", 1 << 16: "Earth Sites (map-making hint)",
    1 << 17: "Astral Sites (map-making hint)", 1 << 18: "Death Sites (map-making hint)", 1 << 19: "Nature Sites (map-making hint)", 1 << 20: "Glamour Sites (map-making hint)",
    1 << 21: "Blood Sites (map-making hint)", 1 << 22: "Holy Sites (map-making hint)",
    MOUNTAINS: "Mountains", 1 << 25: "Good Throne Location", 1 << 26: "Good Start Location",
    1 << 27: "Bad Throne Location", 1 << 30: "Warmer", 1 << 31: "Colder", CAVE_WALL: "Cave Wall",
}
# terrain words used by the manual's recruitment notes and spell conditions -> bits
KINDS: dict[str, int] = {
    "sea": SEA, "deep": DEEP, "highlands": HIGHLANDS, "mountains": MOUNTAINS, "swamp": SWAMP, "waste": WASTE,
    "forest": FOREST, "farm": FARM, "cave": CAVE, "freshwater": FRESHWATER, "cave wall": CAVE_WALL,
}
LAND_KINDS = HIGHLANDS | SWAMP | WASTE | FOREST | FARM | CAVE | MOUNTAINS
NOT_PLAINS = SEA | LAND_KINDS | CAVE_WALL      # a cave wall (most of a random map's cave plane) is solid rock, not plains


# what the map mask of a province never seen does not settle: the game deals these out (and takes map
# mountains and freshwater away) when it creates the game
DEALT = HIGHLANDS | SWAMP | WASTE | FOREST | FARM | MOUNTAINS | FRESHWATER
UNKNOWN_NAME = "Land type not seen"


def effective(cur: int | None, base: int | None) -> tuple[int, bool]:
    """(terrain mask, known) of a province from the turn file's two masks. Known: the player has seen the
    province and the mask is the game's own. Not known: the map file's mask, whose land type may differ."""
    cur, base = cur or 0, base or 0
    if cur & UNSEEN:
        return base, bool(base & (SEA | CAVE_WALL))       # seas and cave walls are what the map says
    return cur, True


def names(mask: int, known: bool = True) -> list[str]:
    out = [n for bit, n in sorted(NAMES.items()) if mask & bit]
    if not known:
        out.append(UNKNOWN_NAME)
    elif not mask & NOT_PLAINS:
        out.insert(0, "Plains")
    return out


def is_sea(mask: int) -> bool:
    return bool(mask & SEA)


def has(mask: int, kind: str) -> bool:
    if kind == "plains":
        return not mask & NOT_PLAINS
    if kind == "land":
        return not mask & SEA
    return bool(mask & KINDS[kind])


def kinds(mask: int, known: bool = True) -> list[str]:
    """The terrain words that apply to a province ("plains", "forest", "mountains", ...); "unknown" first
    for a province never seen, whose map mask does not tell the land type."""
    out = [k for k in KINDS if has(mask, k)]
    if not known:
        out.insert(0, "unknown")
    elif has(mask, "plains"):
        out.insert(0, "plains")
    return out
