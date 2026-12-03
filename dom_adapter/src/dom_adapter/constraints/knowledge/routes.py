"""Multi-turn moves: this month's stop on the way to a province that is not next door (RE_LOG E40).

The host does the routing. A move is stored as order 1 (sneak: 2) with parameter = where the army stops this
month and param2 = the destination; after each month the host writes the next stop itself (ea_diff_game t24/t25,
`tools/oracle/exp_e40.py`). So the order file only has to name a first stop the army can reach this month. A
neighbour always is; a province further off is legal only when the army's map move covers the way, and the host
drops the whole order when it does not. This module therefore picks a neighbour: the one with the fewest provinces
left to the destination over borders open this month, an own province before a foreign one.

The flag in param3 is 1 when the way is exactly two provinces (stop next door, destination next to the stop) and
0 otherwise: the GUI and the host both write it so (van3 t07_03, ea_diff_game t24, E40 F2).
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from ...staticdata import terrain as T
from .borders import crossing
from .sea import sea_entry


@dataclass(frozen=True)
class Route:
    path: list[int]                     # start .. destination, one province per step
    blocked: list[str] = field(default_factory=list)   # why no way was found (path is then empty)

    @property
    def first(self) -> int | None:
        return self.path[1] if len(self.path) > 1 else None

    @property
    def provinces(self) -> int:
        return max(len(self.path) - 1, 0)


def waypoint_flag(m, start: int | None, stop: int, end: int) -> int:
    """param3 of a move with a destination: 1 when the way is start -> stop -> end, province by province."""
    if m is None or start is None:
        return 0
    return int(stop in m.adjacent(start) and end in m.adjacent(stop))


def plan(ctx, cnr, start: int, end: int) -> Route:
    """The shortest way from start to end by provinces, over borders the army can cross this month and without
    sea provinces for an army that cannot enter water (the destination itself is not judged)."""
    m = ctx.map
    if m is None:
        return Route([], ["the map is not loaded"])
    e = sea_entry(ctx, cnr)
    dry = not T.is_sea(ctx.terrain_mask(start)) and not (e is not None and e.ok)
    blocked: list[str] = []

    def usable(a: int, b: int) -> bool:
        if dry and b != end and T.is_sea(ctx.terrain_mask(b)):
            return False
        x = crossing(ctx, cnr, a, b)
        if x.verdict != "open":
            if x.reason and x.reason not in blocked and len(blocked) < 4:
                blocked.append(x.reason)
            return False
        return True

    own = ctx.own_provinces
    prev: dict[int, int] = {start: start}
    queue = deque([start])
    while queue and end not in prev:
        a = queue.popleft()
        for b in sorted(m.adjacent(a), key=lambda p: (p not in own, p)):
            if b not in prev and usable(a, b):
                prev[b] = a
                queue.append(b)
    if end not in prev:
        return Route([], blocked or [f"no chain of neighbouring provinces leads from {start} to {end}"])
    path = [end]
    while path[-1] != start:
        path.append(prev[path[-1]])
    return Route(path[::-1])
