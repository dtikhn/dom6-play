"""Compile a mod stack into a data set folder, cached by content (plan 20).

    folder = compile_stack([ModRef, ...])

The folder is `<datasets root>/<key>/`, key = sha256 of (compiler version, vanilla data fingerprint, the ordered
(file name, sha256) list): the stack's order matters, because ids a mod takes without a number depend on what the
mods before it took. A folder is built in a temporary sibling and renamed into place, so a seat that reads it while
another one compiles never sees half a data set. `index.json` maps a file's name|folder|size|mtime to its sha256,
so a normal `dom` call does not hash a 7 MB file.

Datasets root: DOM_DATASETS, else %LOCALAPPDATA%/dom_adapter/datasets (never inside the repository).
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import shutil
import time
from pathlib import Path

from ..staticdata.loader import VANILLA
from .compiler import Compiler
from .locate import ModRef

COMPILER_VERSION = "7"


def datasets_root() -> Path:
    env = os.environ.get("DOM_DATASETS")
    if env:
        return Path(env)
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".cache")
    return Path(base) / "dom_adapter" / "datasets"


def _vanilla_fingerprint() -> str:
    h = hashlib.sha256()
    for name in ("SOURCE.md", "bless.tsv", "BaseU.csv", "spells.csv", "BaseI.csv"):
        p = VANILLA / name
        if p.exists():
            st = p.stat()
            h.update(f"{name}|{st.st_size}".encode())
    return h.hexdigest()[:16]


def _index_path() -> Path:
    return datasets_root() / "index.json"


def _file_sha(ref: ModRef) -> str:
    """The file's sha256, through the stat index when the file has not changed."""
    idx_p = _index_path()
    try:
        idx = json.loads(idx_p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        idx = {}
    k = ref.stat_key()
    if k in idx:
        return idx[k]
    sha = ref.sha256()
    idx[k] = sha
    try:
        idx_p.parent.mkdir(parents=True, exist_ok=True)
        tmp = idx_p.with_suffix(f".tmp{os.getpid()}")
        tmp.write_text(json.dumps(idx, indent=1), encoding="utf-8")
        os.replace(tmp, idx_p)
    except OSError:
        pass
    return sha


def stack_key(refs: list[ModRef]) -> tuple[str, list[dict]]:
    mods = [{"name": r.name, "folder": r.folder, "sha256": _file_sha(r), "path": str(r.path)} for r in refs]
    h = hashlib.sha256(f"{COMPILER_VERSION}|{_vanilla_fingerprint()}".encode())
    for m in mods:
        h.update(f"|{m['name']}|{m['sha256']}".encode())
    return h.hexdigest()[:20], mods


def compile_stack(refs: list[ModRef], force: bool = False) -> Path:
    key, mods = stack_key(refs)
    root = datasets_root()
    final = root / key
    if (final / "manifest.json").exists() and not force:
        return final
    root.mkdir(parents=True, exist_ok=True)
    tmp = root / f"{key}.tmp-{os.getpid()}"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir()
    t0 = time.perf_counter()
    comp = Compiler()
    for ref in refs:
        comp.apply_file(ref.path, ref.name)
    internal = classify_internal(comp)
    write(comp, tmp, internal)
    manifest = {"key": key, "compiler": COMPILER_VERSION, "mods": mods, "compiled_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "seconds": round(time.perf_counter() - t0, 2), "counts": dict(comp.report.counts),
                "events": comp.events, "errors": comp.report.errors[:500], "n_errors": len(comp.report.errors),
                "unresolved": comp.report.deferred_unresolved[:500],
                "unhandled": dict(comp.report.unhandled.most_common()),
                "id_policy": "spells without a number: 1500 up in load order (host-measured, RE_LOG E71); other "
                             "kinds: the modding manual's ranges (hypothesis)",
                "internal_counts": {k: len(v) for k, v in internal.items()}}
    (tmp / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    if final.exists():
        shutil.rmtree(final, ignore_errors=True)
    try:
        os.replace(tmp, final)
    except OSError:
        # another process installed the same key first: theirs is as good as ours
        shutil.rmtree(tmp, ignore_errors=True)
    return final


def classify_internal(comp: Compiler) -> dict[str, dict[str, str]]:
    """Mod machinery agents should not be offered: event-flag monsters and spells nobody can research.
    Only entities a mod made are considered; vanilla ones are never hidden."""
    out: dict[str, dict[str, str]] = {"unit": {}, "spell": {}}
    referenced: set[int] = set()
    for tbl in comp.by_nation.values():
        for r in tbl.rows:
            if (r.get("monster_number") or "").lstrip("-").isdigit():
                referenced.add(int(r["monster_number"]))
    for r in comp.nation_attrs.rows:
        if (r.get("raw_value") or "").isdigit():
            referenced.add(int(r["raw_value"]))
    for s in comp.sites.rows.values():
        for k in ("hmon1", "hmon2", "hmon3", "hmon4", "hmon5", "hcom1", "hcom2", "hcom3", "hcom4", "hcom5", "mon1",
                  "mon2", "mon3", "mon4", "mon5", "com1", "com2", "com3", "com4", "com5", "natmon", "natcom"):
            if (s.get(k) or "").isdigit():
                referenced.add(int(s[k]))
    for sid, s in comp.spells.rows.items():
        if (s.get("damage") or "").isdigit() and s.get("school") not in ("-1", ""):
            referenced.add(int(s["damage"]))
    for uid, t in comp.touched["unit"].items():
        if "new" not in t:
            continue
        r = comp.units.rows.get(uid) or {}
        stealth = int(r.get("stealthy") or 0)
        if uid in referenced or r.get("pathcost") or r.get("startdom"):
            continue                    # a recruit list, god list, site or visible spell makes it: a real unit
        if stealth >= 1000:
            out["unit"][str(uid)] = "hidden mod helper (stealth 1000+)"
        elif r.get("immobile") == "1" and (r.get("mapmove") in ("0", "") ) and uid not in referenced \
                and not r.get("pathcost") and not r.get("startdom"):
            out["unit"][str(uid)] = "immobile mod helper (no recruit list, site or spell makes it)"
    for sid, t in comp.touched["spell"].items():
        if "new" not in t:
            continue
        r = comp.spells.rows.get(sid) or {}
        if r.get("school") == "-1":
            out["spell"][str(sid)] = "cannot be researched (school -1): an event, item or site spell"
    return out


def _tsv(path: Path, header: list[str], rows: list[dict]) -> None:
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=header, delimiter="\t", quoting=csv.QUOTE_NONE, escapechar="\\",
                       extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({k: (str(v).replace("\t", " ").replace("\r", " ").replace("\n", " ") if v is not None else "")
                    for k, v in r.items()})
    path.write_text(buf.getvalue(), encoding="utf-8")


def write(comp: Compiler, folder: Path, internal: dict) -> None:
    for tbl in (comp.units, comp.items, comp.spells, comp.weapons, comp.armors, comp.sites, comp.nations,
                comp.spell_effects, comp.weapon_effects, comp.bless, comp.nation_attrs, comp.spell_attrs, comp.realms,
                comp.armor_prot, *comp.by_nation.values()):
        if tbl.dirty:
            tbl.write(folder)
    # descriptions: vanilla texts plus the mod's (a mod text replaces the vanilla one)
    for kind, fname, cols in (("spell", "descr_spells.tsv", ["id", "name", "text", "details"]),
                              ("item", "descr_items.tsv", ["id", "name", "text"])):
        if not comp.descr[kind]:
            continue
        rows: dict[int, dict] = {}
        p = VANILLA / fname
        if p.exists():
            with p.open(encoding="utf-8", newline="") as f:
                for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
                    rows[int(r["id"])] = r
        tbl = comp.spells if kind == "spell" else comp.items
        for rid, d in comp.descr[kind].items():
            if str(rid) in internal.get(kind, {}):
                continue
            r = rows.setdefault(rid, {"id": rid})
            r["name"] = (tbl.rows.get(rid) or {}).get("name", "")
            r.update(d)
        _tsv(folder / fname, cols, [rows[k] for k in sorted(rows)])
    units = [{"id": rid, "name": (comp.units.rows.get(rid) or {}).get("name", ""), "text": d.get("text", "")}
             for rid, d in sorted(comp.descr["unit"].items()) if str(rid) not in internal.get("unit", {})]
    if units:
        _tsv(folder / "descr_units.tsv", ["id", "name", "text"], units)
    nations = [{"id": rid, "name": (comp.nations.rows.get(rid) or {}).get("name", ""), **d}
               for rid, d in sorted(comp.descr["nation"].items())]
    if nations:
        _tsv(folder / "descr_nations.tsv", ["id", "name", "summary", "brief", "descr"], nations)

    def dump(name, obj):
        (folder / name).write_text(json.dumps(obj, indent=None, separators=(",", ":"), default=str), encoding="utf-8")

    dump("touched.json", {k: {str(i): sorted(a) for i, a in v.items()} for k, v in comp.touched.items()})
    dump("provenance.json", {k: {str(i): p for i, p in v.items()} for k, v in comp.provenance.items()})
    dump("extras.json", {k: {str(i): e for i, e in v.items() if e} for k, v in comp.extras.items()})
    dump("internal.json", internal)
    dump("nation_rules.json", {str(k): v for k, v in comp.nation_rules.items()})
    dump("nation_recruits.json", {str(k): v for k, v in comp.nation_recruits.items()})
