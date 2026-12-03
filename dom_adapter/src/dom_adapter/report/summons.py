"""`dom show summons`: ritual summons the nation can cast or research, with what arrives and who can cast it.

ulm60: in 76 turns the agent never found a mage summon; nothing told a summoned commander with paths from a
summoned troop. Rows are ordered by how close they are: castable now by a mage we have, then one research step
away from a mage we have, then those that need paths we lack (shown with --all).
"""
from __future__ import annotations

from ..constraints.rules.rituals import boosted_paths
from ..staticdata.decode import magic_of
from ..staticdata.loader import STATIC
from . import spells as S

COLUMNS = ["id", "name", "school", "paths", "gems", "unit", "n", "mage", "traits", "status"]
COMMANDER_EFFECTS = {21, 89, 93, 137}


def _i(row: dict, col: str) -> int:
    try:
        return int(row.get(col) or 0)
    except ValueError:
        return 0


def _mage_text(row: dict) -> str:
    fixed, random = magic_of(row)
    t = "".join(f"{S.LETTERS.get(p, p)}{n}" for p, n in fixed.items())
    for r in random:
        pick = "".join(S.LETTERS.get(p, p) for p in r["paths"])
        t += f" +{r['picks'] * r['levels_per_pick']} of {pick}" + (f" ({r['chance_percent']}%)" if r["chance_percent"] < 100 else "")
    return t.strip()


def _traits(row: dict) -> str:
    bits = [f"hp {_i(row, 'hp')}", f"prot {_i(row, 'prot')}", f"size {_i(row, 'size')}"]
    # leadership as `static unit` gives it: base values plus the fixed paths (hellenika_test2 T1: an Ageless Cromlech
    # read magic 100 here and 190 there)
    from ..model import commander_info as CI
    ldr = CI.leadership(_i(row, "id"), magic_of(row)[0]) if _i(row, "id") else {}
    for key, label in (("troops", "ldr"), ("magic", "magic ldr"), ("undead", "undead ldr")):
        if ldr.get(key):
            bits.append(f"{label} {ldr[key]}")
    inline = [a["label"] for k, a in STATIC.abilities.items() if a.get("inline") and _i(row, k)][:3]
    return ", ".join(bits + inline)


def _casters(ctx) -> list[tuple[int, dict]]:
    out = []
    for cnr, c in ctx.commanders.items():
        if c["unit"] and (c["unit"].get("location") or 0) > 0 and any(c.get("magic") or {}):
            lv = {p: v for p, v in boosted_paths(ctx, cnr)[0].items() if v}
            if lv:
                out.append((cnr, lv))
    return out


def summons(ctx, *, mages: bool = False, path: str | None = None, everything: bool = False) -> list[list]:
    known = ctx.known_spells
    have = ctx.research.get("levels", {})
    casters = _casters(ctx)
    rows = []
    for sid in sorted(known | set(S.researchable(ctx, (1, 9)))):
        s = S.spell_row(sid)
        if not s or s["kind"] != "summon" or not s["ritual"] or not s["req"]:
            continue
        eff = S._effect_number(s["row"])
        uid = _i(s["row"], "damage")
        unit = STATIC.units.get(uid) if uid > 0 and eff != 89 else None
        mage = _mage_text(unit) if unit else ""
        commander = eff in COMMANDER_EFFECTS
        if mages and not (mage or eff == 89):
            continue
        if path and unit is not None:
            fixed, random = magic_of(unit)
            if path not in fixed and not any(path in r["paths"] for r in random):
                continue
        elif path:
            continue
        able = [c for c, lv in casters if S.can_cast(s, lv)]
        need = "".join(f"{S.LETTERS.get(p, p)}{n}" for p, n in s["req"])
        school = f"{S.ABBR.get(s['school'], s['school'])} {s['level']}"
        if sid in known and able:
            group, status = 0, f"ok: #{able[0]}" + (f" +{len(able) - 1}" if len(able) > 1 else "")
        elif able:
            group, status = 1, f"research {school} (now {have.get(s['school'], 0)})"
        else:
            p0, n0 = s["req"][0]
            best = max(casters, key=lambda x: x[1].get(p0, 0), default=None)
            got = f"best {S.LETTERS.get(p0, p0)}{best[1].get(p0, 0)} #{best[0]}" if best and best[1].get(p0, 0) else "no mage with the path"
            group, status = 2, f"needs {need} ({got})" + ("" if sid in known else f", research {school}")
        if group == 2 and not everything:
            continue
        name = (unit.get("name") if unit else None) or S.effect_text(s["row"])
        rows.append((group, s["level"], [sid, s["name"], school, need,
                     f"{s['gems']}{S.LETTERS.get(s['gem_path'] or '', '')}" if s["gems"] else None,
                     name + (" (commander)" if commander and unit else ""), _i(s["row"], "effects_count") % 1000 or 1,
                     mage or ("unique: `dom static spell`" if eff == 89 else None), _traits(unit) if unit else None, status]))
    rows.sort(key=lambda r: (r[0], r[1], r[2][1]))
    return [r[2] for r in rows]
