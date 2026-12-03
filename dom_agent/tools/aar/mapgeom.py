"""Province shapes from the game's map image files (.d6m), as simplified SVG paths.

A .d6m holds a header, then two u16 planes of width x height: the second is the province number of every pixel
(0 = nothing, rows bottom-up). Borders are traced on a downsampled grid as chains shared by the two provinces
they separate, so fills and border lines line up exactly.

    python tools/aar/mapgeom.py [--game foxgame]
"""
from __future__ import annotations

import argparse
import json
import math
import os
import struct
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]


def read_ids(path: Path) -> np.ndarray:
    b = path.read_bytes()
    _, _, w, h = struct.unpack_from("<4I", b, 0)
    hdr = len(b) - w * h * 4
    ids = np.frombuffer(b, dtype="<u2", offset=hdr + w * h * 2).reshape(h, w)
    return ids[::-1].copy()       # top row first


def downsample(ids: np.ndarray, f: int, nprov: int) -> np.ndarray:
    h, w = ids.shape
    h2, w2 = h // f, w // f
    blocks = ids[:h2 * f, :w2 * f].reshape(h2, f, w2, f).transpose(0, 2, 1, 3).reshape(h2, w2, f * f)
    blocks = np.where(blocks > nprov, 0, blocks)
    srt = np.sort(blocks, axis=2)
    # mode of each block: the value with the longest run in the sorted block
    best = srt[:, :, 0].copy()
    bestn = np.ones((h2, w2), dtype=np.int32)
    run = np.ones((h2, w2), dtype=np.int32)
    for k in range(1, f * f):
        same = srt[:, :, k] == srt[:, :, k - 1]
        run = np.where(same, run + 1, 1)
        upd = run > bestn
        best = np.where(upd, srt[:, :, k], best)
        bestn = np.where(upd, run, bestn)
    return best.astype(np.int32)


def clean(g: np.ndarray, min_cells: int = 14) -> np.ndarray:
    """Give specks (small detached pieces of a province) to the neighbour that surrounds them."""
    h, w = g.shape
    lab = np.zeros((h, w), dtype=np.int32)
    comps = []
    n = 0
    for y in range(h):
        for x in range(w):
            if lab[y, x]:
                continue
            n += 1
            v = g[y, x]
            stack = [(y, x)]
            lab[y, x] = n
            cells = []
            while stack:
                cy, cx = stack.pop()
                cells.append((cy, cx))
                for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
                    if 0 <= ny < h and 0 <= nx < w and not lab[ny, nx] and g[ny, nx] == v:
                        lab[ny, nx] = n
                        stack.append((ny, nx))
            comps.append((v, cells))
    biggest = {}
    for v, cells in comps:
        biggest[v] = max(biggest.get(v, 0), len(cells))
    for v, cells in comps:
        if len(cells) >= min_cells and (len(cells) == biggest[v] or len(cells) >= 60):
            continue
        if len(cells) == biggest[v]:
            continue
        around = Counter()
        cs = set(cells)
        for cy, cx in cells:
            for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
                if 0 <= ny < h and 0 <= nx < w and (ny, nx) not in cs:
                    around[int(g[ny, nx])] += 1
        if around:
            to = around.most_common(1)[0][0]
            for cy, cx in cells:
                g[cy, cx] = to
    return g


def trace(g: np.ndarray):
    """-> chains: list of (a, b, [(x, y), ...]) with a < b the provinces on either side."""
    h, w = g.shape
    p = np.zeros((h + 2, w + 2), dtype=np.int32)
    p[1:-1, 1:-1] = g
    edges = defaultdict(list)          # pair -> [(v1, v2)]
    deg = Counter()
    ys, xs = np.nonzero(p[:-1, :] != p[1:, :])       # horizontal edges, between row y and y+1
    for y, x in zip(ys.tolist(), xs.tolist()):
        a, b = int(p[y, x]), int(p[y + 1, x])
        v1, v2 = (x, y + 1), (x + 1, y + 1)
        edges[(min(a, b), max(a, b))].append((v1, v2))
        deg[v1] += 1
        deg[v2] += 1
    ys, xs = np.nonzero(p[:, :-1] != p[:, 1:])       # vertical edges, between column x and x+1
    for y, x in zip(ys.tolist(), xs.tolist()):
        a, b = int(p[y, x]), int(p[y, x + 1])
        v1, v2 = (x + 1, y), (x + 1, y + 1)
        edges[(min(a, b), max(a, b))].append((v1, v2))
        deg[v1] += 1
        deg[v2] += 1
    chains = []
    for pair, es in edges.items():
        adj = defaultdict(list)
        for i, (v1, v2) in enumerate(es):
            adj[v1].append((v2, i))
            adj[v2].append((v1, i))
        used = [False] * len(es)

        def walk(start, first):
            pts = [start]
            cur, (nxt, ei) = start, first
            while True:
                used[ei] = True
                pts.append(nxt)
                cur = nxt
                if deg[cur] != 2 or len(adj[cur]) != 2:
                    break
                cand = [(v, i) for v, i in adj[cur] if not used[i]]
                if not cand:
                    break
                nxt, ei = cand[0]
            return pts

        for v in list(adj):
            if deg[v] != 2 or len(adj[v]) != 2:
                for step in adj[v]:
                    if not used[step[1]]:
                        chains.append((pair[0], pair[1], walk(v, step)))
        for i, (v1, v2) in enumerate(es):        # closed loops with no junction
            if not used[i]:
                chains.append((pair[0], pair[1], walk(v1, (v2, i))))
    return chains


def rdp(pts, eps):
    if len(pts) < 3:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        (x1, y1), (x2, y2) = pts[i], pts[j]
        dx, dy = x2 - x1, y2 - y1
        n = math.hypot(dx, dy) or 1e-9
        best, bi = 0.0, -1
        for k in range(i + 1, j):
            d = abs((pts[k][0] - x1) * dy - (pts[k][1] - y1) * dx) / n if n > 1e-6 else math.hypot(pts[k][0] - x1, pts[k][1] - y1)
            if d > best:
                best, bi = d, k
        if best > eps and bi > 0:
            keep[bi] = True
            stack.append((i, bi))
            stack.append((bi, j))
    return [p for p, k in zip(pts, keep) if k]


def simplify(pts, eps):
    closed = pts[0] == pts[-1] and len(pts) > 3
    if closed:      # split a loop in two so the simplifier has distinct end points
        m = len(pts) // 2
        return rdp(pts[:m + 1], eps)[:-1] + rdp(pts[m:], eps)
    return rdp(pts, eps)


def chaikin(pts, rounds=2):
    closed = pts[0] == pts[-1] and len(pts) > 3
    for _ in range(rounds):
        if len(pts) < 3:
            break
        out = []
        n = len(pts)
        rng = range(n - 1)
        for i in rng:
            (x1, y1), (x2, y2) = pts[i], pts[i + 1]
            out.append((0.75 * x1 + 0.25 * x2, 0.75 * y1 + 0.25 * y2))
            out.append((0.25 * x1 + 0.75 * x2, 0.25 * y1 + 0.75 * y2))
        if closed:
            out.append(out[0])
        else:
            out = [pts[0]] + out + [pts[-1]]
        pts = out
    return pts


def path_d(pts, close=False) -> str:
    s = "M" + " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    return s + ("Z" if close else "")


def rings(chains_of):
    """Stitch a province's chains into closed rings."""
    todo = list(chains_of)
    out = []
    while todo:
        ring = list(todo.pop())
        while ring[0] != ring[-1]:
            for i, c in enumerate(todo):
                if c[0] == ring[-1]:
                    ring += c[1:]
                    todo.pop(i)
                    break
                if c[-1] == ring[-1]:
                    ring += c[::-1][1:]
                    todo.pop(i)
                    break
            else:
                break
        out.append(ring)
    return out


def build(path: Path, nprov: int, offset: int, f: int, scale: float) -> dict:
    ids = read_ids(path)
    g = clean(downsample(ids, f, nprov))
    h, w = g.shape
    chains = trace(g)
    smooth = []
    for a, b, pts in chains:
        key = [tuple(pts[0]), tuple(pts[-1])]
        s = chaikin(simplify([(float(x), float(y)) for x, y in pts], 1.6), 2)
        s = [(x * scale, y * scale) for x, y in s]
        smooth.append((a, b, key, s))
    by_prov = defaultdict(list)
    for a, b, key, s in smooth:
        for p in (a, b):
            if p:
                by_prov[p].append(s)
    provs = {}
    for p, cs in by_prov.items():
        # stitch on rounded end points
        rs = rings([[(round(x, 1), round(y, 1)) for x, y in c] for c in cs])
        ys, xs = np.nonzero(g == p)
        provs[p + offset] = {"d": "".join(path_d(r, True) for r in rs if len(r) > 3),
                             "cx": round(float(xs.mean()) * scale, 1), "cy": round(float(ys.mean()) * scale, 1),
                             "area": int(len(xs))}
    borders = defaultdict(list)
    for a, b, key, s in smooth:
        borders[(a + offset if a else 0, b + offset if b else 0)].append(path_d(s))
    return {"w": round(w * scale, 1), "h": round(h * scale, 1), "f": f, "scale": scale, "img_h": ids.shape[0],
            "provs": provs,
            "borders": [{"a": a, "b": b, "d": "".join(ds)} for (a, b), ds in borders.items()]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", default="foxgame")
    a = ap.parse_args()
    d = Path(os.path.expandvars(r"%APPDATA%\Dominions6\savedgames")) / a.game
    out = {"surface": build(d / f"__randommap_srvgame_{a.game}.d6m", 84, 0, 4, 1.0),
           "caves": build(d / f"__under_srvgame_{a.game}.d6m", 56, 84, 4, 1.0)}
    dst = ROOT / "runs" / a.game / "aar_work" / "mapgeom.json"
    dst.write_text(json.dumps(out), encoding="utf-8")
    for k, v in out.items():
        print(k, v["w"], v["h"], len(v["provs"]), "provinces", len(v["borders"]), "border pairs",
              sum(len(p["d"]) for p in v["provs"].values()) // 1024, "KB fills",
              sum(len(b["d"]) for b in v["borders"]) // 1024, "KB borders")


if __name__ == "__main__":
    main()
