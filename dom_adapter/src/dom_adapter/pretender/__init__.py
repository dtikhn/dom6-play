"""Pretender design without a game (plans/17, part B; RE_LOG E45-E46).

`forms` lists the physical forms a nation may pick, `read_design` turns a pretender `.2h` into a plain design,
`breakdown` prices it. What is known and what is not:

- paths, dominion, scales and the awakening bonus are priced by the manual's rules (4.1), all hypotheses until
  checked against the design screen's "points left";
- the price of a physical form is NOT in the data (the unit table says "auto-calculated" for nearly all of them and
  the inspector's formula does not cover pretenders), so `breakdown` reports what the rest leaves for the form;
- writing a pretender file is not built yet (a few bytes of the unit record are not understood).
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from ..model.scales import scales_text
from ..staticdata.datasets import dataset_cache, hidden
from ..staticdata.loader import STATIC

PATHS = "FAWESDNGB"
BUDGET = 450
AWAKE = {0: ("awake", 0), 1: ("dormant", 150), 2: ("imprisoned", 350)}
SCALE_KEYS = ("order", "prod", "cold", "growth", "luck", "drain")        # stored positive = turmoil, sloth, cold ...
SCALE_FIELDS = {"order": "order", "prod": "prod", "cold": "heat", "growth": "growth", "luck": "luck", "drain": "magic"}
SCALE_STEP = 40
TEMP_CAP = 3
RULES = Path(__file__).parents[1] / "constraints" / "data" / "pretender_nations.json"
EVIDENCE = "prices checked against the design screen (RE_LOG E47)"
EVIDENCE_NO_PRICE = ("the form's own price is not known yet: compare `left_for_form` with the price on the design "
                     "screen; the other prices are checked against the design screen (RE_LOG E47)")


def _int(v, default: int = 0) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


@lru_cache(maxsize=None)
def _nation_rules() -> dict[int, dict]:
    if not RULES.exists():
        return {}
    return {int(k): v for k, v in json.loads(RULES.read_text(encoding="utf-8")).items()}


@lru_cache(maxsize=None)
def _measured_costs() -> dict[int, int]:
    """Body prices read from the game's debug log (tools/oracle/exp_e47_godcost.py, RE_LOG E47)."""
    path = RULES.parent / "measured" / "pretender_forms.json"
    if not path.exists():
        return {}
    return {int(k): v for k, v in json.loads(path.read_text(encoding="utf-8"))["cost"].items()}


def nation_rules(nid: int) -> dict:
    """Scale limits, preferred temperature and extra bless points from the manual's nation chapter; in a mod data set
    the mod's own nation commands (#moreorder ..., #idealcold, #...blessbonus) replace the values they name."""
    base = _nation_rules().get(nid, {})
    from ..staticdata import datasets
    ds = datasets.current()
    if ds.is_vanilla:
        return base
    mod = _mod_nation_rules().get(nid)
    if mod is None:
        return base if ds.pristine("nation", nid, "scales", "bless") else {}
    out = {k: v for k, v in base.items()}
    limits = dict(out.get("scale_limits") or {})
    for scale, v in (mod.get("scale_more") or {}).items():
        good, bad = SCALE_POLES[scale]
        limits.pop(good, None)
        limits.pop(bad, None)
        if v:
            limits[good if v > 0 else bad] = abs(v)
    if limits or "scale_limits" in out:
        out["scale_limits"] = limits
    if "idealcold" in mod:
        v = mod["idealcold"]
        if v:
            out["prefers"] = {"scale": "cold" if v > 0 else "heat", "level": abs(v)}
        else:
            out.pop("prefers", None)
    if "bless_bonus" in mod:
        out["bless_points"] = sum(_int(v) for v in mod["bless_bonus"].values())
        out["bless_bonus_by_path"] = mod["bless_bonus"]
    out["source"] = "the mod's nation commands over the manual's entry (plan 20; hypothesis)"
    return out


# a mod's #more<scale> N: N > 0 widens the first pole, N < 0 the second (modding manual, nation scales)
SCALE_POLES = {"order": ("order", "turmoil"), "prod": ("productivity", "sloth"), "heat": ("heat", "cold"),
               "growth": ("growth", "death"), "luck": ("luck", "misfortune"), "magic": ("magic", "drain")}


@dataset_cache
def _mod_nation_rules() -> dict[int, dict]:
    p = STATIC.path("nation_rules.json")
    if p.parent.name == "vanilla" or not p.exists():
        return {}
    return {int(k): v for k, v in json.loads(p.read_text(encoding="utf-8")).items()}


@dataset_cache
def _realms() -> dict[int, set[int]]:
    import csv
    out: dict[int, set[int]] = {}
    with STATIC.path("realms.csv").open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            out.setdefault(_int(r["realm"]), set()).add(_int(r["monster_number"]))
    return out


def form_ids(nid: int) -> list[int]:
    """The forms a nation may pick: the monsters of its home realms, plus the ones added to it, minus the ones
    taken from it (the inspector's rule, MNation.js)."""
    ids: set[int] = set()
    for attr, val in STATIC.nation_attributes.get(nid, []):
        if attr == 289:
            ids |= _realms().get(_int(val), set())
    ids |= STATIC._by_nation("pretender_types_by_nation").get(nid, set()) - {134}
    ids -= STATIC._by_nation("unpretender_types_by_nation").get(nid, set())
    return sorted(i for i in ids if i in STATIC.units and not hidden("unit", i))


def _form_cost(uid: int, base: int) -> int | None:
    """The body's price: measured from the game's log (vanilla bodies), else the unit's fixed #gcost. A body a mod
    changed is priced by the mod's #gcost (Hellenika sets it on 372 of 373 bodies); its auto-cost (10000 + x) is
    not known."""
    from ..staticdata import datasets
    if datasets.current().pristine("unit", uid, "cost", "gods", "magic", "stats"):
        return _measured_costs().get(uid, base if 0 < base < 5000 else None)
    return base if 0 < base < 5000 else None


def form(uid: int, nid: int | None = None) -> dict:
    r = STATIC.units.get(uid) or {}
    cheap = 0
    for attr, val in STATIC.nation_attributes.get(nid, []) if nid is not None else []:
        if attr in (314, 315) and _int(val) == uid:
            cheap = 20 if attr == 314 else 40
    base = _int(r.get("basecost"))
    out = {"id": uid, "name": r.get("name"), "new_path_cost": _int(r.get("pathcost")) or 10,
           "start_dominion": _int(r.get("startdom")) or 1,
           "paths": "".join(f"{p}{_int(r.get(p))}" for p in PATHS if _int(r.get(p)) > 0),
           "hp": _int(r.get("hp")), "size": _int(r.get("size")),
           "cost": _form_cost(uid, base), "cheaper_by": cheap or None}
    limits = {k[4:]: _int(r.get(k)) for k in ("moreorder", "moreprod", "moreheat", "moregrowth", "moreluck", "moremagic")
              if _int(r.get(k))}
    if limits:
        out["scale_limits"] = limits
    if _int(r.get("minprison")):
        out["min_prison"] = AWAKE.get(_int(r.get("minprison")), ("?",))[0]
    traits = [t for t, col in (("immobile", "immobile"), ("immortal", "immortal"), ("dominion immortal", "domimmortal"))
              if _int(r.get(col))]
    if (r.get("name") or "").lower().endswith("pretender information"):     # Hellenika's notes in the god list
        traits = [f"NOT A BODY: the mod's notes on this nation's pretenders; read them with `dom static unit {uid}`"]
    if traits:
        out["traits"] = traits
    return out


def read_design(path: Path) -> dict:
    """A pretender `.2h` as a plain design (E45: form = the unit record's type slot, paths in the commander
    record, dominion strength in the high byte of the commander's +152 word, scales, awake and bless picks in the
    design record)."""
    from ..fileformat.design import bless_ids
    from ..fileformat.document import parse_document
    from ..fileformat.parsers import parse_body
    doc = parse_document(Path(path).read_bytes(), parse_body)
    if doc.header.get("turn") != 0 or not any(getattr(c, "kind", None) == "design" for c in doc.body.children):
        raise ValueError(f"{path} is not a pretender file")
    u, c, d = doc.body.child("unit"), doc.body.child("commander"), doc.body.child("design")
    return {"nation": doc.header.get("nation"), "form": u.get("location"), "name": d.get("god_name"),
            "paths": {p: c.get(f"path_{p}") for p in PATHS if c.get(f"path_{p}")},
            "dominion": (c.get("unk_152") or 0) >> 8,
            "scales": {k: d.get(f"scale_{SCALE_FIELDS[k]}") for k in SCALE_KEYS},
            "awake": d.get("awake"), "bless": bless_ids(d), "file_version": doc.version}


def read_paths(text: str) -> dict[str, int]:
    """'S3D4N4' -> {'S': 3, 'D': 4, 'N': 4}."""
    import re
    return {p.upper(): int(v) for p, v in re.findall(r"([A-Za-z])(\d+)", text or "")}


def sacred_summary(nid: int) -> dict[str, list[str]]:
    """`sacred_sources` in a few lines for `pretender options`: sacred troops by where they come from, summons
    with the research level that opens them, free arrivals, and the priests who can bless."""
    out: dict[str, list[str]] = {}
    for r in sacred_sources(nid):
        name = f"{r['id']} {r['unit']}"
        if r["source"] == "recruit":
            if r.get("priest"):
                out.setdefault("priests", []).append(f"{name} H{r['priest']} ({r['where']})")
            if r["kind"] == "troop" or not r.get("priest"):
                key = "recruit, " + r["where"]
                out.setdefault(key, []).append(name + (f" (holy cost {r['holy_cost']})" if r.get("holy_cost") else "")
                                               + (" [commander]" if r["kind"] == "commander" else ""))
        elif r["source"] in ("summon", "battle summon"):
            out.setdefault(r["source"] + "s", []).append(f"{name} x{r['count']}: {r['spell']}, {r['school']}, {r['needs']}"
                                                         + (f", {r['gems']}" if r.get("gems") else ""))
        else:
            out.setdefault("free", []).append(f"{name}: {r['how']} ({r['by']})")
    return out


def find_nation(text: str) -> tuple[int | None, list[int]]:
    """A nation by id, by file name ('mid_ulm'), by era and name ('MA Ulm') or by a name only one era has.
    Returns (id, []) or (None, candidates)."""
    t = str(text).strip()
    if t.isdigit():
        return (int(t), []) if int(t) in STATIC.nations else (None, [])
    low = t.lower()
    eras = {"ea": "1", "ma": "2", "la": "3", "early": "1", "mid": "2", "late": "3"}
    hits = [n for n, r in STATIC.nations.items() if (r.get("file_name_base") or "").lower() == low]
    if not hits:
        first, _, rest = low.partition(" ")
        if first in eras and rest:
            hits = [n for n, r in STATIC.nations.items() if r.get("era") == eras[first] and (r.get("name") or "").lower() == rest]
        else:
            hits = [n for n, r in STATIC.nations.items() if (r.get("name") or "").lower() == low and r.get("era") in "123" and r.get("era")]
    return (hits[0], []) if len(hits) == 1 else (None, hits)


def bless_points(paths: dict, nid: int | None = None) -> int:
    return sum(v - 1 for v in paths.values() if v > 1) + _int(nation_rules(nid).get("bless_points") if nid is not None else 0)


def breakdown(design: dict) -> dict:
    """What a design spends, part by part, and what that leaves for the physical form."""
    nid, uid = design["nation"], design["form"]
    row = STATIC.units.get(uid)
    f = form(uid, nid) if row else None
    magic, detail = 0, []
    for p, v in design["paths"].items():
        base = _int(row.get(p)) if row else 0
        if v <= base:
            continue
        new_path = f["new_path_cost"] if f else 10         # a form not in the data: the lowest new-path cost
        cost = (new_path + sum(8 * k for k in range(2, v + 1))) if base == 0 else sum(8 * k for k in range(1, v - base + 1))
        magic += cost
        detail.append(f"{p}{base}->{v} {cost}")
    start = f["start_dominion"] if f else 1
    dom = sum(7 * k for k in range(1, design["dominion"] - start + 1))
    sc = design["scales"]
    pref = nation_rules(nid).get("prefers")
    ideal = 0 if not pref else pref["level"] * (1 if pref["scale"] == "cold" else -1)
    temp_gain = SCALE_STEP * min(TEMP_CAP, abs(sc["cold"] - ideal))
    other = SCALE_STEP * sum(v for k, v in sc.items() if k != "cold")
    state, bonus = AWAKE.get(design["awake"], (f"state {design['awake']}", 0))
    spent_bless = sum(_int(STATIC.bless[i]["cost"]) for i in design["bless"] if i in STATIC.bless)
    have_bless = bless_points(design["paths"], nid)
    left = BUDGET + bonus - magic - dom + other + temp_gain
    out = {"budget": BUDGET, "awakening": f"{state} +{bonus}", "magic": -magic, "magic_detail": detail,
           "dominion": -dom, "dominion_detail": f"{start}->{design['dominion']}",
           "scales": other + temp_gain, "scales_detail": scales_text(sc)
           + (f" (prefers {pref['scale'].capitalize()} {pref['level']})" if pref else ""),
           "left_for_form": left, "form_cost": f["cost"] if f else None,
           "bless_points": {"have": have_bless, "spent": spent_bless},
           "evidence": EVIDENCE if f and f["cost"] is not None else EVIDENCE_NO_PRICE}
    if f and f["cost"] is not None:
        out["points_left"] = left - f["cost"] + (f["cheaper_by"] or 0)
    if f is None:
        out["form_unknown"] = (f"form {uid} is not in the game data (a mod's body? `dom --mods <file.dm> pretender "
                               "show` reads it with the mod's data): new paths priced at the lowest cost, 10")
    return out


def describe(design: dict) -> dict:
    """A design for reading: names instead of ids, with its breakdown."""
    from ..report.bless import picks
    f = form(design["form"], design["nation"]) if design["form"] in STATIC.units else {"id": design["form"], "name": None}
    return {"nation": {"id": design["nation"], "name": STATIC.nation_name(design["nation"])}, "god": design["name"],
            "form": f, "paths": "".join(f"{p}{v}" for p, v in design["paths"].items()), "dominion": design["dominion"],
            "scales": scales_text(design["scales"]), "awake": AWAKE.get(design["awake"], ("?",))[0],
            "bless": picks(design["bless"]), "points": breakdown(design)}


# ---- checking a design (RE_LOG E47: prices confirmed on the user's files with "points left" readings) ----------
SCALE_LIMIT = 2
POLE_KEYS = {"order": ("order", -1), "turmoil": ("order", 1), "productivity": ("prod", -1), "prod": ("prod", -1),
             "sloth": ("prod", 1), "heat": ("cold", -1), "cold": ("cold", 1), "growth": ("growth", -1),
             "death": ("growth", 1), "luck": ("luck", -1), "fortune": ("luck", -1), "misfortune": ("luck", 1),
             "magic": ("drain", -1), "drain": ("drain", 1)}
OPPOSITE = {"order": "turmoil", "turmoil": "order", "productivity": "sloth", "sloth": "productivity", "heat": "cold",
            "cold": "heat", "growth": "death", "death": "growth", "luck": "misfortune", "misfortune": "luck",
            "magic": "drain", "drain": "magic"}
FORM_LIMIT_POLES = {"order": "order", "prod": "productivity", "heat": "heat", "growth": "growth", "luck": "luck",
                    "magic": "magic"}
AWAKE_CODES = {"awake": 0, "dormant": 1, "imprisoned": 2}


def parse_scales(text: str) -> dict[str, int]:
    """'Order 2, Sloth 1, Heat 3' -> the stored numbers (second pole positive); scales left out are 0."""
    import re
    out = {k: 0 for k in SCALE_KEYS}
    for name, lvl in re.findall(r"([A-Za-z]+)\s*\+?(\d)", text or ""):
        if name.lower() not in POLE_KEYS:
            raise ValueError(f"no scale {name!r}: use Order/Turmoil, Productivity/Sloth, Heat/Cold, Growth/Death, "
                             "Luck/Misfortune, Magic/Drain with a level, e.g. 'Order 2, Sloth 1'")
        key, sign = POLE_KEYS[name.lower()]
        out[key] = sign * int(lvl)
    return out


def parse_bless(text: str) -> tuple[list[int], list[str]]:
    """'Undying, 2x Resilient, 65' -> effect ids (repeats for counts), and the names that matched nothing."""
    import re
    by_name = {r["name"].lower(): i for i, r in STATIC.bless.items() if i}
    ids, bad = [], []
    for part in [p.strip() for p in (text or "").split(",") if p.strip()]:
        m = re.match(r"(?:(\d+)\s*x\s+)?(.+)$", part, re.I)
        n, name = int(m.group(1) or 1), m.group(2).strip()
        i = int(name) if name.isdigit() else by_name.get(name.lower())
        if i is None or i not in STATIC.bless or i == 0:
            bad.append(name)
        else:
            ids += [i] * n
    return ids, bad


def scale_limit(nid: int, f: dict, pole: str) -> int:
    """How far a pole may be tipped: 2, plus the nation's and the form's allowance for that pole. A form's negative
    allowance on a good pole lowers that pole and raises the opposite one (Master Lich: growth -1). Hypothesis."""
    lim = SCALE_LIMIT + _int((nation_rules(nid).get("scale_limits") or {}).get(pole))
    for col, good in FORM_LIMIT_POLES.items():
        v = _int((f.get("scale_limits") or {}).get(col))
        if pole == good:
            lim += v
        elif v < 0 and pole == OPPOSITE[good]:
            lim -= v
    return lim


def check(design: dict) -> dict:
    """Breakdown plus findings: `errors` make the design illegal, `notes` are worth a look."""
    from ..model.scales import scale_label
    nid, uid = design["nation"], design["form"]
    errors, notes = [], []

    def err(code, msg):
        errors.append({"code": code, "message": msg})

    if uid not in STATIC.units or uid not in form_ids(nid):
        err("FORM_NOT_FOR_NATION", f"{STATIC.nation_name(nid)} cannot pick form {uid} ({STATIC.unit_name(uid)}): "
                                   "`dom pretender options --nation N` lists its forms")
        return {"ok": False, "errors": errors, "notes": notes}
    f = form(uid, nid)
    row = STATIC.units[uid]
    paths = {p: max(_int(row.get(p)), design["paths"].get(p, 0)) for p in PATHS}
    for p, v in design["paths"].items():
        if v < _int(row.get(p)):
            notes.append(f"{p}{v} is below the form's own {p}{_int(row.get(p))}: the form's level is used")
        if v > 10:
            err("PATH_TOO_HIGH", f"{p}{v}: a path goes to 10 at most")
    design = {**design, "paths": {p: v for p, v in paths.items() if v}}
    if not f["start_dominion"] <= design["dominion"] <= 10:
        err("DOMINION_RANGE", f"dominion {design['dominion']}: this form starts at {f['start_dominion']}, the maximum is 10")
    for key, v in design["scales"].items():
        if not v:
            continue
        label = scale_label(key, v)
        pole = label.split()[0].lower()
        lim = scale_limit(nid, f, pole)
        if abs(v) > lim:
            err("SCALE_LIMIT", f"{label}: the limit for this nation and form is {pole.capitalize()} {lim}")
    lowest = {"dormant": 1, "imprisoned": 2}.get(f.get("min_prison"), 0)
    if design["awake"] < lowest:
        err("PRISON_LIMIT", f"this form must be at least {f['min_prison']}")
    b = breakdown(design)
    seen: dict[int, int] = {}
    for i in design["bless"]:
        seen[i] = seen.get(i, 0) + 1
    for i, n in seen.items():
        r = STATIC.bless[i]
        need = [(r["path0"], _int(r["level0"]))] + ([(r["path1"], _int(r["level1"]))] if r["path1"] else [])
        short = [f"{p}{lv}" for p, lv in need if paths.get(p, 0) < lv]
        if short:
            err("BLESS_PATH_TOO_LOW", f"{r['name']} needs {' and '.join(short)}")
        if n > 1 and r["stackable"] != "1":
            err("BLESS_NOT_STACKABLE", f"{r['name']} can be taken only once")
        for req in [x.strip() for x in r["scales"].split(",") if x.strip()]:
            pole, lvl = req.split()
            key, sign = POLE_KEYS[pole]
            if design["scales"][key] * sign < int(lvl):
                err("BLESS_SCALE_REQ", f"{r['name']} needs a dominion with {pole.capitalize()} {lvl} or more")
        if r["incarnate"] == "1" and design["awake"]:
            notes.append(f"{r['name']} is incarnate: no effect until the {AWAKE[design['awake']][0]} god arrives")
    bp = b["bless_points"]
    if bp["spent"] > bp["have"]:
        err("BLESS_POINTS_OVER", f"bless effects cost {bp['spent']} points, the paths give {bp['have']}")
    elif bp["spent"] < bp["have"]:
        notes.append(f"{bp['have'] - bp['spent']} bless point(s) unspent")
    if "points_left" not in b:
        notes.append("the form's price is not known: compare `left_for_form` with the price on the design screen")
    elif b["points_left"] < 0:
        err("DESIGN_OVER_BUDGET", f"{-b['points_left']} design points over the budget")
    elif b["points_left"] >= 7:
        notes.append(f"{b['points_left']} design points unspent")
    return {"ok": not errors, "errors": errors, "notes": notes, "design": describe(design)}


# ---- writing a pretender file (RE_LOG E48) ---------------------------------------------------------------------
TEMPLATES = Path(__file__).parent / "templates"
# offsets inside the unit record's trailing `unparsed` blob, which starts at record +85 since plan 21 carved +70..+84
# (unk_70, mount_link): the form id at +89, the mount flag at +85
UNIT_TAIL_FORM = 4           # offset of the form id inside the unit record trailing blob


def _template_for(uid: int) -> tuple[bytes, bool]:
    """(a pretender file to patch, is it of this very form). A file of the same form carries the form's own bytes
    (mount flag, effect list); `plain.2h` is an unmounted form's file."""
    own = TEMPLATES / f"form_{uid}.2h"
    if own.exists():
        return own.read_bytes(), True
    return (TEMPLATES / "plain.2h").read_bytes(), False


OWN_TEMPLATE_COLUMNS = ("startitem", "startingaff", "batstartsum1", "batstartsum2", "twiceborn", "coridermnr")
UNIT_TAIL_MOUNT = 0          # -1 for a form on foot, -2 for a mounted one
MOUNTED_FLAG = 32768         # in the slot the turn-file layout calls `squad`


def needs_own_template(uid: int) -> bool:
    """Forms whose file from the game's own tool carries bytes no rule here explains: a starting item (Azure
    Dragon: an item in the commander record and a unit bit), a starting affliction or battle summons (Allfather:
    an extra id and a longer tail). The game does not need those bytes: built from the plain template, an Allfather
    still gets its mount and a Linnormr its Ring of Dwarven Gold on turn 1 (host probe, E48). So this only tells
    which files will not be byte-identical to the game's own."""
    r = STATIC.units.get(uid) or {}
    return any(_int(r.get(c)) > 0 for c in OWN_TEMPLATE_COLUMNS)


PASSWORD_MAX = 30       # hypothesis: the game's entry field has not been measured (plan 18, E63)


def read_password_source(env: str | None, file: str | None) -> str | None:
    """The password from an environment variable or a file (first line), never from the command line, so it
    stays out of shell history, process lists and logs. None when neither option was given."""
    import os
    from pathlib import Path
    if env and file:
        raise ValueError("give --password-env or --password-file, not both")
    if env:
        if env not in os.environ:
            raise ValueError(f"environment variable {env} is not set")
        pw = os.environ[env]
    elif file:
        pw = Path(file).read_text(encoding="utf-8").splitlines()[0] if Path(file).read_text(encoding="utf-8").strip() else ""
    else:
        return None
    pw = pw.strip()
    if not pw:
        raise ValueError("the password is empty")
    if len(pw) > PASSWORD_MAX:
        raise ValueError(f"the password is longer than {PASSWORD_MAX} characters")
    try:
        pw.encode("latin-1")
    except UnicodeEncodeError as e:
        raise ValueError("the password must be plain Latin-1 text (the file format stores one byte per character)") from e
    if any(not ch.isprintable() for ch in pw):
        raise ValueError("the password has a character that cannot be typed in the game")
    return pw


def set_password(data: bytes, password: str) -> bytes:
    """The file with its header password set ("" clears it); the checksum is recomputed."""
    from ..fileformat.document import parse_document
    from ..fileformat.parsers import parse_body
    doc = parse_document(data, parse_body)
    doc.header.set("password", password)
    return doc.serialize(recompute_checksum=True)


def password_set(data: bytes) -> bool:
    from ..binio.cursor import Reader
    from ..fileformat.header import parse_header
    return bool(parse_header(Reader(data)).get("password"))


def build_file(design: dict, age: int | None = None, template: bytes | None = None) -> bytes:
    """The pretender `.2h` of a design, made by patching a template file field by field and re-serialising it
    (the tree writer recomputes the checksum). `design` is what `read_design` returns."""
    from ..binio.tree import Blob, Field, Record
    from ..fileformat.document import parse_document
    from ..fileformat.parsers import parse_body
    uid, nid = design["form"], design["nation"]
    same = True
    if template is None:
        template, same = _template_for(uid)
    doc = parse_document(template, parse_body)
    row = STATIC.units[uid]
    doc.header.set("nation", nid)
    u, c, d = doc.body.child("unit"), doc.body.child("commander"), doc.body.child("design")
    u.set("location", uid)                                   # the form sits in this slot before a game exists
    u.set("home", _int(row.get("hp")))
    old_age = u.get("unk_66") & 0xFFFF
    u.set("unk_66", (nid << 16) | ((old_age if same and age is None else (age if age is not None else DEFAULT_AGE)) & 0xFFFF))
    blob = next(x for x in u.children if isinstance(x, Blob) and getattr(x, "name", "") == "unparsed")
    raw = bytearray(blob.data)
    if not same:
        # the second id is the form's other shape when it has one (`shapechange`), else the form itself; a mounted
        # form has the flag and -2 where a form on foot has -1 (Freak Lord, Devi of Strength, Dragon: E48)
        other = _int(row.get("shapechange")) or uid
        raw[UNIT_TAIL_FORM:UNIT_TAIL_FORM + 2] = other.to_bytes(2, "little")
        mounted = _int(row.get("mountmnr")) > 0
        raw[UNIT_TAIL_MOUNT] = 0xFE if mounted else 0xFF
        u.set("squad", MOUNTED_FLAG if mounted else 0)
    blob.data = bytes(raw)
    name = design.get("name") or ""
    c.set("name", name)
    c.set("unit_id", 0)
    for p in PATHS:
        c.set(f"path_{p}", design["paths"].get(p, 0))
    c.set("unk_152", design["dominion"] << 8)
    for k in SCALE_KEYS:
        d.set(f"scale_{SCALE_FIELDS[k]}", design["scales"].get(k, 0))
    d.set("awake", design["awake"])
    d.set("god_name", name)
    lst = next(x for x in d.children if isinstance(x, Record) and x.kind == "values")
    lst.children = [Field(offset=0, name="count", codec="i32", value=len(design["bless"])),
                    Field(offset=0, name="zero", codec="i32", value=0)] + \
                   [Field(offset=0, name=str(i), codec="i32", value=v) for i, v in enumerate(design["bless"])]
    tail = next(x for x in doc.body.children if isinstance(x, Blob))
    t = bytearray(tail.data)
    for i, p in enumerate(PATHS):
        t[4 + i] = design["paths"].get(p, 0)
    tail.data = bytes(t)
    return doc.serialize()


DEFAULT_AGE = 500


# ---- where a nation's sacred units come from ---------------------------------------------------------------------
SUMMON_EFFECTS = {1: "", 21: "commander", 37: "remote", 38: "remote, temporary", 43: "battle edge", 93: "unique",
                  137: ""}
SPAWN_COLUMNS = {"domsummon": "comes to this commander in own dominion", "domsummon2": "comes to this commander in own dominion",
                 "domsummon20": "comes to this commander in own dominion (rare)", "raredomsummon": "comes to this commander in own dominion (rare)",
                 "summon": "this commander summons it with its own order", "summon1": "this commander summons it with its own order",
                 "summon5": "this commander summons it with its own order", "templetrainer": "trained by this commander in a temple",
                 "turmoilsummon": "comes in Turmoil", "coldsummon": "comes in Cold", "wintersummon1d3": "comes in winter",
                 "battlesum1": "appears at battle start", "battlesum2": "appears at battle start",
                 "battlesum3": "appears at battle start", "battlesum4": "appears at battle start",
                 "battlesum5": "appears at battle start", "batstartsum1": "appears at battle start",
                 "batstartsum2": "appears at battle start", "batstartsum3": "appears at battle start",
                 "batstartsum4": "appears at battle start", "batstartsum5": "appears at battle start"}
RECRUIT_WHERE = {"fort": "every fort", "site": "capital only", "heroes": "hero (arrives by chance)",
                 "multiheroes": "hero (arrives by chance)", "coast": "coastal forts", "underwater": "underwater forts",
                 "land": "land forts"}


def _is_sacred(uid: int) -> bool:
    r = STATIC.units.get(uid) or {}
    return _int(r.get("holy")) > 0


def _where(bucket: str) -> str:
    head = bucket.split("_")[0]
    return RECRUIT_WHERE.get(head, f"{head} provinces")


def sacred_sources(nid: int, *, any_nation: bool = False) -> list[dict]:
    """Every way the data gives a nation sacred (blessable) troops and commanders: recruits (every fort, capital
    only, terrain, heroes), ritual and battle summons with the research needed, and free arrivals tied to one of
    its commanders or its capital sites. Priests are sacred too; their `priest` level is given.
    `any_nation` adds the summons open to every nation."""
    from ..constraints.knowledge import manual
    from ..report import spells as S
    out, seen = [], set()

    def unit(uid: int) -> dict:
        r = STATIC.units.get(uid) or {}
        d = {"id": uid, "unit": r.get("name")}
        if _int(r.get("H")):
            d["priest"] = _int(r.get("H"))
        return d

    recruits = STATIC.nation_recruits(nid)
    listed = {u for ids in recruits.values() for u in ids}
    for bucket, ids in recruits.items():
        for uid in ids:
            r = STATIC.units.get(uid) or {}
            if (uid, "r") in seen or not (_is_sacred(uid) or _int(r.get("H")) > 0):
                continue
            seen.add((uid, "r"))
            kind = "commander" if "commander" in bucket or "hero" in bucket else "troop"
            where = _where(bucket)
            if bucket.startswith("site"):            # the capital only when the nation starts with that site
                site = STATIC.national_site_of(nid, uid)
                if site and not site["start_site"]:
                    where = f"only where the magic site {site['name']} is found (rare; not in the capital)"
            out.append({**unit(uid), "source": "recruit", "kind": kind, "where": where,
                        "holy_cost": (_int(r.get("holycost")) or 1) if _is_sacred(uid) and kind == "troop" else None})
    for u in manual.units(nid):                         # the manual's lists: capital-only units the tables miss
        uid = u.get("id")
        if uid is None or uid in listed or not (_is_sacred(uid) or _int((STATIC.units.get(uid) or {}).get("H")) > 0):
            continue
        where = (u.get("where") or "every fort").lower()
        where = "capital only" if "capital" in where else "every fort" if where in ("forts", "every fort") else where
        troop = not u.get("commander")
        out.append({**unit(uid), "source": "recruit", "kind": "troop" if troop else "commander", "where": where,
                    "holy_cost": (_int((STATIC.units.get(uid) or {}).get("holycost")) or 1) if troop and _is_sacred(uid) else None})
    restricted = {}
    for sid, attrs in STATIC.spell_attributes.items():
        ns = {_int(v) for a, v in attrs if a == 278}
        if ns:
            restricted[sid] = ns
    for sid, row in STATIC.spells.items():
        eff = S._effect_number(row)
        uid = _int(row.get("damage"))
        if eff not in SUMMON_EFFECTS or uid not in STATIC.units or not _is_sacred(uid) or hidden("spell", sid):
            continue
        only = restricted.get(sid)
        if (only and nid not in only) or (not only and not any_nation):
            continue
        from ..cli.static import spell_barred
        if spell_barred(sid, nid):              # a mod's #notfornation
            continue
        s = S.spell_row(sid)
        if not s or not s["req"]:
            continue
        note = SUMMON_EFFECTS[eff]
        out.append({**unit(uid), "source": "summon" if s["ritual"] else "battle summon", "kind": "commander" if eff == 21 else "troop",
                    "spell": f"{sid} {s['name']}", "school": f"{S.ABBR.get(s['school'], s['school'])} {s['level']}",
                    "needs": "".join(f"{S.LETTERS.get(p, p)}{n}" for p, n in s["req"]),
                    "gems": f"{s['gems']}{S.LETTERS.get(s['gem_path'] or '', '')}" if s["gems"] else None,
                    "count": _int(row.get("effects_count")) % 1000 or 1, "national": bool(only), "note": note or None})
    for uid in sorted(listed):                          # free arrivals tied to one of the nation's own units
        r = STATIC.units.get(uid) or {}
        for col, how in SPAWN_COLUMNS.items():
            v = _int(r.get(col))
            if v > 0 and v in STATIC.units and _is_sacred(v) and (v, uid, how) not in seen:
                seen.add((v, uid, how))
                out.append({**unit(v), "source": "free", "kind": "troop", "how": how, "by": f"{uid} {r.get('name')}"})
    for site in STATIC.sites.values():                  # the capital's sites
        if site.get("nationalrecruits") != str(nid):
            continue
        for col in ("sum1", "sum2", "sum3", "sum4"):
            v = _int(site.get(col))
            if v in STATIC.units and _is_sacred(v):
                out.append({**unit(v), "source": "free", "kind": "troop", "how": "summoned at the capital site by a mage who enters it",
                            "by": site.get("name")})
    order = {"recruit": 0, "summon": 1, "battle summon": 2, "free": 3}
    # recruits of a magic site that has to be found come last among the recruits: most games never have them
    out.sort(key=lambda d: (order[d["source"]], str(d.get("where", "")).startswith("only where"),
                            d.get("school", "")[-1:] if d["source"] != "recruit" else "", d["unit"] or ""))
    return [{k: v for k, v in d.items() if v is not None} for d in out]
