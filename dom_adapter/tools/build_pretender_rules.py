"""Per-nation pretender design rules from the game manual's nation chapter (plans/17, part B).

    .venv/Scripts/python tools/build_pretender_rules.py [corpus/docs/dom6manual_sections.json]

Each nation section (17.N) has a line "Scales & Blesses: Heat limit +2, Death limit +1, Bless points +2" and, for
some, "prefers Heat scale +3" in its race line. This writes
src/dom_adapter/constraints/data/pretender_nations.json, keyed by nation id:

    {"scale_limits": {"heat": 2, "death": 1}, "bless_points": 2, "prefers": {"scale": "heat", "level": 3},
     "other": ["Bless bonuses: Poison Resistance +10"], "dominion": "Reanimates the unburied dead ...",
     "priests": "Average. Undead priests can reanimate carrions.", "section": "17.5"}

The manual is the 6.36 text: hypotheses until the design screen confirms them.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
from extract_manual_nations import nation_for  # noqa: E402

OUT = ROOT / "src/dom_adapter/constraints/data/pretender_nations.json"
DEFAULT = ROOT / "corpus/docs/dom6manual_sections.json"


def main(argv: list[str]) -> int:
    src = json.loads(Path(argv[0] if argv else DEFAULT).read_text(encoding="utf-8"))
    out, unmatched = {}, []
    for s in src["sections"]:
        if not re.match(r"^17\.\d+$", s["num"]):
            continue
        nid = nation_for(s["title"])
        if nid is None:
            unmatched.append(s["title"])
            continue
        text = s["text"]
        e: dict = {"section": s["num"], "title": s["title"]}
        m = re.search(r"prefers (Heat|Cold) scale \+?(\d)", text, re.I)
        if m:
            e["prefers"] = {"scale": m.group(1).lower(), "level": int(m.group(2))}
        for label, key in (("Dominion", "dominion"), ("Priests", "priests")):
            # the nation's own dominion effects and what its priests do (free undead, reanimation ...): text only
            mm = re.search(rf"^{label}: (.+?)(?=\n[A-Z][A-Za-z &]+: |\n[^\n]*, recruitable )", text, re.M | re.S)
            if mm:
                e[key] = " ".join(mm.group(1).split())
        m = re.search(r"Scales & Blesses:([^\n]*(?:\n(?![A-Z][a-z]+:)[^\n]*)?)", text)
        if m:
            for part in re.split(r",\s*", " ".join(m.group(1).split())):
                lim = re.match(r"(\w+) limit \+(\d)$", part)
                bp = re.match(r"Bless points \+(\d)$", part)
                if lim:
                    e.setdefault("scale_limits", {})[lim.group(1).lower()] = int(lim.group(2))
                elif bp:
                    e["bless_points"] = int(bp.group(1))
                elif part:
                    e.setdefault("other", []).append(part)
        out[str(nid)] = e
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{OUT.name}: {len(out)} nations; with a limit {sum('scale_limits' in e for e in out.values())}, "
          f"bless points {sum('bless_points' in e for e in out.values())}, preferred temperature "
          f"{sum('prefers' in e for e in out.values())}; unmatched titles: {unmatched or 'none'}")
    others = sorted({o for e in out.values() for o in e.get("other", [])})
    print("other entries:", others)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
