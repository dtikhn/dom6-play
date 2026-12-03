"""Game-data tables: dom6inspector CSVs vendored in ./vanilla, or a mod data set over them.

A data set (staticdata/datasets.py, plan 20) is a folder holding only the tables a mod stack changed; `path()`
takes a table from there when it has one, else from ./vanilla. With no data set active (every vanilla game) all
tables are read from ./vanilla exactly as before."""
from __future__ import annotations

import csv
from functools import lru_cache
from pathlib import Path

VANILLA = Path(__file__).parent / "vanilla"


def _read(name: str, key: str = "id", path: Path | None = None) -> dict[int, dict[str, str]]:
    path = path or VANILLA / f"{name}.csv"
    out: dict[int, dict[str, str]] = {}
    with path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            k = row.get(key, "")
            try:
                out[int(k)] = row
            except ValueError:
                continue
    return out


class StaticData:
    """Lazy id -> row lookups. Missing ids return None, never raise."""

    def __init__(self, root: Path | None = None):
        self._root = root

    def path(self, name: str) -> Path:
        """A table file: the active data set's copy when it has one, else the vanilla one."""
        if self._root is not None:
            p = self._root / name
            if p.exists():
                return p
        return VANILLA / name

    def _set_root(self, root: Path | None) -> None:
        """Point at another data set (datasets.activate) and drop every table read so far."""
        self._root = root
        for v in type(self).__dict__.values():
            f = getattr(v, "fget", None)
            if f is not None and hasattr(f, "cache_clear"):
                f.cache_clear()

    def _table(self, name: str, key: str = "id") -> dict[int, dict[str, str]]:
        return _read(name, key, self.path(f"{name}.csv"))

    @property
    @lru_cache(maxsize=None)
    def units(self):
        return self._table("BaseU")

    @property
    @lru_cache(maxsize=None)
    def items(self):
        return self._table("BaseI")

    @property
    @lru_cache(maxsize=None)
    def spells(self):
        return self._table("spells")

    @property
    @lru_cache(maxsize=None)
    def sites(self):
        return self._table("MagicSites")

    @property
    @lru_cache(maxsize=None)
    def nations(self):
        return self._table("nations")

    @property
    @lru_cache(maxsize=None)
    def mercenaries(self):
        return self._table("Mercenary")

    @property
    @lru_cache(maxsize=None)
    def weapons(self):
        return self._table("weapons")

    @property
    @lru_cache(maxsize=None)
    def armors(self):
        return self._table("armors")

    @property
    @lru_cache(maxsize=None)
    def armor_protection(self) -> dict[int, dict[int, int]]:
        """armour id -> {zone: protection} (protections_by_armor.csv; zone 1 head, 2-4 body, 5 shield: hypothesis)."""
        out: dict[int, dict[int, int]] = {}
        with self.path("protections_by_armor.csv").open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                try:
                    out.setdefault(int(row["armor_number"]), {})[int(row["zone_number"])] = int(row["protection"])
                except (KeyError, ValueError):
                    continue
        return out

    @property
    @lru_cache(maxsize=None)
    def weapon_effects(self):
        return self._table("effects_weapons", "record_id")

    @property
    @lru_cache(maxsize=None)
    def effect_names(self) -> dict[int, str]:
        return {k: r.get("name", "") for k, r in self._table("effects_info", "number").items()}

    @property
    @lru_cache(maxsize=None)
    def effect_modifier_bits(self) -> list[tuple[int, str]]:
        return [(k, r.get("bit_name", "")) for k, r in self._table("effect_modifier_bits", "bit_value").items()]

    @property
    @lru_cache(maxsize=None)
    def terrain_bits(self):
        return {int(r["bit_value"]): r["bit_name"] for r in self._table("map_terrain_types", "bit_value").values()}

    @property
    @lru_cache(maxsize=None)
    def leader_types(self) -> dict[int, set[int]]:
        """nation -> commander unit ids recruitable somewhere (fort, non-fort, coast)."""
        return self._by_nation("fort_leader_types_by_nation", "nonfort_leader_types_by_nation", "coast_leader_types_by_nation")

    @property
    @lru_cache(maxsize=None)
    def troop_types(self) -> dict[int, set[int]]:
        return self._by_nation("fort_troop_types_by_nation", "nonfort_troop_types_by_nation", "coast_troop_types_by_nation")

    @property
    @lru_cache(maxsize=None)
    def site_commanders(self) -> frozenset[int]:
        """Units a magic site recruits as commanders (#com / #homecom: MagicSites com1-5, hcom1-5)."""
        out = set()
        for site in self.sites.values():
            for i in range(1, 6):
                for k in (f"com{i}", f"hcom{i}"):
                    v = (site.get(k) or "").strip()
                    if v.isdigit() and int(v):
                        out.add(int(v))
        return frozenset(out)

    # nation attributes that list recruitable units (dom6inspector MNation.js)
    RECRUIT_ATTRS = {
        "coast_commanders": {158, 159, 739}, "coast_troops": {160, 161, 162, 738},
        "land_commanders": {163}, "underwater_commanders": {186}, "underwater_troops": {187, 189, 190, 191, 213},
        "forest_troops": {294, 412}, "forest_commanders": {295, 413}, "swamp_troops": {296}, "swamp_commanders": {297},
        "mountain_troops": {298, 408}, "mountain_commanders": {299, 409}, "waste_troops": {300, 416}, "waste_commanders": {301, 417},
        "cave_troops": {302}, "cave_commanders": {303}, "plains_troops": {404, 406}, "plains_commanders": {405, 407},
        "heroes": {139, 140, 141, 142, 143, 144}, "multiheroes": {145, 146, 149},
        "special_commanders": {689}, "special_troops": {688},
    }

    @property
    @lru_cache(maxsize=None)
    def nation_attributes(self) -> dict[int, list[tuple[int, str]]]:
        return self._attributes("attributes_by_nation", "nation_number")

    @property
    @lru_cache(maxsize=None)
    def spell_attributes(self) -> dict[int, list[tuple[int, str]]]:
        """spell -> [(attribute, raw_value)]: range (700), casting conditions (701-738) ..."""
        return self._attributes("attributes_by_spell", "spell_number")

    @property
    @lru_cache(maxsize=None)
    def attribute_keys(self) -> dict[int, dict[str, str]]:
        return self._table("attribute_keys", "number")

    @property
    @lru_cache(maxsize=None)
    def spell_effects(self) -> dict[int, dict[str, str]]:
        """effects_spells.csv by record_id (spells.effect_record_id): ritual flag, duration, object type."""
        return self._table("effects_spells", "record_id")

    @property
    @lru_cache(maxsize=None)
    def abilities(self) -> dict[str, dict[str, str]]:
        """Unit ability glossary by BaseU column: label, fmt, inline, note (abilities.tsv, written by hand from
        the game's tooltips; tools/build_ability_glossary.py adds rows for new columns)."""
        with (VANILLA.parent / "abilities.tsv").open(encoding="utf-8", newline="") as f:
            return {r["key"]: r for r in csv.DictReader(f, delimiter="\t")}

    @property
    @lru_cache(maxsize=None)
    def spell_descr(self) -> dict[int, dict[str, str]]:
        """The game's spell texts by id: text, details (descr_spells.tsv, tools/build_descriptions.py)."""
        return self._descr("descr_spells.tsv")

    @property
    @lru_cache(maxsize=None)
    def item_descr(self) -> dict[int, dict[str, str]]:
        return self._descr("descr_items.tsv")

    @property
    @lru_cache(maxsize=None)
    def unit_descr(self) -> dict[int, dict[str, str]]:
        """Unit texts of a mod data set (#descr); vanilla has none (the inspector data carries no unit texts)."""
        return self._descr("descr_units.tsv")

    @property
    @lru_cache(maxsize=None)
    def nation_descr(self) -> dict[int, dict[str, str]]:
        """Nation texts of a mod data set (#summary, #descr, #brief); vanilla has none here."""
        return self._descr("descr_nations.tsv")

    @property
    @lru_cache(maxsize=None)
    def bless(self) -> dict[int, dict[str, str]]:
        """Bless effects by the id the turn file stores (bless.tsv, read from the executable by
        tools/build_bless_table.py): path requirements, cost, scale requirement, stackable, passive, incarnate, text."""
        with self.path("bless.tsv").open(encoding="utf-8", newline="") as f:
            return {int(r["id"]): r for r in csv.DictReader(f, delimiter="	", quoting=csv.QUOTE_NONE)}

    def _descr(self, name: str) -> dict[int, dict[str, str]]:
        path = self.path(name)
        if not path.exists():
            return {}
        with path.open(encoding="utf-8", newline="") as f:
            return {int(r["id"]): r for r in csv.DictReader(f, delimiter="	", quoting=csv.QUOTE_NONE)}

    def _attributes(self, name: str, key: str) -> dict[int, list[tuple[int, str]]]:
        out: dict[int, list[tuple[int, str]]] = {}
        path = self.path(f"{name}.csv")
        with path.open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                try:
                    out.setdefault(int(row[key]), []).append((int(row["attribute"]), row["raw_value"]))
                except (ValueError, KeyError):
                    continue
        return out

    RECRUIT_LISTS = ("fort", "nonfort", "coast")

    @property
    @lru_cache(maxsize=None)
    def recruit_tables(self) -> dict[str, dict[str, dict[int, set[int]]]]:
        """'fort' | 'nonfort' | 'coast' -> {'commanders': nation -> units, 'troops': nation -> units}."""
        return {where: {"commanders": self._by_nation(f"{where}_leader_types_by_nation"),
                        "troops": self._by_nation(f"{where}_troop_types_by_nation")} for where in self.RECRUIT_LISTS}

    def recruit_lists(self, nid: int) -> dict[str, tuple[set[int], set[int]]]:
        """where -> (commanders, troops) of one nation, the three lists kept apart."""
        return {where: (t["commanders"].get(nid, set()), t["troops"].get(nid, set())) for where, t in self.recruit_tables.items()}

    def nation_recruits(self, nid: int) -> dict[str, list[int]]:
        """Everything the data says a nation can recruit, by where: fort lists, terrain
        and coast lists from the nation attributes, capital-site recruits, heroes."""
        out: dict[str, list[int]] = {"fort_commanders": sorted(self.leader_types.get(nid, set())),
                                     "fort_troops": sorted(self.troop_types.get(nid, set()))}
        for attr, val in self.nation_attributes.get(nid, []):
            for bucket, ids in self.RECRUIT_ATTRS.items():
                if attr in ids:
                    try:
                        v = int(val)
                    except ValueError:
                        continue
                    if v in self.units and v not in out.setdefault(bucket, []):
                        out[bucket].append(v)
        for site in self.sites.values():
            if site.get("nationalrecruits") == str(nid):
                for col in ("mon1", "mon2", "mon3", "mon4", "mon5", "natmon"):
                    v = site.get(col)
                    if v and v.isdigit() and int(v) in self.units:
                        out.setdefault("site_troops", []).append(int(v))
                for col in ("com1", "com2", "com3", "com4", "com5", "natcom"):
                    v = site.get(col)
                    if v and v.isdigit() and int(v) in self.units:
                        out.setdefault("site_commanders", []).append(int(v))
        return {k: v for k, v in out.items() if v}

    def national_site_of(self, nid: int, uid: int) -> dict | None:
        """The magic site that lets a nation recruit a unit ("site" recruits), and whether the nation starts with it.
        A start site is in the capital. Any other is an ordinary magic site that has to be found, and most games
        never see it (MA Marignon's Eternal Knight: The Holy Crypt of Anre, not one of its two start sites)."""
        start = set()
        for attr, val in self.nation_attributes.get(nid, []):
            if attr in (52, 100):                    # #startsite
                try:
                    start.add(int(val))
                except ValueError:
                    pass
        cols = ("mon1", "mon2", "mon3", "mon4", "mon5", "natmon", "com1", "com2", "com3", "com4", "com5", "natcom")
        for sid, site in self.sites.items():
            if site.get("nationalrecruits") == str(nid) and any(site.get(c) == str(uid) for c in cols):
                return {"id": sid, "name": site.get("name"), "start_site": sid in start}
        return None

    def _by_nation(self, *names: str) -> dict[int, set[int]]:
        out: dict[int, set[int]] = {}
        for name in names:
            path = self.path(f"{name}.csv")
            if not path.exists():
                continue
            with path.open(encoding="utf-8", newline="") as f:
                for row in csv.DictReader(f, delimiter="\t"):
                    try:
                        out.setdefault(int(row["nation_number"]), set()).add(int(row["monster_number"]))
                    except (ValueError, KeyError):
                        continue
        return out

    def is_commander(self, uid: int, nation: int | None = None) -> bool:
        """True when the unit is a recruitable commander (of this nation first, else of any nation)."""
        if nation is not None:
            if uid in self.leader_types.get(nation, set()):
                return True
            if uid in self.troop_types.get(nation, set()):
                return False
            for bucket, ids in self.nation_recruits(nation).items():
                if uid in ids:
                    return "commander" in bucket or "hero" in bucket
        if uid in self.site_commanders:         # a site's #com (Hellenika's Boar Lord 11813, vanilla Knight Commander)
            return True
        if any(uid in t for t in self.leader_types.values()):
            return True
        if any(uid in t for t in self.troop_types.values()):
            return False
        # not in any recruit table (a few capital-only units): magic or priest levels make it a commander
        r = self.units.get(uid)
        if r:
            if any(r.get(c) not in ("", "0", None) for c in ("F", "A", "W", "E", "S", "D", "N", "G", "B", "H")):
                return True
            if r.get("nbr1") not in ("", "0", None):
                return True
        return False

    def unit_name(self, uid: int | None) -> str | None:
        r = self.units.get(uid) if uid is not None else None
        return r["name"] if r else None

    def item_name(self, iid: int | None) -> str | None:
        r = self.items.get(iid) if iid is not None else None
        return r["name"] if r else None

    def spell_name(self, sid: int | None) -> str | None:
        r = self.spells.get(sid) if sid is not None else None
        return r["name"] if r else None

    def site_name(self, sid: int | None) -> str | None:
        r = self.sites.get(sid) if sid is not None else None
        return r["name"] if r else None

    @property
    @lru_cache(maxsize=None)
    def poptypes(self) -> dict[int, dict[str, str]]:
        """Population types, modding manual 6.36 p62 (SOURCE.md)."""
        return self._table("poptypes")

    def poptype_name(self, pid: int | None) -> str | None:
        r = self.poptypes.get(pid) if pid else None
        return r["name"] if r else None

    def nation_name(self, nid: int | None) -> str | None:
        r = self.nations.get(nid) if nid is not None else None
        return r["name"] if r else None

    def terrain_names(self, mask: int, known: bool = True) -> list[str]:
        """Dominions 6 names (staticdata/terrain.py); the CSV's labels are older."""
        from .terrain import names
        return names(mask, known)


def search_names(text: str, rows: dict) -> list[tuple[int, str]]:
    """(id, name) of the rows whose name holds every word of `text` (a second try with singular words); the exact
    match first, then prefix matches, then shorter names. Shared by `dom static search` and name arguments."""
    words = [w for w in text.lower().split() if w]
    out: list[tuple[int, str]] = []
    for attempt in (words, [w.rstrip("s") for w in words]):
        out = [(i, r.get("name") or "") for i, r in rows.items()
               if attempt and all(w in (r.get("name") or "").lower() for w in attempt)]
        if out:
            break
    out.sort(key=lambda h: (h[1].lower() != text.lower(), not h[1].lower().startswith(words[0]) if words else 0,
                            len(h[1]), h[0]))
    return out


STATIC = StaticData()
