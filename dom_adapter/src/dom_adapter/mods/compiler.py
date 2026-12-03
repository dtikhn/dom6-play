"""Apply a stack of Dominions 6 mod files (.dm) to the vanilla data tables (plan 20).

The result is a set of tables in the vanilla shapes plus side files:
  touched.json     {kind: {id: [aspect, ...]}}: what a mod made ('new') or changed; drives `DataSet.pristine`
  provenance.json  {kind: {id: [{mod, line}]}}: the mod blocks that made or changed an entity
  extras.json      {kind: {id: {command: value}}}: commands the tables have no column for (kept, shown raw)
  internal.json    {kind: {id: reason}}: mod machinery agents should not be offered (finalize step)
  nation_rules.json, nation_recruits.json, descr_units.tsv, ...

The command semantics follow dom6inspector's parsemod.js (GPLv3, corpus/dl/dom6inspector/scripts/parsemod.js),
the reference this compiler is checked against (`dom mods check`), and the modding manual (corpus/docs/dom6modman.txt).
What neither covers is recorded in `unhandled` (manifest) and makes the entity's aspect 'unmodelled'.
"""
from __future__ import annotations

import csv
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from .lexer import Cmd, read_text, tokenize
from .tables import Keyed, Multi

PATH_LETTERS = "FAWESDNGBH"                     # #magicskill / #path numbers 0-9
PATH_SETS = {50: "U", 51: "FAWE", 52: "SDNB", 53: "FAWESDNBH", 57: "FAWESDNBH"}
# #magicboost path numbers (modding manual: 0-9, 51 elements, 52 sorcery, 53 all) -> BaseU / BaseI columns
UNIT_BOOST = {**{i: (f"magicboost{L}",) for i, L in enumerate("FAWESDNGB")}, 51: tuple(f"magicboost{L}" for L in "FAWE"),
              52: tuple(f"magicboost{L}" for L in "SDNB"), 53: ("magicboostALL",)}
ITEM_BOOST = {**{i: (L,) for i, L in enumerate("FAWESDNGB")}, 51: tuple("FAWE"), 52: tuple("SDNB"), 53: tuple("FAWESDNGB")}
PATH_MASK = {128: "F", 256: "A", 512: "W", 1024: "E", 2048: "S", 4096: "D", 8192: "N", 16384: "G", 32768: "B", 65536: "H"}
SITE_PATH_NAMES = {0: "Fire", 1: "Air", 2: "Water", 3: "Earth", 4: "Astral", 5: "Death", 6: "Nature", 7: "Glamour",
                   8: "Blood", 9: "Holy"}
ITEM_TYPES = {1: "1-h wpn", 2: "2-h wpn", 3: "missile", 4: "shield", 5: "armor", 6: "helm", 7: "boots", 8: "misc",
              9: "crown", 10: "barding"}
# modding manual (Dom6): poor 10, ok 50 ("the default value"), good 100, expert 150, superior 200, for troops, magic
# and undead alike (the Dom5 values 40/80/120/160 were used here before plan 21)
LEADER = {f"{grade}{kind}leader": (col, v) for kind, col in (("", "leader"), ("magic", "magicleader"), ("undead", "undeadleader"))
          for grade, v in (("no", 0), ("poor", 10), ("ok", 50), ("good", 100), ("expert", 150), ("superior", 200))}
# What the game gives a #newmonster (and a #clear) before the mod's own commands: plan 21, the user's game-screen
# readings of Kaeonian Warsmith 12118 and Makedonian Hoplite 12000 (no stat commands but mr/mor/enc: hp, str, att,
# def, prec 10, size 3, combat speed 11 with armour), leadership 50 = the modding manual's default, item slots as a
# vanilla human. mapmove 14 and ap 12 are the vanilla human values (hypothesis: every Hellenika unit sets mapmove).
NEW_MONSTER = {"hp": 10, "str": 10, "att": 10, "def": 10, "prec": 10, "prot": 0, "mr": 10, "mor": 10, "enc": 3, "ap": 12,
               "size": 3, "ressize": 3, "mapmove": 14, "leader": 50, "hand": 2, "head": 1, "body": 1, "foot": 1, "misc": 2,
               "rt": 1}
CLEARSPEC = ("female mounted holy animal undead demon magicbeing stonebeing inanimate coldblood immortal blind unique "
             "shatteredsoul immobile aquatic amphibian pooramphibian flying stormimmune sailing forestsurvival "
             "mountainsurvival swampsurvival wastesurvival coldres fireres poisonres shockres darkvision stealthy "
             "illusion spy assassin seduce succubus beckon startage maxage older healer heal noheal startaff "
             "supplybonus neednoteat uwdamage homesick coldpower firepower stormpower darkpower springpower "
             "summerpower fallpower winterpower ambidextrous banefireshield berserk ethereal standard animalawe awe "
             "fear regeneration reinvigoration fireshield heat cold iceprot trample entangle eyeloss horrormark "
             "poisonarmor poisoncloud diseasecloud bloodvengeance castledef siegebonus patrolbonus pillagebonus "
             "researchbonus forgebonus douse nobadevents incunrest spreaddom leper popkill inquisitor heretic").split()
COSMETIC = {"spr1", "spr2", "spr", "unmountedspr1", "unmountedspr2", "xspr1", "xspr2", "speciallook", "copyspr",
            "flightspr", "explspr", "flyspr", "sound", "sample", "drawsize", "itemdrawsize", "icon", "flag",
            "color", "secondarycolor", "templepic", "fixedname", "nametype"}
# unit columns that, when changed, mean vanilla knowledge about the unit's price or recruiting no longer holds
UNIT_COST_COLS = {"basecost", "rcost", "rpcost", "rt", "reclimit", "holy", "slowrec", "noslowrec"}

# nation recruit commands -> (attribute number the CLI already reads, bucket)
NATION_RECRUIT_ATTR = {
    "forestrec": 294, "forestcom": 295, "swamprec": 296, "swampcom": 297, "mountainrec": 298, "mountaincom": 299,
    "wasterec": 300, "wastecom": 301, "caverec": 302, "cavecom": 303, "plainrec": 404, "plaincom": 405,
    "plainfortrec": 406, "plainfortcom": 407, "mountainfortrec": 408, "mountainfortcom": 409,
    "swampfortrec": 410, "swampfortcom": 411, "forestfortrec": 412, "forestfortcom": 413,
    "cavefortrec": 414, "cavefortcom": 415, "wastefortrec": 416, "wastefortcom": 417,
    "coastcom1": 158, "coastcom2": 159, "coastcom": 158, "coastfortcom": 739, "coastunit1": 160, "coastunit2": 161,
    "coastunit3": 162, "coastrec": 160, "coastfortrec": 738, "coastfortrec1": 738,
    "landcom": 163, "uwcom": 186, "uwrec": 187,
    "hero1": 139, "hero2": 140, "hero3": 141, "hero4": 142, "hero5": 143, "hero6": 144,
    "multihero1": 145, "multihero2": 146, "multihero3": 149,
}
NATION_NUM_ATTR = {"templecost": 133, "labcost": 134, "castleprod": 136, "merccost": 271, "fortera": 351,
                   "homefort": 353, "buildfort": 354}
NATION_SCALE = {"moreorder": "order", "moreprod": "prod", "moreheat": "heat", "moregrowth": "growth",
                "moreluck": "luck", "moremagic": "magic"}
NATION_BLESS_BONUS = {"fireblessbonus": "F", "airblessbonus": "A", "waterblessbonus": "W", "earthblessbonus": "E",
                      "astralblessbonus": "S", "deathblessbonus": "D", "natureblessbonus": "N",
                      "glamourblessbonus": "G", "bloodblessbonus": "B", "blessbonus": "any"}
NATION_PD = {"defcom1", "defcom2", "defunit1", "defunit1b", "defunit1c", "defunit1d", "defunit2", "defunit2b",
             "defmult1", "defmult1b", "defmult1c", "defmult1d", "defmult2", "defmult2b", "wallcom", "wallunit",
             "wallmult", "guardcom", "guardunit", "guardmult", "uwdefcom1", "uwdefcom2", "uwdefunit1", "uwdefunit1b",
             "uwdefunit1c", "uwdefunit2", "uwdefunit2b", "uwdefmult1", "uwdefmult1b", "uwdefmult1c", "uwdefmult2",
             "uwdefmult2b", "uwwallunit", "uwwallcom", "uwwallmult"}

# spell commands -> the attributes_by_spell number the vanilla data uses for the same condition (attribute_keys.csv
# names the command for most; 616 for #reqspellsinger is the value vanilla's Chorus spells carry: hypothesis)
SPELL_ATTR = {"provrange": 700, "onlygeodst": 701, "onlygeosrc": 702, "nogeosrc": 703, "nogeodst": 704,
              "nowatertrace": 705, "nolandtrace": 706, "hiddenench": 708, "onlyatsite": 711, "onlycoastsrc": 713,
              "spellreqfly": 715, "reqspellsinger": 718, "uniquetarget": 725, "friendlyench": 729, "onlymnr": 731,
              "sethome": 733, "onlyowndst": 738, "godpathspell": 750}

OPEN = {"newmonster": ("unit", True), "selectmonster": ("unit", False), "newspell": ("spell", True),
        "selectspell": ("spell", False), "newweapon": ("weapon", True), "selectweapon": ("weapon", False),
        "newarmor": ("armor", True), "selectarmor": ("armor", False), "newitem": ("item", True),
        "selectitem": ("item", False), "newsite": ("site", True), "selectsite": ("site", False),
        "newnation": ("nation", True), "selectnation": ("nation", False), "selectbless": ("bless", False),
        "newevent": ("event", True), "selectnametype": ("nametype", False),
        "selectpoptype": ("poptype", False), "newmerc": ("merc", True), "selectsound": ("sound", False),
        "newtemplate": ("template", True)}
KIND_TABLE = {"unit": "units", "spell": "spells", "weapon": "weapons", "armor": "armors", "item": "items",
              "site": "sites", "nation": "nations", "bless": "bless"}

# ids of blocks opened without a number. Spells: host-measured (RE_LOG E71): the first #newspell is 1500, then one up
# per #newspell in load order (not the manual's 2000+, not the first free id). The others are the modding manual's
# ranges (hypothesis; Hellenika numbers all of them but one site).
ID_POLICY = {"spell": 1500, "weapon": 1000, "armor": 400, "item": 700, "site": 1700, "nation": 150, "unit": 5000}


class ModError(Exception):
    pass


_WEAPON_FLAGS: dict[str, tuple[bool, int]] | None = None


def weapon_flag_bits() -> dict[str, tuple[bool, int]]:
    """#<flag> -> (sets the bit?, bit) from effect_modifier_bits.csv ("{Wpn: #slash}"; "not #nostr" clears)."""
    global _WEAPON_FLAGS
    if _WEAPON_FLAGS is None:
        import re
        out = {}
        text = (Path(__file__).resolve().parent.parent / "staticdata" / "vanilla" / "effect_modifier_bits.csv").read_text(encoding="utf-8")
        for line in text.splitlines()[1:]:
            bit, _, rest = line.partition("	")
            m = re.search(r"\{Wpn: (not )?#([a-z_]+)\}", rest)
            if m and bit.isdigit():
                out[m.group(2)] = (not m.group(1), int(bit))
        _WEAPON_FLAGS = out
    return _WEAPON_FLAGS


def _s(v) -> str:
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v)


@dataclass
class Report:
    unhandled: Counter = field(default_factory=Counter)        # "kind:cmd" -> count
    errors: list[str] = field(default_factory=list)
    counts: Counter = field(default_factory=Counter)            # "new unit" ... -> count
    deferred_unresolved: list[str] = field(default_factory=list)


class Compiler:
    def __init__(self):
        self.units = Keyed("BaseU")
        self.items = Keyed("BaseI")
        self.spells = Keyed("spells")
        self.weapons = Keyed("weapons")
        self.armors = Keyed("armors")
        self.sites = Keyed("MagicSites")
        self.nations = Keyed("nations")
        self.spell_effects = Keyed("effects_spells", "record_id")
        self.weapon_effects = Keyed("effects_weapons", "record_id")
        self.bless = Keyed("bless", "id", ".tsv", csv.QUOTE_NONE)
        self.nation_attrs = Multi("attributes_by_nation", "nation_number")
        self.spell_attrs = Multi("attributes_by_spell", "spell_number")
        self.realms = Multi("realms", "monster_number")
        self.armor_prot = Multi("protections_by_armor", "armor_number")
        self.by_nation = {n: Multi(n, "nation_number") for n in (
            "fort_leader_types_by_nation", "fort_troop_types_by_nation", "nonfort_leader_types_by_nation",
            "nonfort_troop_types_by_nation", "coast_leader_types_by_nation", "coast_troop_types_by_nation",
            "pretender_types_by_nation", "unpretender_types_by_nation")}
        self.descr: dict[str, dict[int, dict[str, str]]] = defaultdict(dict)    # kind -> id -> {text, details}
        self.touched: dict[str, dict[int, set[str]]] = defaultdict(lambda: defaultdict(set))
        self.provenance: dict[str, dict[int, list[dict]]] = defaultdict(lambda: defaultdict(list))
        self.extras: dict[str, dict[int, dict[str, object]]] = defaultdict(lambda: defaultdict(dict))
        self.nation_rules: dict[int, dict] = defaultdict(dict)
        self.nation_recruits: dict[int, list[dict]] = defaultdict(list)
        self.events = 0
        self.report = Report()
        self.lookup: dict[str, dict[str, int]] = {k: {} for k in KIND_TABLE}
        for kind, tname in KIND_TABLE.items():
            for rid, row in getattr(self, tname).rows.items():
                n = (row.get("name") or "").strip().lower()
                if n and n not in self.lookup[kind]:
                    self.lookup[kind][n] = rid
        self._deferred: list[tuple] = []
        # open block
        self.kind: str | None = None
        self.rid: int | None = None
        self.mod = ""
        self._unit_weapons_cleared: set[int] = set()

    # ------------------------------------------------------------------ helpers
    def table(self, kind: str) -> Keyed:
        return getattr(self, KIND_TABLE[kind])

    @property
    def row(self) -> dict[str, str]:
        return self.table(self.kind).rows[self.rid]

    def touch(self, aspect: str, kind: str | None = None, rid: int | None = None) -> None:
        self.touched[kind or self.kind][self.rid if rid is None else rid].add(aspect)

    def ref_id(self, kind: str, c: Cmd, *, allow_negative=False) -> int | None:
        """A reference argument: a number as is, a name through the lookup (None when unknown)."""
        if c.n:
            v = int(c.n[0])
            return v if (v >= 0 or allow_negative) else v
        if c.s is not None:
            return self.lookup[kind].get(c.s.strip().lower())
        return None

    def _set(self, col: str, value) -> None:
        self.row[col] = _s(value)
        self.table(self.kind).dirty = True

    # ------------------------------------------------------------------ driver
    def apply_file(self, path: Path, mod_name: str | None = None) -> None:
        self.mod = mod_name or path.name
        for c in tokenize(read_text(path)):
            try:
                self.command(c)
            except ModError as e:
                self.report.errors.append(f"{self.mod}:{c.line}: {e}: {c.text.strip()[:120]}")
        if self.kind is not None:
            self.report.errors.append(f"{self.mod}: file ends inside a #{self.kind} block")
            self.kind = None
        self._resolve_deferred()

    def command(self, c: Cmd) -> None:
        if c.cmd in OPEN:
            if self.kind is not None:
                self.report.errors.append(f"{self.mod}:{c.line}: missing #end before #{c.cmd}")
            self.open(c)
            return
        if c.cmd == "end":
            self.kind, self.rid = None, None
            return
        if self.kind is None:
            return                          # global commands (#modname, #description, game settings): no table
        if self.kind in ("event", "nametype", "poptype", "merc", "sound", "template", "restricted"):
            return                          # not modelled (counted in open())
        if self.rid is None:
            return
        handler = getattr(self, f"_{self.kind}_cmd")
        handler(c)

    def open(self, c: Cmd) -> None:
        kind, is_new = OPEN[c.cmd]
        self.kind, self.rid = kind, None
        self.report.counts[f"{c.cmd}"] += 1
        if kind in ("event", "nametype", "poptype", "merc", "sound", "template", "restricted"):
            if kind == "event":
                self.events += 1
            if kind == "poptype":
                self.report.unhandled["poptype:selectpoptype"] += 1
            return
        tbl = self.table(kind)
        if kind == "bless":
            rid = self._bless_id(c)
            if rid is None:
                raise ModError("bless not found")
            self.rid = rid
        elif is_new:
            rid = int(c.n[0]) if c.n else tbl.next_free(ID_POLICY[kind])
            if rid in tbl.rows and rid not in tbl.vanilla_ids:
                self.report.errors.append(f"{self.mod}:{c.line}: #{c.cmd} {rid} reuses an id the stack made")
            row = tbl.new(rid)
            self.rid = rid
            self.touch("new")
            if kind == "unit":
                self._unit_defaults(row)
            if kind == "nation":
                row["file_name_base"] = f"modnat_{rid}"
            if kind == "spell":
                rec = self.spell_effects.next_free(max(self.spell_effects.rows) + 1 if self.spell_effects.rows else 1)
                e = self.spell_effects.new(rec)
                e["object_type"] = "Spell"
                row["effect_record_id"] = str(rec)
                row["effects_count"] = "1"
            if kind == "weapon":
                rec = self.weapon_effects.next_free(max(self.weapon_effects.rows) + 1)
                e = self.weapon_effects.new(rec)
                e["object_type"] = "Weapon"
                e["effect_number"] = "2"            # damage, as every plain vanilla weapon (667 of them)
                e["modifiers_mask"] = str(1 | 2097152)  # adds strength, nonmagical: until #nostr / #magic say otherwise
                row["effect_record_id"] = str(rec)
                row["nratt"] = "1"
        else:
            rid = self.ref_id(kind, c)
            if rid is None:
                raise ModError(f"#{c.cmd}: not found")
            if rid not in tbl.rows:
                # Dom6 creates a new entity on a #select of an unused id (Hellenika's items 750-1028, nations 220-231)
                row = tbl.new(rid)
                if kind == "nation":
                    row["file_name_base"] = f"modnat_{rid}"     # the turn files of mod nations (test_god: modnat_202)
                self.rid = rid
                self.touch("new")
            self.rid = rid
        self.provenance[kind][self.rid].append({"mod": self.mod, "line": c.line})

    def _unit_defaults(self, row: dict) -> None:
        hdr = self.units.header
        for k, v in NEW_MONSTER.items():
            if k in hdr:
                row[k] = str(v)
        self.units.dirty = True

    def _note(self, c: Cmd, aspect: str = "unmodelled") -> None:
        """A command with no column: keep its value and mark the entity."""
        if c.cmd in COSMETIC:
            return
        v = c.s if c.s is not None else (list(c.n) if len(c.n) > 1 else (c.n[0] if c.n else True))
        ex = self.extras[self.kind][self.rid]
        if c.cmd in ex and not isinstance(ex[c.cmd], list):
            ex[c.cmd] = [ex[c.cmd], v]
        elif c.cmd in ex:
            ex[c.cmd].append(v)
        else:
            ex[c.cmd] = v
        self.touch(aspect)
        self.report.unhandled[f"{self.kind}:{c.cmd}"] += 1

    def _generic(self, c: Cmd, aspect: str = "stats") -> bool:
        """Set a column of the same name. True when the table has one."""
        tbl = self.table(self.kind)
        if c.cmd not in tbl.header:
            return False
        if c.s is not None and not c.n:
            self._set(c.cmd, c.s)
        elif c.n:
            self._set(c.cmd, c.n[0])
        else:
            self._set(c.cmd, 1)
        self.touch(aspect)
        return True

    def _defer(self, kind: str, c: Cmd, fn) -> None:
        """Resolve a name reference now, or at the end of the file (a later block may define it)."""
        rid = self.ref_id(kind, c, allow_negative=True)
        if rid is not None:
            fn(rid)
        else:
            self._deferred.append((kind, c, fn, self.mod))

    def _resolve_deferred(self) -> None:
        left = []
        for kind, c, fn, mod in self._deferred:
            rid = self.ref_id(kind, c, allow_negative=True)
            if rid is None:
                left.append(f"{mod}:{c.line}: {kind} {c.s!r} not found ({c.text.strip()[:80]})")
            else:
                fn(rid)
        self._deferred = []
        self.report.deferred_unresolved += left

    # ------------------------------------------------------------------ units
    def _unit_cmd(self, c: Cmd) -> None:
        row, cmd = self.row, c.cmd
        if cmd == "name":
            self._set("name", (c.s or "").strip())
            self.lookup["unit"][(c.s or "").strip().lower()] = self.rid
            self.touch("text")
        elif cmd == "descr":
            self.descr["unit"].setdefault(self.rid, {})["text"] = c.s or ""
            self.touch("text")
        elif cmd == "copystats":
            src = self.ref_id("unit", c)
            if src is None or src not in self.units.rows:
                raise ModError("copystats: unit not found")
            keep = {"id": row["id"]}
            row.clear()
            row.update(self.units.rows[src])
            row.update(keep)
            self.units.dirty = True
            self.realms.drop(lambda r: r.get("monster_number") == str(self.rid))
            for r in self.realms.of(src):
                self.realms.add(monster_number=self.rid, realm=r.get("realm"))
            for k, v in (self.extras["unit"].get(src) or {}).items():
                self.extras["unit"][self.rid][k] = v
            if src in self.descr["unit"]:
                self.descr["unit"][self.rid] = dict(self.descr["unit"][src])
            self.touch("stats")
            self.touch("cost")
        elif cmd == "clear":
            for k in list(row):
                if k not in ("id", "name"):
                    row[k] = ""
            self._unit_defaults(row)
            self.units.dirty = True
            self.touch("stats")
            self.touch("cost")
        elif cmd == "clearweapons":
            for i in range(1, 8):
                row[f"wpn{i}"] = ""
            self.units.dirty = True
            self.touch("stats")
        elif cmd == "cleararmor":
            for i in range(1, 5):
                row[f"armor{i}"] = ""
            self.units.dirty = True
            self.touch("stats")
        elif cmd == "clearspec":
            for k in CLEARSPEC:
                if k in row:
                    row[k] = ""
            self.units.dirty = True
            self.touch("stats")
        elif cmd == "clearmagic":
            for p in PATH_LETTERS:
                row[p] = ""
            for i in range(1, 5):
                for k in ("rand", "nbr", "link", "mask"):
                    row[f"{k}{i}"] = ""
            self.units.dirty = True
            self.touch("magic")
        elif cmd == "weapon":
            rid = self.rid

            def put(wid, rid=rid):
                r = self.units.rows[rid]
                for i in range(1, 8):
                    if not r.get(f"wpn{i}") or r.get(f"wpn{i}") == "0":
                        r[f"wpn{i}"] = str(wid)
                        break
                else:
                    self.extras["unit"][rid].setdefault("weapon_overflow", []).append(wid)
                self.units.dirty = True
            self._defer("weapon", c, put)
            self.touch("stats")
        elif cmd == "armor":
            rid = self.rid

            def put(aid, rid=rid):
                r = self.units.rows[rid]
                for i in range(1, 5):
                    if not r.get(f"armor{i}") or r.get(f"armor{i}") == "0":
                        r[f"armor{i}"] = str(aid)
                        break
                self.units.dirty = True
            self._defer("armor", c, put)
            self.touch("stats")
        elif cmd == "gcost":
            self._set("basecost", c.n1 if c.n else 0)
            self.touch("cost")
        elif cmd in ("rcost", "rpcost", "reclimit", "holy", "slowrec", "noslowrec") and self._generic(c, "cost"):
            pass
        elif cmd == "gemprod" and len(c.n) >= 2 and 0 <= int(c.n1) <= 8:
            # `#gemprod <path> <number>`; vanilla's column reads "1W" (hellenika_test2 T1: Athenaia showed "4")
            letter = "FAWESDNGB"[int(c.n1)]
            prev = row.get("gemprod") or ""
            self._set("gemprod", (prev if self.rid in getattr(self, "_gemprod_seen", set()) else "") + f"{int(c.n2)}{letter}")
            self.__dict__.setdefault("_gemprod_seen", set()).add(self.rid)
            self.touch("stats")
        elif cmd == "magicskill":
            paths = self._paths(c.n1)
            for p in paths:
                self._set(p, c.n2 if c.n2 is not None else 0)
            self.touch("magic")
        elif cmd == "custommagic":
            mask, chance = int(c.n1 or 0), int(c.n2 or 100)
            levels = 1
            while chance > 100:
                chance -= 100
                levels += 1
            for i in range(1, 5):
                if not row.get(f"mask{i}"):
                    row.update({f"rand{i}": str(chance), f"nbr{i}": "1", f"link{i}": str(levels), f"mask{i}": str(mask)})
                    break
                if (row.get(f"mask{i}"), row.get(f"rand{i}"), row.get(f"link{i}")) == (str(mask), str(chance), str(levels)):
                    row[f"nbr{i}"] = str(int(row.get(f"nbr{i}") or 1) + 1)
                    break
            else:
                self.extras["unit"][self.rid].setdefault("custommagic_overflow", []).append([mask, c.n2])
            self.units.dirty = True
            self.touch("magic")
        elif cmd == "magicboost":
            # the vanilla columns (BaseU magicboostF..magicboostALL), so the CLI adds them like a vanilla unit's
            hdr = self.table("unit").header
            cols = UNIT_BOOST.get(int(c.n1)) if c.n1 is not None else None
            if not cols or any(col not in hdr for col in cols):     # BaseU has no Glamour or Blood boost column
                self.extras["unit"][self.rid].setdefault("magicboost", []).append([c.n1, c.n2])
            else:
                for col in cols:
                    self._set(col, int(c.n2 or 0))
            self.touch("magic")
        elif cmd == "command":
            # modding manual: "Increases leadership value by this amount" (Makedonian Captain: #okleader, #command 25)
            self._set("leader", int(row.get("leader") or 0) + int(c.n1 or 0))
            self.touch("stats")
        elif cmd in LEADER:
            col, v = LEADER[cmd]
            self._set(col, v)
            self.touch("stats")
        elif cmd == "itemslots":
            # modding manual "Item slot values": hands 2..256, bow 512, heads 8192.., body 65536, feet 131072,
            # misc 262144.., crown-only heads 16777216
            mask = int(c.n1 or 0)
            hand = sum(1 for i in range(1, 9) if mask & (1 << i))
            bow = 1 if mask & 512 else 0
            head = sum(1 for i in (13, 14, 15) if mask & (1 << i))
            body = 1 if mask & 65536 else 0
            foot = 1 if mask & 131072 else 0
            misc = sum(1 for i in range(18, 24) if mask & (1 << i))
            crown = 1 if mask & 16777216 else 0
            for col, v in (("hand", hand), ("bow", bow), ("head", head), ("body", body), ("foot", foot),
                           ("misc", misc), ("crownonly", crown)):
                if col in row:
                    row[col] = str(v)
            self.units.dirty = True
            self.touch("stats")
        elif cmd == "stealthy":
            self._set("stealthy", int(c.n1 or 0) + 40)
            self.touch("stats")
        elif cmd == "homerealm":
            v = int(c.n1 or 0)
            if v == 0:
                self.realms.drop(lambda r: r.get("monster_number") == str(self.rid))
                for i in (1, 2, 3):
                    row[f"realm{i}"] = ""
            else:
                self.realms.add(monster_number=self.rid, realm=v)
                for i in (1, 2, 3):
                    if not row.get(f"realm{i}"):
                        row[f"realm{i}"] = str(v)
                        break
            self.units.dirty = True
            self.touch("gods")
        elif cmd in ("pathcost", "startdom"):
            self._generic(c, "gods")
        elif cmd == "startitem":
            rid = self.rid

            def put(iid, rid=rid):
                self.units.rows[rid]["startitem"] = str(iid)
                self.units.dirty = True
            self._defer("item", c, put)
            self.touch("stats")
        elif cmd in ("montag", "montagweight"):
            self.extras["unit"][self.rid].setdefault(cmd, []).append(c.n1)
        elif cmd in ("summon1", "summon2", "summon3", "summon4", "summon5", "makemonsters1", "makemonsters2",
                     "makemonsters3", "makemonsters4", "makemonsters5", "domsummon", "domsummon2", "domsummon5",
                     "domsummon10", "domsummon20", "raredomsummon"):
            self._note(c, "stats")
        elif cmd in COSMETIC:
            return
        elif not self._generic(c):
            self._note(c, "stats")

    @staticmethod
    def _paths(n) -> str:
        n = int(n or 0)
        if 0 <= n < len(PATH_LETTERS):
            return PATH_LETTERS[n]
        return PATH_SETS.get(n, "")

    # ------------------------------------------------------------------ weapons, armour
    def _weapon_cmd(self, c: Cmd) -> None:
        row, cmd = self.row, c.cmd
        eff = self.weapon_effects.rows.get(int(row.get("effect_record_id") or 0))
        if cmd == "name":
            self._set("name", (c.s or "").strip())
            self.lookup["weapon"][(c.s or "").strip().lower()] = self.rid
        elif cmd == "copyweapon":
            src = self.ref_id("weapon", c)
            if src is None or src not in self.weapons.rows:
                raise ModError("copyweapon: weapon not found")
            keep_id, keep_rec = row["id"], row.get("effect_record_id")
            row.clear()
            row.update(self.weapons.rows[src])
            row["id"] = keep_id
            se = self.weapon_effects.rows.get(int(self.weapons.rows[src].get("effect_record_id") or 0))
            if se is not None:
                rec = int(keep_rec) if keep_rec and keep_rec != self.weapons.rows[src].get("effect_record_id") else \
                    self.weapon_effects.next_free(max(self.weapon_effects.rows) + 1)
                ne = self.weapon_effects.rows.get(rec) or self.weapon_effects.new(rec)
                ne.update({k: v for k, v in se.items() if k != "record_id"})
                ne["record_id"] = str(rec)
                row["effect_record_id"] = str(rec)
            self.weapons.dirty = True
            self.touch("stats")
        elif eff is not None and cmd in weapon_flag_bits():
            on, bit = weapon_flag_bits()[cmd]
            mask = int(eff.get("modifiers_mask") or 0)
            eff["modifiers_mask"] = str(mask | bit if on else mask & ~bit)
            self.weapon_effects.dirty = True
            self.touch("stats")
        elif cmd == "dmg" and eff is not None:
            eff["raw_argument"] = _s(c.n1 if c.n else 0)
            self.weapon_effects.dirty = True
            self.touch("stats")
        elif cmd == "secondaryeffect" or cmd == "secondaryeffectalways":
            col, rid = cmd, self.rid

            def put(wid, col=col, rid=rid):
                self.weapons.rows[rid][col] = str(wid)
                self.weapons.dirty = True
            self._defer("weapon", c, put)
            self.touch("stats")
        elif cmd in COSMETIC:
            return
        elif not self._generic(c):
            self._note(c, "stats")

    def _armor_cmd(self, c: Cmd) -> None:
        row, cmd = self.row, c.cmd
        if cmd == "name":
            self._set("name", (c.s or "").strip())
            self.lookup["armor"][(c.s or "").strip().lower()] = self.rid
        elif cmd == "copyarmor":
            src = self.ref_id("armor", c)
            if src is None or src not in self.armors.rows:
                raise ModError("copyarmor: armour not found")
            row.clear()
            row.update(self.armors.rows[src])
            row["id"] = str(self.rid)
            self.armor_prot.drop(lambda r: r.get("armor_number") == str(self.rid))
            for r in self.armor_prot.of(src):
                self.armor_prot.add(zone_number=r.get("zone_number"), protection=r.get("protection"), armor_number=self.rid)
            self.armors.dirty = True
        elif cmd == "prot":
            zones = self.armor_prot.of(self.rid)
            if zones:
                for z in zones:
                    z["protection"] = _s(c.n1)
                self.armor_prot.dirty = True
            else:
                t = int(row.get("type") or 5)
                for zone in {4: (5,), 5: (2, 3, 4), 6: (1,)}.get(t, (2, 3, 4)):
                    self.armor_prot.add(zone_number=zone, protection=_s(c.n1), armor_number=self.rid)
            self.touch("stats")
        elif cmd in COSMETIC:
            return
        elif not self._generic(c):
            self._note(c, "stats")

    # ------------------------------------------------------------------ items
    def _item_cmd(self, c: Cmd) -> None:
        row, cmd = self.row, c.cmd
        if cmd == "name":
            self._set("name", (c.s or "").strip())
            self.lookup["item"][(c.s or "").strip().lower()] = self.rid
            self.touch("text")
        elif cmd == "descr":
            self.descr["item"].setdefault(self.rid, {})["text"] = c.s or ""
            self.touch("text")
        elif cmd == "copyitem":
            src = self.ref_id("item", c)
            if src is None or src not in self.items.rows:
                raise ModError("copyitem: item not found")
            row.clear()
            row.update(self.items.rows[src])
            row["id"] = str(self.rid)
            if src in self.descr["item"]:
                self.descr["item"][self.rid] = dict(self.descr["item"][src])
            self.items.dirty = True
            self.touch("stats")
        elif cmd == "type":
            self._set("type", ITEM_TYPES.get(int(c.n1 or 0), _s(c.n1)))
            self.touch("stats")
        elif cmd in ("mainpath", "secondarypath"):
            n = int(c.n1) if c.n else -1
            self._set(cmd, PATH_LETTERS[n] if 0 <= n < len(PATH_LETTERS) else "")
            self.touch("forge")
        elif cmd in ("mainlevel", "secondarylevel", "constlevel", "itemcost1", "itemcost2", "nofind"):
            if not self._generic(c, "forge"):
                self._note(c, "forge")
        elif cmd in ("weapon", "armor"):
            col, rid, kind = cmd, self.rid, ("weapon" if cmd == "weapon" else "armor")

            def put(xid, col=col, rid=rid):
                self.items.rows[rid][col] = str(xid)
                self.items.dirty = True
            self._defer(kind, c, put)
            self.touch("stats")
        elif cmd == "magicboost" and c.n1 is not None and int(c.n1) in ITEM_BOOST:
            for col in ITEM_BOOST[int(c.n1)]:                 # BaseI path columns, as vanilla boosters
                self._set(col, int(row.get(col) or 0) + int(c.n2 or 0))
            self.touch("stats")
        elif cmd == "restricted" and c.n and int(c.n1) > 0:
            # BaseI restricted1-6 (vanilla's place for it): the CLI's nation filters read them
            for i in range(1, 7):
                if not row.get(f"restricted{i}") or row.get(f"restricted{i}") == "0":
                    self._set(f"restricted{i}", int(c.n1))
                    break
            else:
                self._note(c, "nations")
            self.touch("nations")
        elif cmd == "nationrebate" and c.n and int(c.n1) > 0:
            # BaseI nationrebate1/2 (vanilla's place): 20% off the forge price for that nation (modding manual)
            for i in (1, 2):
                if not row.get(f"nationrebate{i}") or row.get(f"nationrebate{i}") == "0":
                    self._set(f"nationrebate{i}", int(c.n1))
                    break
            else:
                self._note(c, "nations")
            self.touch("nations")
        elif cmd in ("spell", "autospell", "restricted", "nationrebate", "magicboost"):
            self._note(c, "stats")
        elif cmd in COSMETIC:
            return
        elif not self._generic(c):
            self._note(c, "stats")

    # ------------------------------------------------------------------ spells
    def _spell_eff(self) -> dict[str, str]:
        row = self.row
        rec = int(row.get("effect_record_id") or 0)
        e = self.spell_effects.rows.get(rec)
        if e is None or rec == 0:
            rec = self.spell_effects.next_free(max(self.spell_effects.rows) + 1)
            e = self.spell_effects.new(rec)
            e["object_type"] = "Spell"
            row["effect_record_id"] = str(rec)
            self.spells.dirty = True
        elif self.rid in self.spells.vanilla_ids and not getattr(self, "_own_eff", {}).get(self.rid):
            # a vanilla spell's effect record can be shared with others: give the spell its own copy
            new = self.spell_effects.next_free(max(self.spell_effects.rows) + 1)
            ne = self.spell_effects.new(new)
            ne.update({k: v for k, v in e.items() if k != "record_id"})
            ne["record_id"] = str(new)
            row["effect_record_id"] = str(new)
            self.spells.dirty = True
            self._own_eff = getattr(self, "_own_eff", {})
            self._own_eff[self.rid] = True
            e = ne
        self.spell_effects.dirty = True
        return e

    def _spell_cmd(self, c: Cmd) -> None:
        row, cmd = self.row, c.cmd
        if cmd == "name":
            self._set("name", (c.s or "").strip())
            self.lookup["spell"][(c.s or "").strip().lower()] = self.rid
            self.touch("text")
        elif cmd in ("descr", "details"):
            self.descr["spell"].setdefault(self.rid, {})["text" if cmd == "descr" else "details"] = c.s or ""
            self.touch("text")
        elif cmd == "copyspell":
            src = self.ref_id("spell", c)
            if src is None or src not in self.spells.rows:
                raise ModError("copyspell: spell not found")
            keep_rec = row.get("effect_record_id")
            row.clear()
            row.update(self.spells.rows[src])
            row["id"] = str(self.rid)
            se = self.spell_effects.rows.get(int(self.spells.rows[src].get("effect_record_id") or 0))
            rec = int(keep_rec) if keep_rec and self.rid not in self.spells.vanilla_ids else \
                self.spell_effects.next_free(max(self.spell_effects.rows) + 1)
            ne = self.spell_effects.rows.get(rec) or self.spell_effects.new(rec)
            if se is not None:
                ne.update({k: v for k, v in se.items() if k != "record_id"})
            ne["record_id"] = str(rec)
            row["effect_record_id"] = str(rec)
            self.spell_attrs.drop(lambda r: r.get("spell_number") == str(self.rid))
            for r in self.spell_attrs.of(src):
                self.spell_attrs.add(spell_number=self.rid, attribute=r.get("attribute"), raw_value=r.get("raw_value"))
            for k, v in (self.extras["spell"].get(src) or {}).items():
                self.extras["spell"][self.rid][k] = v
            if src in self.descr["spell"]:
                self.descr["spell"][self.rid] = dict(self.descr["spell"][src])
            self.spells.dirty = self.spell_effects.dirty = True
            self.touch("stats")
        elif cmd == "clear":
            for k in list(row):
                if k not in ("id", "name", "effect_record_id"):
                    row[k] = ""
            self.spell_attrs.drop(lambda r: r.get("spell_number") == str(self.rid))
            self.spells.dirty = True
            self.touch("stats")
        elif cmd == "path":
            idx = int(c.n1 or 0)
            col = "path1" if idx == 0 else "path2"
            self._set(col, int(c.n2) if c.n2 is not None else -1)
            self.touch("stats")
        elif cmd == "pathlevel":
            idx = int(c.n1 or 0)
            self._set("pathlevel1" if idx == 0 else "pathlevel2", c.n2 if c.n2 is not None else 0)
            self.touch("stats")
        elif cmd == "fatiguecost":
            v = int(c.n1 or 0)
            self._set("gemcost", v // 100)
            self._set("fatiguecost", v % 100 if v >= 100 else v)
            self.touch("stats")
        elif cmd == "effect":
            v = int(c.n1 or 0)
            e = self._spell_eff()
            if v > 10000:
                e["effect_number"], e["ritual"] = str(v - 10000), "1"
            elif v > 1000:
                e["effect_number"], e["duration"] = str(v % 1000), str(v // 1000)
            else:
                e["effect_number"], e["ritual"] = str(v), "0"
            self.touch("stats")
        elif cmd == "damage":
            self._set("damage", c.n1 if c.n else 0)
            self._spell_eff()["raw_argument"] = _s(c.n1 if c.n else 0)
            self.touch("stats")
        elif cmd == "damagemon":
            rid = self.rid

            def put(uid, rid=rid):
                self.spells.rows[rid]["damage"] = str(uid)
                self.spells.dirty = True
            self._defer("unit", c, put)
            self.touch("stats")
        elif cmd == "nreff":
            self._set("effects_count", c.n1 if c.n else 1)
            self.touch("stats")
        elif cmd == "spec":
            self._spell_eff()["modifiers_mask"] = _s(c.n1 if c.n else 0)
            self.touch("stats")
        elif cmd == "range":
            v = int(c.n1 or 0)
            e = self._spell_eff()
            e["range_base"] = str(v % 1000)
            e["range_per_level"] = str(round(v / 1000)) if v > 999 else "0"
            self.touch("stats")
        elif cmd == "aoe":
            v = int(c.n1 or 0)
            e = self._spell_eff()
            e["area_base"] = str(v % 1000)
            e["area_per_level"] = str(round(v / 1000)) if v > 999 else "0"
            e["area_battlefield_pct"] = ""
            self.touch("stats")
        elif cmd == "nextspell":
            rid = self.rid

            def put(sid, rid=rid):
                self.spells.rows[rid]["next_spell"] = str(sid)
                self.spells.dirty = True
            self._defer("spell", c, put)
            self.touch("stats")
        elif cmd == "farsumcom":
            rid = self.rid

            def put(uid, rid=rid):
                self.extras["spell"][rid]["farsumcom"] = uid       # the commander that arrives (World Shard 2985)
            self._defer("unit", c, put)
            self.touch("stats")
        elif cmd == "restricted":
            rid = self.rid

            def put(nid, rid=rid):
                self.spell_attrs.add(spell_number=rid, attribute=278, raw_value=nid)
            if c.n:
                put(int(c.n[0]))
            self.touch("nations")
        elif cmd in SPELL_ATTR:
            # casting conditions go where the vanilla data keeps them (attributes_by_spell, inspector numbering), so
            # the CLI's ritual checks read the mod's range, terrain, site and caster limits like vanilla ones
            attr, rid = SPELL_ATTR[cmd], self.rid
            if cmd not in ("onlymnr", "notmnr"):
                self.spell_attrs.drop(lambda r: r.get("spell_number") == str(rid) and r.get("attribute") == str(attr))
            if cmd in ("onlyatsite", "onlysitedst"):
                self._defer("site", c, lambda sid, attr=attr, rid=rid: self.spell_attrs.add(
                    spell_number=rid, attribute=attr, raw_value=sid))
            elif cmd in ("onlymnr", "notmnr"):
                self._defer("unit", c, lambda uid, attr=attr, rid=rid: self.spell_attrs.add(
                    spell_number=rid, attribute=attr, raw_value=uid))
            elif cmd == "reqspellsinger":
                self.spell_attrs.add(spell_number=rid, attribute=attr, raw_value=616)
            else:
                self.spell_attrs.add(spell_number=rid, attribute=attr, raw_value=_s(c.n1 if c.n else 1))
            self.touch("stats")
        elif cmd in ("school", "researchlevel", "precision"):
            self._generic(c)
        elif cmd in COSMETIC:
            return
        else:
            self._note(c, "stats")

    # ------------------------------------------------------------------ sites
    def _site_cmd(self, c: Cmd) -> None:
        row, cmd = self.row, c.cmd
        if cmd == "name":
            self._set("name", (c.s or "").strip())
            self.lookup["site"][(c.s or "").strip().lower()] = self.rid
        elif cmd == "clear":
            for k in list(row):
                if k not in ("id", "name"):
                    row[k] = ""
            self._unit_defaults(row)
            self.sites.dirty = True
            self.touch("stats")
        elif cmd == "path":
            self._set("path", SITE_PATH_NAMES.get(int(c.n1 or 0), ""))
            self.touch("stats")
        elif cmd == "gems":
            p = int(c.n1 or 0)
            if 0 <= p < 9:
                self._set(PATH_LETTERS[p], c.n2 if c.n2 is not None else 1)
            self.touch("stats")
        elif cmd in ("homemon", "homecom", "mon", "com"):
            prefix = {"homemon": "hmon", "homecom": "hcom", "mon": "mon", "com": "com"}[cmd]
            rid = self.rid

            def put(uid, prefix=prefix, rid=rid):
                r = self.sites.rows[rid]
                for i in range(1, 6):
                    if not r.get(f"{prefix}{i}"):
                        r[f"{prefix}{i}"] = str(uid)
                        break
                self.sites.dirty = True
            self._defer("unit", c, put)
            self.touch("recruits")
        elif cmd in ("natmon", "natcom"):
            col, rid = cmd, self.rid

            def put(uid, col=col, rid=rid):
                self.sites.rows[rid][col] = str(uid)
                self.sites.dirty = True
            self._defer("unit", c, put)
            self.touch("recruits")
        elif cmd in ("rarity", "level", "gold", "res", "loc"):
            self._generic(c)
        elif cmd in COSMETIC:
            return
        elif not self._generic(c):
            self._note(c, "stats")

    # ------------------------------------------------------------------ nations
    def _nation_cmd(self, c: Cmd) -> None:
        row, cmd, nid = self.row, c.cmd, self.rid
        if cmd in ("name", "epithet"):
            self._set(cmd, (c.s or "").strip())
            if cmd == "name":
                self.lookup["nation"][(c.s or "").strip().lower()] = nid
            self.touch("identity")
        elif cmd in ("descr", "summary", "brief"):
            self.descr["nation"].setdefault(nid, {})[cmd] = c.s or ""
            self.touch("identity")
        elif cmd == "era":
            self._set("era", int(c.n1 or 0))
            self.touch("era")
        elif cmd == "clearrec":
            for n in ("fort_leader_types_by_nation", "fort_troop_types_by_nation", "nonfort_leader_types_by_nation",
                      "nonfort_troop_types_by_nation", "coast_leader_types_by_nation", "coast_troop_types_by_nation"):
                self.by_nation[n].drop(lambda r: r.get("nation_number") == str(nid))
            recruit_attrs = set(NATION_RECRUIT_ATTR.values()) - {139, 140, 141, 142, 143, 144, 145, 146, 149}
            self.nation_attrs.drop(lambda r: r.get("nation_number") == str(nid) and _int(r.get("attribute")) in recruit_attrs)
            self.nation_recruits[nid] = [e for e in self.nation_recruits[nid] if e["cmd"].startswith(("hero", "multihero"))]
            self.nation_recruits[nid].append({"cmd": "clearrec"})
            self.touch("recruits")
        elif cmd in ("addrecunit", "addreccom", "addforeignunit", "addforeigncom"):
            table = {"addrecunit": "fort_troop_types_by_nation", "addreccom": "fort_leader_types_by_nation",
                     "addforeignunit": "nonfort_troop_types_by_nation",
                     "addforeigncom": "nonfort_leader_types_by_nation"}[cmd]

            def put(uid, table=table, nid=nid, cmd=cmd):
                self.by_nation[table].add(monster_number=uid, nation_number=nid)
                self.nation_recruits[nid].append({"cmd": cmd, "unit": uid})
            self._defer("unit", c, put)
            self.touch("recruits")
        elif cmd in NATION_RECRUIT_ATTR:
            attr = NATION_RECRUIT_ATTR[cmd]

            def put(uid, attr=attr, nid=nid, cmd=cmd):
                if cmd.startswith(("hero", "multihero")):
                    self.nation_attrs.drop(lambda r: r.get("nation_number") == str(nid) and r.get("attribute") == str(attr))
                    if uid < 0:
                        return
                self.nation_attrs.add(nation_number=nid, attribute=attr, raw_value=uid)
                self.nation_recruits[nid].append({"cmd": cmd, "unit": uid})
            self._defer("unit", c, put)
            self.touch("heroes" if cmd.startswith(("hero", "multihero")) else "recruits")
        elif cmd == "landrec":
            self._defer("unit", c, lambda uid, nid=nid: self.nation_recruits[nid].append({"cmd": "landrec", "unit": uid}))
            self.touch("recruits")
            self.report.unhandled["nation:landrec"] += 1
        elif cmd in NATION_NUM_ATTR:
            attr = NATION_NUM_ATTR[cmd]
            self.nation_attrs.drop(lambda r: r.get("nation_number") == str(nid) and r.get("attribute") == str(attr))
            self.nation_attrs.add(nation_number=nid, attribute=attr, raw_value=_s(c.n1 if c.n else 0))
            self.touch("buildings" if cmd != "merccost" else "economy")
        elif cmd == "startsite":
            def put(sid, nid=nid):
                self.nation_attrs.add(nation_number=nid, attribute=52, raw_value=sid)
            self._defer("site", c, put)
            self.touch("sites")
        elif cmd == "clearsites":
            self.nation_attrs.drop(lambda r: r.get("nation_number") == str(nid) and r.get("attribute") in ("52", "100", "25"))
            self.touch("sites")
        elif cmd == "homerealm":
            self.nation_attrs.add(nation_number=nid, attribute=289, raw_value=_s(c.n1 or 0))
            self.touch("gods")
        elif cmd in ("addgod", "delgod"):
            table = "pretender_types_by_nation" if cmd == "addgod" else "unpretender_types_by_nation"
            other = "unpretender_types_by_nation" if cmd == "addgod" else "pretender_types_by_nation"

            def put(uid, table=table, other=other, nid=nid):
                self.by_nation[other].drop(lambda r: r.get("nation_number") == str(nid) and r.get("monster_number") == str(uid))
                self.by_nation[table].add(monster_number=uid, nation_number=nid)
            self._defer("unit", c, put)
            self.touch("gods")
        elif cmd == "cleargods":
            self.by_nation["pretender_types_by_nation"].drop(lambda r: r.get("nation_number") == str(nid))
            self.nation_attrs.drop(lambda r: r.get("nation_number") == str(nid) and r.get("attribute") == "289")
            self.nation_rules[nid]["cleargods"] = True
            self.touch("gods")
        elif cmd in ("cheapgod20", "cheapgod40"):
            attr = 314 if cmd == "cheapgod20" else 315

            def put(uid, attr=attr, nid=nid):
                self.nation_attrs.add(nation_number=nid, attribute=attr, raw_value=uid)
            self._defer("unit", c, put)
            self.touch("gods")
        elif cmd in NATION_SCALE:
            self.nation_rules[nid].setdefault("scale_more", {})[NATION_SCALE[cmd]] = int(c.n1 or 0)
            self.touch("scales")
        elif cmd == "idealcold":
            self.nation_rules[nid]["idealcold"] = int(c.n1 or 0)
            self.touch("scales")
        elif cmd in NATION_BLESS_BONUS:
            self.nation_rules[nid].setdefault("bless_bonus", {})[NATION_BLESS_BONUS[cmd]] = int(c.n1 or 0)
            self.touch("bless")
        elif cmd == "disbless":
            self.nation_rules[nid]["disbless"] = True
            self.touch("bless")
        elif cmd in NATION_PD:
            self.extras["nation"][nid].setdefault("pd", []).append([cmd, c.s if c.s is not None else c.n1])
            self.touch("pd")
        elif cmd in COSMETIC:
            return
        else:
            self._note(c, "other")

    # ------------------------------------------------------------------ blesses
    def _bless_id(self, c: Cmd) -> int | None:
        if c.n:
            return int(c.n[0]) if int(c.n[0]) in self.bless.rows else None
        return self.lookup["bless"].get((c.s or "").strip().lower())

    def _bless_cmd(self, c: Cmd) -> None:
        row, cmd = self.row, c.cmd
        if cmd in ("path0", "path1"):
            n = int(c.n1) if c.n else -1
            self._set(cmd, PATH_LETTERS[n] if 0 <= n < len(PATH_LETTERS) else "")
            if n < 0:
                self._set("level" + cmd[-1], "")
        elif cmd in ("cost0", "cost1"):
            self._set("level" + cmd[-1], c.n1 if c.n else 0)
        else:
            self._note(c)
            return
        row["cost"] = str(sum(_int(row.get(k)) for k in ("level0", "level1")))
        self.touch("bless")


def _int(v) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0
