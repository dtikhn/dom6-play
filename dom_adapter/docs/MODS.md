# Modded games (plan 20)

This page is for games that run with mods. It is not part of MANUAL.md on purpose: vanilla seats get MANUAL.md in
their prompt and must see exactly what they saw before mod support existed. dom_agent adds this page only to seats of
a modded game.

## What changes for you

- **Game data comes from the mods.** When the turn file lists mods, every `dom` command reads units, spells, items,
  sites, nations, blesses and pretender bodies from those mods (compiled once into a cached data set). `dom show
  summary` has `data_set` with the mod list. Names, costs, recruit lists, summons, research and castable lists are
  the mod's.
- **Without a turn file** (`dom static`, `dom pretender` before a game exists) say which mods to use:
  `dom --mods Hellenika_v3_00.dm static unit 11502`, or set `DOM_MODS` once.
- **If the mod files are missing** on this machine, commands still work on vanilla data and every output carries
  `MOD_DATA_UNAVAILABLE`. Treat names and numbers as wrong then. `DOM_MODS_STRICT=1` makes this an error instead.
- **`dom static <kind> <id>` on a modded entry** adds `mod`: which mod made or changed it (`new` = the mod made it),
  `abilities`: mod-only abilities with the modding manual's meaning (`addupkeep`, `monpresentrec`, `statstorm` ...;
  the CLI uses some of them, e.g. upkeep and the recruit warning, but does not model the rest), and `not_decoded`:
  mod commands the CLI cannot explain yet, as the mod wrote them. Units show the mod's own description. A god-list
  entry called "<Nation> Pretender Information" is the mod's notes, not a unit (`mod_note` says so).
- **Units the mod makes from scratch** start from the game's defaults (hp, strength, attack, defence, precision and
  magic resistance 10, size 3, leadership 50: read from the game screen, plan 21) and the mod's own values on top;
  `#command N` adds N leadership; a unit's `#magicboost` shows in `show commander` as `magic_boosted` and counts for
  casting, forging, site searches and research.
- **Mod research abilities** count in `show research`: Fixed Research (a researcher without magic: Karanaac's Cairn
  and Dolmen: fixed + 1 per step of Magic + magicstudy per step), an Inspiring Researcher's bonus to the other mages
  and fixed researchers in its province, and Magically Attuned Researcher (`magicstudy`: more research per step of
  Magic, measured on the Cairn and the Wise Figure).
- **The mod's nation rules** count: `#noreqtemple` / `#noreqlab` units (Karanaac's Dolmen) are recruited without a
  temple or lab; a spell's `#notfornation` keeps it out of that nation's research, summon and spell lists; an item's
  `#nationrebate` takes 20% off its forge price for that nation; `#labcost`, `#templecost`, the terrain variants
  (`#forestlabcost` ...) and `#fortcost` (a percentage on every fort) price `show buildable` and the build orders
  (Karanaac's lab 1200, U's forts -50%). A nation the mod gives no price keeps the game's default 600.
- **`dom static nation <id>`** shows the mod's `start_army`, `province_defence` (which units each defence slot puts in
  the field, `per_10_defence`; a negative id in the mod is a `#montag` group, listed with its units) and the start
  terrain the nation prefers or avoids.
- **Hidden machinery is left out.** Mods run scripted events through invisible helper monsters and spells nobody can
  research. Searches, pretender lists and summon lists leave them out; `static` on one of them says `internal`.
- **Rules the manual states for vanilla nations** (where a unit is recruited, scale limits, bless bonus) are used only
  for nations and units the mods did not change; otherwise the data the mod gave is used, or the CLI says it does
  not know.

## What is known about mods on the host (RE_LOG E71)

- A spell the mod adds without a number gets 1500, 1501, ... in load order (measured; the modding manual's "2000+"
  is wrong). Cast orders and battle scripts use these numbers.
- Mod nations' files are `modnat_<id>.trn` / `.2h` (host-confirmed for Hellenika's Nabatem, `modnat_225`); vanilla
  nations a mod keeps or moves to another era keep their names (`early_arcoscephale`).
- A new game with mods: `dom game new <game> --mod Hellenika_v3_00.dm --era 1 --pretender ... --ai ...`; a pretender
  for it: `dom --mods Hellenika_v3_00.dm pretender build ...`.

## Hellenika

Workshop item 3845043202, `Hellenika_v3_00.dm`: Early Ages only, 14 new nations (170, 180, 181, 220-231), 31
reworked vanilla nations, 19 MA/LA nations moved to EA, most other nations removed. The mod's changelist (public
Google doc, linked from the Steam page) describes each nation; seats get their nation's section.
