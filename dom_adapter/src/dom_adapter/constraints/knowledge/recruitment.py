"""Where a nation can recruit each unit.

Primary source: the manual's nation chapter, which states the place for every
national recruit ("can only be recruited in the capital", "can be recruited in
non-fort provinces", "can also be recruited in all forests", ...). Units the
manual does not list for the nation fall back to the data tables: the fort,
non-fort and coast lists, the terrain and underwater nation attributes, and the
start sites' home recruits (capital only). A unit offered by a magic site in
the province is recruitable there too. Anything else is an independent
recruit, which depends on the province's population and is not modelled.

The no-modifier default for a national recruit is "in forts" (fort-list units
in the data). Everything here is a hypothesis until the oracle experiment X3
records what the host drops.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from ...staticdata import terrain as T
from ...staticdata.datasets import dataset_cache
from ...staticdata.loader import STATIC
from ..evidence import CONFIRMED, HYPOTHESIS, UNKNOWN
from . import manual, measured, nation_attrs


def phrase_evidence(phrase: str | None) -> str:
    """Confirmed when the host was seen enforcing this manual location phrase (measured/recruit.json)."""
    e = measured.entry("recruit", f"phrase:{phrase or 'default'}")
    return CONFIRMED if e and e.get("value") == "enforced" else HYPOTHESIS


@dataclass(frozen=True)
class Place:
    """One alternative place. fort: True needs a fort, False needs none, None either.
    water: False land, True sea, None either. terrain: any of these kinds."""
    fort: bool | None = True
    capital: bool | None = None
    terrain: tuple[str, ...] = ()
    coastal: bool = False
    water: bool | None = None

    def matches(self, prov: dict) -> bool:
        if self.capital is True and not prov["capital"]:
            return False
        if self.capital is False and prov["capital"]:
            return False
        if self.fort is True and not prov["fort"]:
            return False
        if self.fort is False and prov["fort"]:
            return False
        if self.water is True and not prov["underwater"]:
            return False
        if self.water is False and prov["underwater"]:
            return False
        if self.coastal and not prov["coastal"]:
            return False
        if self.terrain and not any(T.has(prov["terrain_mask"], k) for k in self.terrain):
            return False
        return True

    def text(self) -> str:
        if self.capital:
            return "the capital"
        bits = []
        if self.fort is False:
            bits.append("non-fort")
        if self.terrain:
            bits.append("/".join(self.terrain))
        if self.coastal:
            bits.append("coastal")
        if self.water is True:
            bits.append("underwater")
        elif self.water is False and self.fort:
            bits.append("land")
        bits.append("forts" if self.fort is True else "provinces")
        s = " ".join(bits)
        return s + (" except the capital" if self.capital is False else "")


ANY_FORT = Place(fort=True)
CAPITAL = Place(fort=None, capital=True)
NONFORT = Place(fort=False, water=False)
DEFAULT = (ANY_FORT,)
COASTAL_FORT = Place(fort=True, coastal=True, water=False)
UW_FORT = Place(fort=True, water=True)


def _terr(*kinds, fort=None) -> Place:
    return Place(fort=fort, terrain=tuple(kinds))


HM = ("highlands", "mountains")
# The manual's location phrases (all 36 that occur in chapter 17) -> alternatives. None = not modelled.
PHRASES: dict[str, tuple[Place, ...] | None] = {
    "can only be recruited in the capital": (CAPITAL,),
    "can also be recruited in all forests": DEFAULT + (_terr("forest"),),
    "can be recruited outside forts as well": (Place(fort=None),),
    "can be recruited in underwater forts": (UW_FORT,),
    "can only be recruited in coastal forts": (COASTAL_FORT,),
    "can be recruited in non-fort provinces": (NONFORT,),
    "can be recruited in forts and all caves": DEFAULT + (_terr("cave"),),
    "can also be recruited in coastal forts": DEFAULT + (COASTAL_FORT,),
    "can also be recruited in all highlands and mountains": DEFAULT + (_terr(*HM),),
    "can be recruited in all forts except in the capital": (Place(fort=True, capital=False),),
    "can be recruited in the capital, as well as highland and mountain forts": (CAPITAL, _terr(*HM, fort=True)),
    "can be recruited in both land and underwater forts": (ANY_FORT,),
    "can also be recruited in all highlands, mountains and forests": DEFAULT + (_terr(*HM, "forest"),),
    "can be recruited in the capital and all non-fort caves": (CAPITAL, _terr("cave", fort=False)),
    "can be recruited in forts as well as all forests and caves": DEFAULT + (_terr("forest", "cave"),),
    "can be recruited in all forests": (_terr("forest"),),
    "can only be recruited in non-fort forests": (_terr("forest", fort=False),),
    "can be recruited in all non-fort swamps": (_terr("swamp", fort=False),),
    "can be recruited in underwater and coastal forts": (UW_FORT, COASTAL_FORT),
    "can be recruited in all forest and caves": (_terr("forest", "cave"),),
    "can be recruited in the capital and all drip caves": (CAPITAL, _terr("cave")),
    "can be recruited in the capital and all forests": (CAPITAL, _terr("forest")),
    "can be recruited in all highlands and mountains": (_terr(*HM),),
    "can be recruited in the capital and all caves": (CAPITAL, _terr("cave")),
    "can only be recruited in non-fort highlands and mountains": (_terr(*HM, fort=False),),
    "can be recruited in the capital and all non-fort highlands and mountains": (CAPITAL, _terr(*HM, fort=False)),
    "can be recruited in the capital as well as all wastes": (CAPITAL, _terr("waste")),
    "can only be recruited in non-fort forests, highlands and mountains": (_terr("forest", *HM, fort=False),),
    "terrain restrictions": None,
    "can be recruited in the capital and all underwater and coastal forts": (CAPITAL, UW_FORT, COASTAL_FORT),
    "can be recruited in non-fort seas": (Place(fort=False, water=True),),
    "can be recruited in the capital and non-fort forests": (CAPITAL, _terr("forest", fort=False)),
    "can be recruited in all caves": (_terr("cave"),),
    "can be recruited in all non-fort wastes": (_terr("waste", fort=False),),
    "can be recruited in land forts": (Place(fort=True, water=False),),
}

# data-table fallbacks (nation attributes, see staticdata/loader.RECRUIT_ATTRS)
_TERRAIN_ATTR = {294: ("forest",), 295: ("forest",), 296: ("swamp",), 297: ("swamp",), 298: HM, 299: HM,
                 300: ("waste",), 301: ("waste",), 302: ("cave",), 303: ("cave",)}   # even: #(terrain)rec (no fort), odd: #(terrain)com
_COAST_ATTR = {158, 159, 160, 161, 162, 738, 739}
_UW_ATTR = {186, 187, 189, 190, 191, 213}
_LAND_ATTR = {163}
_FORT_ATTR = {688, 689}
_UNCLEAR_ATTR = set(range(404, 418))   # terrain-specific fort recruits; which terrain is unclear (E18)
_ALL_ATTR = set(_TERRAIN_ATTR) | _COAST_ATTR | _UW_ATTR | _LAND_ATTR | _FORT_ATTR | _UNCLEAR_ATTR


@dataclass(frozen=True)
class Recruitability:
    unit: int
    places: tuple[Place, ...] | None   # None: not modelled (no check); (): not a national recruit
    evidence: str
    source: str
    commander: bool | None = None
    max_per_month: int | None = None
    rec: int | None = None             # manual "Rec": commander points for commanders, recruitment points for troops
    gold: int | None = None
    note: str = ""

    @property
    def national(self) -> bool:
        return self.places is None or bool(self.places)

    def describe(self) -> str:
        if self.places is None:
            return self.note or "location not modelled"
        if not self.places:
            return "not a national recruit"
        return " or ".join(p.text() for p in self.places)


def _int(v) -> int:
    try:
        return int(v or 0)
    except ValueError:
        return 0


@dataset_cache
def _start_site_units(nid: int) -> dict[int, int]:
    out = {}
    for sid in nation_attrs.start_sites(nid):
        s = STATIC.sites.get(sid) or {}
        for k in [f"hmon{i}" for i in range(1, 6)] + [f"hcom{i}" for i in range(1, 6)]:
            if (s.get(k) or "").isdigit():
                out[int(s[k])] = sid
    return out


_POP_WORDS = {"hvy": "heavy", "lt": "light", "inf": "infantry", "cav": "cavalry", "x-bow": "crossbow", "archers": "archer"}


def _pop_parts(name: str) -> list[list[str]]:
    """'Militia, Lt Inf, Hvy Inf' -> [['militia'], ['light', 'infantry'], ['heavy', 'infantry']]."""
    out = []
    for part in (name or "").split(","):
        words = [_POP_WORDS.get(w.lower(), w.lower()) for w in part.split()]
        out.append([w[:-1] if w.endswith("s") and len(w) > 4 else w for w in words if w])
    return [p for p in out if p]


TABLE_SOURCE = "the game's population-type recruit table (extracted from the executable by Dom6Browser)"


@lru_cache(maxsize=None)
def poptype_table() -> dict[int, dict]:
    """population type id -> {"name", "troops": [unit ids], "commanders": [unit ids], "pd"}: the executable's own
    table (data/poptype_recruits.json). Where the E33 host sweep covered a type, both agree."""
    return {int(k): v for k, v in measured.load_json("poptype_recruits.json")["types"].items()}


def poptype_complete(poptype_id: int | None) -> bool:
    """The whole recruit list of this population type is known: it is in the executable's table (all 82 types),
    or every unit id was tried on the host there (E33). A unit that is not on the list is refused."""
    if poptype_id is None:
        return False
    return poptype_id in poptype_table() or measured.entry("poptypes", f"poptype:{poptype_id}:complete") is not None


def poptype_host_checked(poptype_id: int | None) -> bool:
    """The E33 sweep tried every unit id in a province of this type and the host's verdicts are recorded."""
    return poptype_id is not None and measured.entry("poptypes", f"poptype:{poptype_id}:complete") is not None


def poptype_recruits(poptype_id: int | None) -> list[tuple[int, str]]:
    """(unit id, "troop" | "commander") this population type offers: the executable's table, plus anything the
    host accepted there that the table lacks (E33, E29)."""
    if poptype_id is None:
        return []
    t = poptype_table().get(poptype_id) or {}
    out = {u: "troop" for u in t.get("troops", [])}
    out.update({u: "commander" for u in t.get("commanders", [])})
    pre = f"poptype:{poptype_id}:unit:"
    for e in measured.entries("poptypes"):
        if e["key"].startswith(pre):
            out.setdefault(int(e["key"][len(pre):]), e.get("kind", "troop"))
    return sorted(out.items())


@lru_cache(maxsize=None)
def measured_kinds() -> dict[int, str]:
    """unit id -> the queue the host took it from ("troop" | "commander"), for independents and site recruits (E33).
    The data tables are wrong for independent commanders (Commander 34 and 3186 count as troops there)."""
    out: dict[int, str] = {}
    for t in poptype_table().values():
        for u in t["troops"]:
            out.setdefault(u, "troop")
        for u in t["commanders"]:
            out[u] = "commander" if out.get(u) in (None, "commander") else out[u]
    for topic in ("poptypes", "site_recruits"):
        for e in measured.entries(topic):
            if e.get("value") is True and e.get("kind") and ":unit:" in e["key"]:
                out.setdefault(int(e["key"].rsplit(":", 1)[1]), e["kind"])
    return out


def independent(poptype: dict | None, uid: int) -> tuple[str, str] | None:
    """(evidence, source) when the province's population type is known or expected to recruit this independent:
    the host accepted it (measured/poptypes.json: the E33 sweep, or seen arriving in a run, E29), or, for a
    population type not swept yet, its name matches the type's name ('Hvy Inf' -> a 'Heavy Infantry'; a weak
    guess: look-alike types use different unit ids). None when nothing is known or the swept list lacks it."""
    if not poptype or poptype.get("id") is None:
        return None
    e = measured.entry("poptypes", f"poptype:{poptype['id']}:unit:{uid}")
    if e is not None:
        return CONFIRMED, f"the host accepted it there ({', '.join(e.get('seen', [])[:2])})"
    t = poptype_table().get(poptype["id"])
    if t is not None and uid in t["troops"] + t["commanders"]:
        return HYPOTHESIS, TABLE_SOURCE
    if poptype_complete(poptype["id"]):
        return None
    uname = (STATIC.unit_name(uid) or "").lower()
    for part in _pop_parts(poptype.get("name") or ""):
        if all(w in uname for w in part):
            return HYPOTHESIS, f"the population type {poptype.get('name')!r} names it"
    return None


def independents_seen(poptype_id: int | None) -> list[int]:
    """Independent units measured arriving from this population type."""
    if poptype_id is None:
        return []
    pre = f"poptype:{poptype_id}:unit:"
    return sorted(int(e["key"][len(pre):]) for e in measured.entries("poptypes") if e["key"].startswith(pre))


def is_commander(nid: int, uid: int) -> bool:
    """Commander or troop: the manual's national tables when they list the unit (they mark capital-only commanders
    such as Ulm's Lord Guardian 113 and Master Mason 748, which the data tables miss), else the data tables.
    ai40 E4: 113 written to the troop queue was dropped by the host (RE_LOG E29)."""
    c = for_unit(nid, uid).commander
    if c is not None:
        return bool(c)
    k = measured_kinds().get(uid)           # independents and site recruits: the queue the host took them from (E33)
    return k == "commander" if k else STATIC.is_commander(uid, nid)


@dataset_cache
def for_unit(nid: int, uid: int) -> Recruitability:
    e = manual.unit(nid, uid)
    if e is not None:
        phrase = e.get("where")
        places = DEFAULT if phrase is None else PHRASES.get(phrase)
        note = "" if places is not None else f"manual says: {phrase}"
        return Recruitability(uid, places, phrase_evidence(phrase), f"{manual.source(nid)}: {phrase or 'recruited in forts'}",
                              e.get("commander"), e.get("max_per_month"), e.get("rec"), e.get("gold"), note)
    places: list[Place] = []
    srcs = []
    if uid in _start_site_units(nid):
        places.append(CAPITAL)
        srcs.append(f"home recruit of start site {_start_site_units(nid)[uid]}")
    lists = STATIC.recruit_lists(nid)
    if uid in lists["fort"][0] | lists["fort"][1]:
        places.append(ANY_FORT)
        srcs.append("fort list")
    if uid in lists["nonfort"][0] | lists["nonfort"][1]:
        places.append(NONFORT)
        srcs.append("non-fort list")
    if uid in lists["coast"][0] | lists["coast"][1]:
        places.append(COASTAL_FORT)
        srcs.append("coast list")
    unclear = False
    for a, v in STATIC.nation_attributes.get(nid, []):
        if not v.isdigit() or int(v) != uid or a not in _ALL_ATTR:
            continue
        srcs.append(f"nation attribute {a}")
        if a in _TERRAIN_ATTR:
            places.append(_terr(*_TERRAIN_ATTR[a], fort=False if a % 2 == 0 else None))
        elif a in _COAST_ATTR:
            places.append(COASTAL_FORT)
        elif a in _UW_ATTR:
            places.append(UW_FORT)
        elif a in _LAND_ATTR:
            places.append(Place(fort=True, water=False))
        elif a in _FORT_ATTR:
            places.append(ANY_FORT)
        else:
            places.append(ANY_FORT)
            unclear = True
    if not places:
        return Recruitability(uid, (), UNKNOWN, "not in the nation's manual entry or recruit lists",
                              note="independent or site recruit: depends on the province, not modelled")
    return Recruitability(uid, tuple(dict.fromkeys(places)), UNKNOWN if unclear else HYPOTHESIS,
                          "data tables: " + ", ".join(srcs), STATIC.is_commander(uid, nid),
                          _int((STATIC.units.get(uid) or {}).get("reclimit")) or None,
                          note="terrain-specific fort recruit; the terrain is not modelled" if unclear else "")


def site_offers(nid: int, site_ids, uid: int) -> int | None:
    """The site in the province that offers this unit (mon/com, or natmon/natcom for its nation)."""
    for sid in site_ids:
        m = measured.entry("site_recruits", f"site:{sid}:unit:{uid}")
        if m is not None and m.get("value") is True:
            return sid                          # accepted by the host there (E33), listed in the data or not
        if m is not None and m.get("value") is False:
            continue                            # in the data, thrown out by the host
        if uid in site_units(nid, sid):
            return sid
    return None


def site_units(nid: int, sid: int) -> list[int]:
    """Units a site lets its owner recruit: the data tables' mon/com columns (natmon/natcom for its nation), plus
    what the host accepted there and minus what it threw out (measured/site_recruits.json, E33)."""
    s = STATIC.sites.get(sid) or {}
    cols = [f"mon{i}" for i in range(1, 6)] + [f"com{i}" for i in range(1, 6)]
    if s.get("nationalrecruits") == str(nid):
        cols += ["natmon", "natcom"]
    ids = [int(s[c]) for c in cols if (s.get(c) or "").isdigit() and int(s[c]) in STATIC.units]
    pre = f"site:{sid}:unit:"
    for e in measured.entries("site_recruits"):
        if e["key"].startswith(pre):
            u = int(e["key"][len(pre):])
            if e.get("value") is True and u not in ids:
                ids.append(u)
            elif e.get("value") is False and u in ids:
                ids.remove(u)
    return ids


def check(nid: int, uid: int, prov: dict) -> tuple[bool | None, Recruitability, str]:
    """(allowed?, recruitability, reason). allowed None: not modelled (independent, unknown phrase)."""
    rc = for_unit(nid, uid)
    site = site_offers(nid, prov.get("site_ids", []), uid)
    if site is not None:
        return True, rc, f"offered by site {site} ({STATIC.site_name(site)}) in the province"
    if not rc.places:
        return None, rc, rc.note or rc.describe()
    if any(p.matches(prov) for p in rc.places):
        return True, rc, rc.describe()
    return False, rc, f"{STATIC.unit_name(uid)} can be recruited in {rc.describe()}"


@dataset_cache
def national_units(nid: int) -> tuple[int, ...]:
    """Every unit the nation recruits somewhere (manual entry, recruit lists, attributes, start sites)."""
    ids = {u["id"] for u in manual.units(nid) if u.get("id") is not None}
    for cs, ts in STATIC.recruit_lists(nid).values():
        ids |= cs | ts
    for a, v in STATIC.nation_attributes.get(nid, []):
        if v.isdigit() and a in _ALL_ATTR:
            ids.add(int(v))
    ids |= set(_start_site_units(nid))
    return tuple(sorted(i for i in ids if i in STATIC.units))
