"""Step 1 of the foxgame after-action report: read every archived turn file of both seats with dom_adapter and
cache a compact JSON per seat-turn under runs/<game>/aar_work/turns/. Read-only on the run folder.

    python tools/aar/extract.py [--game foxgame] [--force]
"""
from __future__ import annotations

import argparse
import json
import struct
import warnings
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[2]
PATHS = ["fire", "air", "water", "earth", "astral", "death", "nature", "glamour", "blood", "holy"]


def fix_text(t: str) -> str:
    """Player-typed text is UTF-8 read as Latin-1 by the adapter; undo that where it applies."""
    try:
        return t.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return t


def extract_one(args) -> str:
    seat, turn, src, dst = args
    from dom_adapter.model.game import load_game
    from dom_adapter.model import turnlog
    from dom_adapter.report import economy

    gs = load_game(Path(src))
    me = gs.nation
    provs = gs.provinces()
    out: dict = {"seat": seat, "turn": turn, "nation": me, "info": gs.game_info(), "nations": gs.nations()}

    P = {}
    for p in provs:
        if not p["visible"]:
            if p.get("last_known_owner"):
                P[p["id"]] = {"v": 0, "lk": p["last_known_owner"]}
            continue
        d = {"v": 1, "o": p["owner"]["id"], "fo": p["fort_owner"], "ft": p["fort_type"], "t": int(bool(p["temple"])),
             "l": int(bool(p["lab"])), "th": p["throne_level"], "tc": p["throne_claimed_by"], "pop": p["population"],
             "un": p["unrest"], "pd": p["defence"], "dom": p["dominion"], "dn": p["dominion_nation"]}
        if p["owner"]["id"] == me:
            d["s"] = {k: v for k, v in (p["searched"] or {}).items() if v}
            d["sites"] = [s["id"] for s in p["sites"]]
        P[p["id"]] = d
    out["provinces"] = P
    out["names"] = {p["id"]: p["name"] for p in provs}
    own = [p for p in provs if p["visible"] and p["owner"]["id"] == me]
    out["site_gems"] = economy.site_gems(own)

    # own units by province and type (mounts are part of their rider)
    units = [u for u in gs.units() if u["nation"] == me and u.get("mount_of") is None]
    cmds = gs.commanders(own_only=True)
    cmd_unit_ids = {c["unit"]["id"] for c in cmds}
    by_loc: dict[int, Counter] = {}
    for u in units:
        if u["id"] in cmd_unit_ids:
            continue
        by_loc.setdefault(u["location"], Counter())[u["type"]["id"]] += 1
    out["units"] = {loc: dict(c) for loc, c in by_loc.items()}
    C = []
    for c in cmds:
        u = c["unit"]
        C.append({"cnr": c["cnr"], "name": c["name"], "type": u["type"]["id"], "loc": u["location"],
                  "magic": c.get("magic") or {}, "items": [i for i in (c.get("items") or {}).values()] if isinstance(c.get("items"), dict) else c.get("items"),
                  "order": (c.get("order") or {}).get("name"), "script": (c.get("battle") or {}).get("script"),
                  "own_order": (c.get("battle") or {}).get("own_order"),
                  "prophet": u.get("prophet"), "pretender": u.get("pretender"),
                  "squad_units": sum(len(s["units"]) for s in c.get("squads") or [])})
    out["commanders"] = C

    tr = gs.treasury()
    out["gold"] = tr["gold"]
    out["gems"] = tr["gems"]
    out["lab_items"] = [i["id"] for i in tr.get("lab_items") or []]
    r = gs.research()
    out["research"] = r["levels"]
    out["legendary"] = r.get("legendary") or []

    out["scouting"] = [{"p": s["province"]["id"], "n": s.get("about_units"), "min": s.get("at_least"),
                        "main": [[m["id"], m["count"]] for m in s.get("main_units") or []],
                        "leader": (s.get("seen") or {}).get("leader")} for s in gs.scouting()]

    B = []
    for b in gs.battles():
        def side(s):
            if not s:
                return None
            d = {"n": (s.get("nation") or {}).get("id"), "start": s.get("start"), "surv": s.get("survived"),
                 "kills": s.get("kills"),
                 "units": [[x["unit"]["id"], x["start"], x["survived"], int(bool(x.get("commander")))] for x in s.get("units") or []]}
            if s.get("pd"):
                d["pd"] = [s["pd"].get("start"), s["pd"].get("survived")]
            return d
        B.append({"p": (b.get("province") or {}).get("id"), "kind": b.get("kind"), "att": side(b.get("attacker")),
                  "def": side(b.get("defender")), "text": ((b.get("message") or {}).get("text") or "")[:400]})
    out["battles"] = B

    M = []
    for m in turnlog.messages(gs):
        if m["kind"] == "diplomacy":
            body = fix_text(m["text"])
            M.append({"from": (m.get("from") or {}).get("id"), "kind": (m.get("diplo") or {}).get("kind"),
                      "text": body, "seen": (m.get("diplo") or {}).get("foreign_text")})
    out["incoming"] = M
    out["events"] = [{"kind": m["kind"], "title": m["title"], "p": (m.get("province") or {}).get("id"),
                      "text": m["text"][:600]} for m in turnlog.messages(gs) if m["kind"] != "diplomacy"]
    out["enchantments"] = [{"spell": e["spell"]["id"], "name": e["spell"]["name"], "nation": (e.get("nation") or {}).get("id"),
                            "global": e.get("global"), "p": (e.get("province") or {}).get("id")} for e in gs.enchantments()]
    try:
        out["relations"] = gs.relations()
    except Exception as e:  # noqa: BLE001
        out["relations"] = {"error": str(e)}

    # all nations' score rows and the end-of-game map history, when the file carries them
    st = turnlog._section(gs, "statistics")
    if st is not None:
        out["stats"] = [{"turn": x.get("turn"), "nation": x.get("nation"), "provinces": x.get("provinces"),
                         "forts": x.get("forts"), "income": x.get("income"), "gem_income": x.get("gem_income"),
                         **{f"v{i}": x.get(f"v{i}") for i in range(4, 9)}} for x in st.records("row")]
        blob = [c for c in st.children if getattr(c, "name", "") == "map_history"]
        if blob and blob[0].data:
            data = blob[0].data
            ids = [p["id"] for p in provs]
            n = len(ids)
            turns = len(data) // (8 * n)
            out["history"] = {"ids": ids, "turns": turns,
                              "rows": [[list(struct.unpack_from("<4H", data, (t * n + i) * 8)) for i in range(n)]
                                       for t in range(turns)]}
    Path(dst).write_text(json.dumps(out, ensure_ascii=False, default=str), encoding="utf-8")
    return f"{seat} t{turn:03d}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", default="foxgame")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    run = ROOT / "runs" / a.game
    work = run / "aar_work" / "turns"
    work.mkdir(parents=True, exist_ok=True)
    jobs = []
    for seat_dir in sorted(p for p in run.iterdir() if p.is_dir() and p.name.startswith("mid_")):
        for td in sorted(seat_dir.glob("t[0-9][0-9][0-9]")):
            trn = td / "before" / f"{seat_dir.name}.trn"
            dst = work / f"{seat_dir.name}_{td.name}.json"
            if trn.exists() and (a.force or not dst.exists() or dst.stat().st_mtime < trn.stat().st_mtime):
                jobs.append((seat_dir.name, int(td.name[1:]), str(trn), str(dst)))
    print(len(jobs), "files to read")
    with ProcessPoolExecutor(max_workers=8) as ex:
        for i, r in enumerate(ex.map(extract_one, jobs, chunksize=2)):
            if i % 20 == 0:
                print(i, r, flush=True)


if __name__ == "__main__":
    main()
