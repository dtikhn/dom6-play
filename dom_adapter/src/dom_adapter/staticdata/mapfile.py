"""Parser for Dominions 6 text .map files (terrain, names, neighbours, gates)."""
from __future__ import annotations

import re
import shlex
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class MapData:
    title: str = ""
    terrain: dict[int, int] = field(default_factory=dict)
    names: dict[int, str] = field(default_factory=dict)
    neighbours: dict[int, set[int]] = field(default_factory=dict)
    neighbour_spec: dict[tuple[int, int], int] = field(default_factory=dict)
    gates: dict[int, int] = field(default_factory=dict)
    links: set[tuple[int, int]] = field(default_factory=set)     # between planes, both directions (from the turn file)
    starts: list[int] = field(default_factory=list)
    size: tuple[int, int] | None = None

    def adjacent(self, p: int) -> list[int]:
        return sorted(self.neighbours.get(p, ()))

    def add_link(self, a: int, b: int) -> None:
        """A link between planes (a cave entrance): a neighbour like any other, with no special border."""
        self.links.update({(a, b), (b, a)})
        self.neighbours.setdefault(a, set()).add(b)
        self.neighbours.setdefault(b, set()).add(a)

    def linked(self, p: int) -> list[int]:
        """The provinces on other planes that `p` connects to."""
        return sorted(b for a, b in self.links if a == p)

    def border(self, a: int, b: int) -> int:
        """#neighbourspec flags of the border a-b: 1 mountain pass, 2 river, 4 impassable, 8 road (0 plain)."""
        return self.neighbour_spec.get((a, b), self.neighbour_spec.get((b, a), 0))

    def shifted(self, offset: int) -> "MapData":
        """The same map with every province id moved by `offset`: a plane file numbers its
        provinces from 1, the turn file from the plane's `first_prov`."""
        if not offset:
            return self
        return MapData(title=self.title, terrain={k + offset: v for k, v in self.terrain.items()},
                       names={k + offset: v for k, v in self.names.items()},
                       neighbours={a + offset: {b + offset for b in bs} for a, bs in self.neighbours.items()},
                       neighbour_spec={(a + offset, b + offset): s for (a, b), s in self.neighbour_spec.items()},
                       gates={k + offset: v for k, v in self.gates.items()},
                       links={(a + offset, b + offset) for a, b in self.links}, starts=[s + offset for s in self.starts], size=self.size)

    def merge(self, other: "MapData") -> None:
        self.terrain.update(other.terrain)
        self.names.update(other.names)
        for a, bs in other.neighbours.items():
            self.neighbours.setdefault(a, set()).update(bs)
        self.neighbour_spec.update(other.neighbour_spec)
        self.gates.update(other.gates)
        self.links |= other.links


def parse_map(path: Path) -> MapData:
    m = MapData()
    for raw in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.split("--", 1)[0].strip()
        if not line.startswith("#"):
            continue
        try:
            parts = shlex.split(line)
        except ValueError:
            parts = line.split()
        cmd, args = parts[0].lower(), parts[1:]
        try:
            if cmd == "#dom2title":
                m.title = " ".join(args)
            elif cmd == "#mapsize" and len(args) >= 2:
                m.size = (int(args[0]), int(args[1]))
            elif cmd == "#terrain" and len(args) >= 2:
                m.terrain[int(args[0])] = int(args[1])
            elif cmd == "#landname" and len(args) >= 2:
                m.names[int(args[0])] = args[1]
            elif cmd == "#neighbour" and len(args) >= 2:
                a, b = int(args[0]), int(args[1])
                m.neighbours.setdefault(a, set()).add(b)
                m.neighbours.setdefault(b, set()).add(a)
            elif cmd == "#neighbourspec" and len(args) >= 3:
                a, b, s = int(args[0]), int(args[1]), int(args[2])
                m.neighbour_spec[(a, b)] = s
                m.neighbour_spec[(b, a)] = s
            elif cmd == "#gate" and len(args) >= 2:
                m.gates[int(args[0])] = int(args[1])
            elif cmd == "#start" and args:
                m.starts.append(int(args[0]))
        except ValueError:
            continue
    return m


def find_map_files(game_dir: Path, map_file: str) -> list[Path]:
    """Main map plus plane files (<name>_plane2.map ...) and random-map underworld."""
    out = []
    base = Path(map_file).stem
    for cand in [game_dir / map_file, game_dir / f"{base}_plane2.map", game_dir / f"__under_{base[len('__randommap_'):]}.map" if base.startswith("__randommap_") else None]:
        if cand and cand.exists():
            out.append(cand)
    return out
