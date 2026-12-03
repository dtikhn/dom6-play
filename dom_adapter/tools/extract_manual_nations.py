"""Extract the nation chapter of the official Dominions 6 manual into constraints data.

    .venv/Scripts/python.exe tools/extract_manual_nations.py <sections.json> [--report]

<sections.json> is the section index the dom_agent `manual` tool builds from the
manual PDF (dom_agent/data/manual/sections.json, `domplay manual build`). For
every nation section (17.N) this writes, facts only:
  buildings: fort family, fort surcharge, temple/lab prices (with terrain variants), mason note
  units: name, data-table id, gold, resources, recruitment points ("Rec"), commander or troop,
         the location phrase, max per month
into src/dom_adapter/constraints/data/manual_nations.json, keyed by nation id.
The manual is the 6.x manual shipped with the game; values are hypotheses for
6.37 until a GUI snapshot or a host run confirms them (docs/RE_LOG.md E18).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dom_adapter.staticdata.loader import STATIC  # noqa: E402

OUT = ROOT / "src" / "dom_adapter" / "constraints" / "data" / "manual_nations.json"
UNIT_LINE = re.compile(r"^(?P<name>[A-Z][^\n]*?) Gold (?P<gold>\d+), Res (?P<res>\d+), Rec (?P<rec>\d+)(?P<rest>.*)$")
LIST_HEAD = re.compile(r"^.*, recruitable (?P<what>commanders|units)$")


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower().replace("’", "'")).strip()


def nation_for(title: str) -> int | None:
    t = _norm(title)
    best = []
    for nid, row in STATIC.nations.items():
        full = _norm(f"{row.get('name', '')} {row.get('epithet', '')}")
        if full and full == t:
            return nid
        if full and (t.startswith(full) or full.startswith(t)):
            best.append(nid)
    return best[0] if len(best) == 1 else None


def nation_units(nid: int) -> set[int]:
    out = set()
    for cs, ts in STATIC.recruit_lists(nid).values():
        out |= cs | ts
    for ids in STATIC.nation_recruits(nid).values():
        out |= set(ids)
    for a, v in STATIC.nation_attributes.get(nid, []):
        if a in (52, 100, 25, 631):
            s = STATIC.sites.get(int(v)) or {}
            for k in [f"hmon{i}" for i in range(1, 6)] + [f"hcom{i}" for i in range(1, 6)] + [f"mon{i}" for i in range(1, 6)] + [f"com{i}" for i in range(1, 6)]:
                if (s.get(k) or "").isdigit():
                    out.add(int(s[k]))
    return out


_BY_NAME: dict[str, list[int]] = {}


def unit_ids(name: str) -> list[int]:
    if not _BY_NAME:
        for uid, r in STATIC.units.items():
            _BY_NAME.setdefault(_norm(r.get("name", "")), []).append(uid)
    return _BY_NAME.get(_norm(name), [])


def parse_buildings(line: str) -> dict:
    out: dict = {"raw": line}
    body = line[len("Buildings:"):].strip()
    m = re.search(r"((?:Very )?Primitive|Advanced)?\s*(Forts|Fortified Cities|Giant Forts|Ice Forts)", body)
    if m:
        out["fort_level"] = {"Very Primitive": -2, "Primitive": -1, "Advanced": 1}.get((m.group(1) or "").strip(), 0)
        out["fort_family"] = {"Forts": "standard", "Fortified Cities": "city", "Giant Forts": "giant", "Ice Forts": "ice"}[m.group(2)]
    m = re.search(r"\((\d+)% more expensive\)", body)
    if m:
        out["fort_surcharge_pct"] = int(m.group(1))
    m = re.search(r"\((\w[\w ]*?) can build better forts\)", body)
    if m:
        out["fort_builders"] = m.group(1)
    m = re.search(r"starts with an? ([A-Z][\w ]+?)(?: \(|,|$)", body)
    if m:
        out["home_fort"] = m.group(1)
    for kind in ("temple", "lab"):
        for m in re.finditer(rf"{kind}s cost (\d+)(?: in (\w+))?", body):
            key = f"{kind}_cost" + (f"_{m.group(2)}" if m.group(2) else "")
            out[key] = int(m.group(1))
    if "Ice Forts in coastal provinces" in body:
        out["coastal_fort_family"] = "ice"
    return out


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    src = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    report = "--report" in argv
    secs = [s for s in src["sections"] if re.match(r"^17\.\d+$", s["num"])]
    out: dict[str, dict] = {}
    unmatched_n, unmatched_u, ambiguous = [], [], []
    for s in secs:
        nid = nation_for(s["title"])
        if nid is None:
            unmatched_n.append(s["title"])
            continue
        cands = nation_units(nid)
        used: set[int] = set()
        entry = {"section": s["num"], "page": s.get("page"), "title": s["title"], "buildings": {}, "units": []}
        what = None
        for line in s["text"].splitlines():
            line = line.strip()
            if line.startswith("Buildings:"):
                entry["buildings"] = parse_buildings(line)
                continue
            h = LIST_HEAD.match(line)
            if h:
                what = h["what"]
                continue
            m = UNIT_LINE.match(line)
            if not m or what is None:
                continue
            ids = unit_ids(m["name"])
            pick = [i for i in ids if i in cands] or ids
            if len(pick) > 1:
                # same-named variants (different equipment) are listed once each: take them in id order
                free = sorted(i for i in pick if i not in used)
                if free:
                    pick = free
                else:
                    ambiguous.append(f"{nid} {m['name']} {pick}")
            if pick:
                used.add(pick[0])
            if not pick:
                unmatched_u.append(f"{nid} {m['name']}")
            rest = m["rest"]
            parens = re.findall(r"\(([^)]*)\)", rest)
            where = [p for p in parens if not re.match(r"max \d+/month", p)]
            mx = [int(x) for p in parens for x in re.findall(r"max (\d+)/month", p)]
            entry["units"].append({"name": m["name"], "id": pick[0] if pick else None, "gold": int(m["gold"]), "res": int(m["res"]),
                                   "rec": int(m["rec"]), "commander": what == "commanders",
                                   "where": where[0] if where else None, "max_per_month": mx[0] if mx else None})
        out[str(nid)] = entry
    doc = {"_source": "Dominions 6 manual (the PDF shipped with the game), chapter 17 nation entries; extracted by "
                      "tools/extract_manual_nations.py; facts only (prices, recruitment points, location phrases, buildings)",
           "nations": out}
    OUT.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    n_units = sum(len(e["units"]) for e in out.values())
    print(f"{len(out)} nations, {n_units} units -> {OUT}")
    print(f"unmatched nations {len(unmatched_n)}, unmatched units {len(unmatched_u)}, ambiguous {len(ambiguous)}")
    if report:
        for x in unmatched_n:
            print("  nation?", x)
        for x in unmatched_u[:80]:
            print("  unit?", x)
        for x in ambiguous[:40]:
            print("  ambiguous", x)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
