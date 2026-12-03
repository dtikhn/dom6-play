"""Start a new game from a run archive's turn-1 state: the same map, start positions, thrones and province names.

    python tools/replay_game.py <run turn-1 dir> <source save dir> <new game name> [--old-dataset KEY]

From the turn-1 snapshot (`dom_agent/runs/<game>/turns/t001`): `ftherlnd`, every `.trn`, the `.map` files; the
`.d6m` images from the source game's save folder; each LLM seat's pristine turn-1 order file (`.2h.orig`) as its
`.2h`, the others' `.2h` as they are. The new folder goes next to the source one.

`--old-dataset KEY`: the compiled data set (`%LOCALAPPDATA%/dom_adapter/datasets/<KEY>`) of the mod version the
snapshot was made with. When a mod update renumbered its spells (Hellenika 2026-11-29: own `#newspell`s +4), the
known-spell lists of the turn and order files still hold the old numbers; they are rewritten to the current ones by
name (spells of the same name keep their order). The host rebuilds those lists at the first hosting anyway (E75);
this is for the seats' first turn.
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def spell_names(root: Path | None) -> dict[int, str]:
    from dom_adapter.staticdata import datasets
    from dom_adapter.staticdata.loader import STATIC
    ds = datasets.VANILLA_SET if root is None else datasets.DataSet(key=root.name, root=root)
    with datasets.use(ds):
        return {i: (r.get("name") or "") for i, r in STATIC.spells.items()}


def renumber(old: dict[int, str], new: dict[int, str]) -> dict[int, int]:
    """old id -> new id, by name and the order of same-named spells; ids whose name did not change are left out."""
    def ranks(table):
        out, seen = {}, {}
        for i in sorted(table):
            n = table[i]
            out[i] = (n, seen.get(n, 0))
            seen[n] = seen.get(n, 0) + 1
        return out
    by_key = {k: i for i, k in ranks(new).items()}
    out = {}
    for i, k in ranks(old).items():
        j = by_key.get(k)
        if j is not None and j != i:
            out[i] = j
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("snapshot", type=Path)
    ap.add_argument("source", type=Path)
    ap.add_argument("name")
    ap.add_argument("--old-dataset")
    args = ap.parse_args()
    dst = args.source.parent / args.name
    if dst.exists():
        print(f"{dst} exists: remove it first", file=sys.stderr)
        return 2
    dst.mkdir()
    for f in args.snapshot.iterdir():
        if f.suffix in (".trn", ".map") or f.name == "ftherlnd":
            shutil.copy(f, dst / f.name)
        elif f.name.endswith(".2h.orig"):
            shutil.copy(f, dst / f.name[:-len(".orig")])
    for f in args.snapshot.glob("*.2h"):
        if not (dst / f.name).exists():
            shutil.copy(f, dst / f.name)
    for f in args.source.glob("*.d6m"):
        shutil.copy(f, dst / f.name)

    if args.old_dataset:
        from dom_adapter.model.game import load_game, load_orders
        base = Path(os.environ["LOCALAPPDATA"]) / "dom_adapter" / "datasets"
        gs = load_game(next(dst.glob("*.trn")))                 # activates the current data set of the game's mods
        from dom_adapter.staticdata import datasets
        cur = datasets.current()
        mapping = renumber(spell_names(base / args.old_dataset), spell_names(cur.root))
        datasets.activate(cur)
        print(f"{len(mapping)} spell numbers moved")
        for f in sorted(dst.glob("*.trn")) + sorted(dst.glob("*.2h")):
            st = load_game(f) if f.suffix == ".trn" else load_orders(f)
            try:
                nation = st.doc.body.child("nation")
            except KeyError:
                continue                                        # a pretender file: no spell list
            n = 0
            for fld in nation.child("known_spells").children:
                if getattr(fld, "name", "") != "end" and fld.value in mapping:
                    fld.value = mapping[fld.value]
                    n += 1
            if n:
                f.write_bytes(st.doc.serialize())
            print(f"{f.name}: {n} known spells renumbered")
    print(f"created {dst}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
