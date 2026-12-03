"""File version tags (header `version`) and what changed with them (docs/RE_LOG.md E2, E69).

The tag is one above the game version: 638 = game 6.37, 640 = game 6.39. Tag 639 (game 6.38) has not been seen;
it is assumed to share 6.39's rules, which came with 6.38 according to players.

6.38/6.39 changed no layout (E69: every stage of .trn, .2h and ftherlnd written by the 6.39 host parses to the end
with the 6.37 parsers, byte-exact). It changed values in a player's turn file:
  - other nations' score rows: still one per nation and turn, but provinces, forts, income, gems... are 0
  - other nations' site searches and found sites: left out of each province's lists (only own and allies')
  - the event log of a province out of sight: empty

6.40 (tag 641, E79) added one record to the settings: a list of i16 values ended by a 0, after the version string
(meaning unknown). Nothing else in the layout changed.
"""
from __future__ import annotations

CHECKED = frozenset({638, 640, 641})    # tags whose files were checked to parse completely (E69 for 640, E79 for 641)
NEWEST_CHECKED = max(CHECKED)


def game_version(tag: int | None) -> str | None:
    """'6.39' for tag 640."""
    if not tag:
        return None
    return f"{(tag - 1) // 100}.{(tag - 1) % 100:02d}"


def checked(tag: int | None) -> bool:
    return tag in CHECKED


def rival_info_hidden(tag: int | None) -> bool:
    """6.38+: rivals' score rows zeroed, rivals' searches and sites left out, no events of provinces out of sight."""
    return (tag or 0) >= 639
