"""Distances on the map, for ritual range.

Range is counted in provinces along neighbour links from the caster's province
(manual: "Rng: range in number of provinces"). `no_water` (spell attribute
705, #nowatertrace) forbids passing through sea provinces, `no_land` (706,
#nolandtrace) through land provinces; the target itself may be either.
Planes are separate maps joined by cave entrances, which the turn file lists
among each province's neighbours (RE_LOG E26); a distance across planes goes
through them, one province per entrance. That they count as one step for
ritual range, as for movement, is a hypothesis.
"""
from __future__ import annotations

from collections import deque

from ...staticdata import terrain as T


def distances(neighbours, terrain_of, src: int, *, limit: int | None = None, no_water: bool = False,
              no_land: bool = False) -> dict[int, int]:
    """Breadth-first distances from `src`. `neighbours(p)` lists adjacent provinces,
    `terrain_of(p)` returns the terrain mask."""
    dist = {src: 0}
    q = deque([src])
    while q:
        p = q.popleft()
        d = dist[p]
        if limit is not None and d >= limit:
            continue
        if p != src:
            sea = T.is_sea(terrain_of(p))
            if (no_water and sea) or (no_land and not sea):
                continue          # may be reached, not passed through
        for n in neighbours(p):
            if n not in dist:
                dist[n] = d + 1
                q.append(n)
    return dist


def distance(neighbours, terrain_of, src: int, dst: int, **kw) -> int | None:
    return distances(neighbours, terrain_of, src, **kw).get(dst)
