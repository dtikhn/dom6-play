# dom_adapter manual

A command-line interface to Dominions 6 (version 6.40 / file version 641; mods: adapter plan 20).
It reads the turn file the game gives you (`<nation>.trn`), lets you record
orders, and writes them into the order file the game reads back
(`<nation>.2h`). Nothing is read from memory or the screen.

## Setup

```
.venv\Scripts\python.exe -m pip install -e .
set DOM6_SAVE=C:\Users\<you>\AppData\Roaming\Dominions6\savedgames   (default when unset)
dom --pretty show --game <game> summary
```

Every command takes either `--trn <file>` or `--game <name> [--nation-file <stem>]`.
Output is a JSON envelope on stdout:

```
{"ok": true, "schema_version": 1, "command": "...", "data": ..., "warnings": [...], "game": {...}}
{"ok": false, "schema_version": 1, "error": {"code": "...", "message": "...", "hint": "..."}, "exit_code": n}
```

`--pretty` (before the subcommand) prints tables instead; warnings then go to stderr.
Exit codes: 0 ok, 2 usage, 3 validation, 4 file/format, 5 the game rejected the file.
Each warning is a finding `{code, message, hint, severity, evidence, rule, data?}`
(see "How an order is checked"); an error from `order`, `orders apply` or
`write` carries every finding of the failed order(s) under `error.details`.
The `game` block is complete in `show summary` and `show brief` (name, turn,
`date`, nation, era, map, mods, version) and `{turn, nation}` elsewhere.
A warning is not an error. Its `evidence` says how sure the CLI is that the
game behaves that way: `confirmed` (seen in the GUI or the host) or
`hypothesis` (manual, data tables, one observation: the host decides). A
warning from a rule the game is known to enforce (`NOT_ADJACENT` on a move:
the CLI's map may lack a link) usually means the order will fail. Fields
named `_unconfirmed`, and values marked `~` in `show brief`, are read from
parts of the file whose meaning is a hypothesis: treat them as hints.

## The turn loop

1. The game (or the server) gives you `<nation>.trn`. The order file
   `<nation>.2h` from the previous turn is stale: run `dom init` to build a
   fresh one from the turn file (byte-identical to what opening the turn in
   the GUI writes), or open the turn in the GUI once. `dom write --init` does
   the same on the way. `dom init` refuses to replace a fresh file unless
   `--force`; `--end-turn` writes it already ended (a nation that passes).
2. `dom show brief --text` (or `dom --pretty show brief` at a console) for the
   turn at a glance (about 2k tokens), then `dom show ...` to drill down.
3. `dom order ...` records orders in `<nation>.orders.json` next to the turn
   file. Each order is validated when recorded, and written in memory on top
   of the pending ones: an order the file cannot take (a sixth squad, an empty
   slot) is refused then, not at `dom write`. One strategic order per
   commander: a new one replaces the old.
4. `dom write` rebuilds the `.2h` from this turn's pristine copy
   (`<nation>.2h.orig`, taken the first time you write) by applying the whole
   ledger, then recomputes the checksum; the previous file is kept in
   `.2h.bak`. Writing several times in one turn therefore applies each order
   once, and `dom orders remove` really undoes. `--game-verify` additionally
   runs the game's own `--verify` on the result. The reply sums the write up:
   orders by kind, gold and gems before and after, and each warning once with
   the orders that raised it; `--patches` lists every field changed instead.
   `--dry-run` writes nothing. `--rebase` adopts the current `.2h` as the new base (after you changed
   things in the GUI, for example) and clears the ledger. With the environment variable `DOM_HARNESS` set (an
   agent harness that refuses `--rebase`) the help does not list it.
5. Press End Turn in the GUI, or record `dom order end_turn` and let the host
   pick the file up.

## Game rules the data does not show

- A move can name any province. Next door, the army is there next month. Further
  off, `order move <cnr> <province>` sends it one province on the way now and
  the game marches it on by itself every month until it arrives (RE_LOG E40).
  How far an army gets in a month is its map move against the terrain: heavy
  infantry one province, a lone commander or cavalry often two (manual 6.1).
  Armies move with their commander. Units without a commander stay as garrison.
- A map can have several planes: the surface, The Realm Beneath (caves) and
  more on some maps. Cave entrances link a province on one plane to one on
  another, and a move crosses one like any border, in one hop (host-confirmed,
  RE_LOG E26). `show connections` lists them; `show province <id>` gives
  the province's `plane` and its `connections`, and its `neighbours`
  include them. Most of a random map's cave plane is cave wall: unnamed
  provinces behind impassable borders.
- You see a province only while one of your units stands in it or next to it
  (or a scout or spell watches it). A province you saw before and do not see
  now reads `visible: false`: its owner, population, defence, fort and scales
  are unknown (`null`, `?` in tables), not zero, and it is not an empty
  independent province. `last_known_owner` is the last conquest its event log
  names; since game 6.38 the turn file keeps no event log for a province out
  of sight, so the brief takes it from the previous turn's file instead (the
  owner when you last saw it) and otherwise it is unknown. The brief and
  `show thrones` say "not visible now".
- Since game 6.38 the turn file holds nothing of other nations' score graphs
  (their provinces, forts, income are 0), nor their site searches or found
  sites. Read rivals from what you see: provinces, armies, scout reports.
- A province defence number is not a head count. `show province <id>` gives
  `defence_lineup`: the defenders that PD puts in the field (the nation's
  units in a fort province, the local population's troops elsewhere, more of
  both from PD 20), and the brief's Frontier prints "PD 20 (~49 defenders)".
- A fort's walls lose each month the besiegers' strength minus the repair
  strength of the troops inside (strength squared per unit; mindless units
  repair at one eighth). When a rival army stands next to one of your forts
  the brief's Attention estimates how many months the walls last against it.
  A storm that is lost kills everything inside. With last turn's file the
  brief's siege lines also say how far the walls fell since last turn and
  about how many months are left at that rate.
- Some borders are special (`show province <id>` lists them under `borders`).
  A river can be crossed only while it is frozen: Cold +1 or more in the
  provinces on both sides. A mountain pass is open only with Heat +1 or more
  on both sides. An impassable border is never crossed. An army whose
  commander and every unit can fly, float, swim or breathe water crosses
  rivers anyway; flying, floating or mountain-survival armies cross passes.
  A rider on a flying mount flies (Pegasus Riders, Wind Lords, Gryphon
  Riders): its unit page may not say Flying, its mount's does.
- Temperature this turn = the province's stored scale (the Heat or Cold entry of
  `show province`'s `scales`) plus the season. The game
  starts in Spring (the middle month of spring); turn N is carried out in
  month N mod 12 counted from Early Spring, so turns 1-2 are spring, 3-5
  summer, 6-8 fall, 9-11 winter, 12 Early Spring again (`show summary`
  `game.date`). Winter adds one step of cold, summer one of heat; caves and
  other planes have no seasons. The stored scale leaves the season out. The
  CLI applies all of this, so a crossing is open or blocked for this turn,
  never "depends on the season"; the message says when it thaws or freezes
  next month.
- Recruitment is a province action, not a commander order: you can queue
  units and commanders in any province you own at any time, with no
  commander present, as long as the province's unrest is below 100 and, in a
  fort, the fort is not under siege. Where a unit can be recruited (forts
  only, provinces without a fort, the capital only, a terrain) is the
  nation's own rule: `show recruitable <province>` lists what that province
  can recruit, with prices, commander points (`rec_points`) and, for a
  commander, the months until it arrives (`months`). The queue is per
  province and persists; units are bought when the turn is hosted, as gold
  and the province's resources allow: troops beyond the month's resources
  stay queued for the next month (`RECRUIT_RESOURCES`, E73: a month's budget is about 1.5 x the province's figure with a fort, half of it without one, less with unrest; the province's recruitment points, from its population, can hold the queue too). A recruit this turn must fit the gold
  left after your earlier orders (buildings, gifts, other recruits): the game
  refuses the rest, so the CLI does too (`NOT_ENOUGH_GOLD`). Commander
  prices are estimates; the host charges its own.
- Commander points (RE_LOG E27): a commander costs its Rec in points (most
  1, mages 2, slow-to-recruit mages 4). A province gives 1 a month plus its
  fort's bonus (Palisades +0, Fortress and Castle +1, Citadel +2) and stores
  what is left while a commander waits. There is no separate "queue" order:
  a commander the points cannot pay yet simply stays in the province's queue
  (you see it there next turn, `commander_points.stored` grows) and arrives
  when stored plus monthly points cover it; leave it queued, since removing
  it loses the stored points. Several commanders can arrive in one month,
  but of the commanders queued in the same turn only the first arrives that
  month; the others follow the month after at the earliest, and points carry
  over only from a month in which nobody arrived (E73: `months` counts this).
  A commander that disappears from the queue
  without arriving was dropped by the host (`illegal com` in the host
  report): the host drops a mage the points cannot pay this month when the
  province has no laboratory. **CLI policy:** `order recruit` refuses a mage
  where there is no laboratory (`RECRUIT_MAGE_NEEDS_LAB`) and a sacred unit,
  every priest included, where there is no temple
  (`RECRUIT_SACRED_NEEDS_TEMPLE`). These two are this CLI's own rules; they
  block whatever the game would allow.
- Independents: every province you own except the capital, with or without a fort, can also recruit the
  independent troops and commanders of its population type (the turn file's `population_type`; the GUI does
  not show it). `dom show recruitable <province>` lists them with their unit ids: the list is the game's own
  table for all 82 types, checked on the host for 24 of them (E33). Units of the same name have different
  ids in different population types, so take the id from that list; anything else is thrown out of the
  queue (`RECRUIT_NOT_HERE`). Independent mages and priests follow the CLI's laboratory and temple policy.
  A magic site's recruits are listed the same way. A province's queue holds 10 commanders and 200 troops
  (`RECRUIT_QUEUE_FULL`).
- Afflictions (wounds, disease, feeblemindedness ...) stay with a unit until
  healed. `show commanders` flags them, `show commander` says what each does,
  `show units` counts afflicted and diseased units per group. A feebleminded
  mage has no magic: the host rejects its research (`RESEARCH_FEEBLEMINDED`)
  and its rituals, forging and searches fail. Disease takes hit points every
  month; starving costs morale and leads to disease.
- Leadership: a commander leads as many units as its leadership; magic
  beings need magic leadership and undead or demons undead leadership, which
  mostly come with magic paths (magic +10 per level, +20 astral; undead +50
  per death level). `show commander` gives all three with what is used;
  `order transfer` refuses magic beings to a commander without magic
  leadership (the host leaves them unled).
- Research: all research of a turn goes to the first entry of the queue; the
  levels 1-9 cost 50, 100, 200, 400, 700, 1300, 2400, 4400, 8100 points (the
  game's table, RE_LOG E81) and the overflow goes to the next queued entry. A
  mage brings 5 + 2 x its non-holy path levels, +1 per Magic scale step of its
  province (-1 per Drain). `show research` gives progress, cost and turns per
  school.
- **Level 9 is researched one spell at a time** (legendary spells; every school
  but Construction, the game's default setting). A school stops at 8; each
  level 9 spell is queued by its spell id (`order research_queue 757 748`),
  costs 8100 points and leaves the school at 8. A school NAME at 8 pays the
  8100 points and learns nothing (the game says "Evocation has been researched
  to level 8"): `RESEARCH_LEVEL9_SCHOOL`. A spell entry needs its school at 8
  when its turn comes (`evocation 757` is fine at Evocation 7), else the game
  drops it (`RESEARCH_SPELL_TOO_EARLY`). `show research` lists the level 9
  spells of every school at 8 with their ids (host-confirmed, E81).
- Forging needs the item's Construction level: Dom6 has tiers 1, 3, 5, 7 and
  9 (`static item` → `construction_level`).
- Commanders are what you give orders to: move, research, build, preach,
  search, cast, forge. Research needs a laboratory in the commander's
  province and a mage. Temples, labs and forts cost gold the moment they are
  ordered and need the commander to stay on the spot for the turn; a temple
  needs a priest, a lab a mage, and a fort is built tier by tier
  (`show buildable <cnr>` gives this nation's prices and the next fort).
- Rituals and forging need a laboratory in the commander's province, and the
  gems come from the lab pool. A ritual's listed gem cost is the minimum;
  rituals with a limited duration take extra gems (`--gems`), one per extra
  month. A global enchantment is a ritual without a target (`show spells
  --kind enchantment --ritual`): it stays until dispelled or its caster dies,
  only a few can be up at once (usually 5), and every gem above the minimum
  makes it harder to remove (+1 each against Dispel and against a rival's
  cast, +5 for each caster level above the requirement; a ritual takes at
  most 100 gems per path level). `show enchantments` lists those in effect,
  every nation's (the turn file is the only notice of a rival's cast, E51),
  and `show brief` gives one line each;
  casting one that is already up only contests it (`GLOBAL_ALREADY_UP`;
  over our own it just spends the gems again, E51). Rituals that target a province have a range in provinces (`static
  spell <id>` shows `range`); a target beyond it fails. Rituals a commander
  can cast where it stands, with gems and reach: `show castable <cnr>`. Gems
  and items pass between commanders only in the same province
  (`order give_gems`, `order give_item`).
- A site search (`order search_sites <cnr>`, in the commander's province)
  finds the sites of each magic path up to the searcher's level, path boosters
  from items included; a site-revealing spell sets the path(s) it reveals to
  9, the maximum. `show province <id>` → `searched` (and `searched F1E2` per
  own province in the brief) shows the levels your nation has already
  searched: a commander whose paths are all at or below them finds nothing
  new (`SEARCH_NOTHING_NEW`).
- Blesses. Sacred units (and only they) can be blessed: a priest casts
  Blessing (holy 1, a few units) or Divine Blessing (holy 3, the whole
  field) in battle, so script it. A blessed unit gets +1 morale and every
  bless effect its nation's pretender was designed with (`show bless`).
  Effects marked `passive` work all the time without a blessing. Effects
  marked `incarnate` (every effect of 5 bless points or more) work only
  while the pretender is awake and alive: a dormant, imprisoned or dead god
  switches them off, the smaller effects stay. A god's death does not change
  which effects the nation has. `show bless --nation N` shows an enemy's
  bless once your two nations have fought or signed a pact (the turn file then
  has a relation entry for the pair; this matched the game's bless screen on
  three readings): read it before fighting its sacreds.
- Reanimation needs the dead. `show province <id>` and the `corpses` column of
  `show provinces` give the corpse number of a province as the game
  shows it, and like the game only where one of your commanders with death
  magic or an undead priest stands (empty elsewhere: send one to look); it shrinks by about a fifth a month, and battles and a dominion
  that kills population add to it. Put reanimating priests where the corpses are.
- Only one prophet at a time, and never the pretender (`order become_prophet`).
- A commander with a negative location is not in any province: dead (hit
  points 0 or less) or a dormant or imprisoned pretender that has not
  arrived. The game drops every order given to it, and the CLI refuses them
  (`COMMANDER_NOT_ON_MAP`, which says which). A dead pretender comes back
  through priests on `call_god` (about 50 priest levels in all).
- A throne is claimed (`claim_throne`) by the pretender, the prophet or a
  level-3 priest standing in your province that holds it
  (`show province` → `throne_level`). Where the province has a fort, you must
  hold the fort: with only the field around an enemy fort the CLI refuses the
  claim (`CLAIM_FORT_ENEMY_HELD`: the game refuses a pretender's claim there and
  mishandles a priest's, wiping the holder's claim, RE_LOG E84), and the
  fort holder's claim stands until the fort falls.
- The host, not the CLI, is the final judge: an order the CLI accepted can
  still be dropped by the game if the state changed (`dom game host` lists
  what it dropped under `rejected_orders` and `illegal_recruits`).

## Reading: `dom show`

| command | what you get |
|---|---|
| `brief [--text] [--prev PREV.trn] [--max-frontier N] [--max-news N]` | the turn at a glance (the header gives the month), read with the pending orders applied; `--text` puts the rendered text (a third of the JSON's size) in `data.text`. A section that cannot be built says `unavailable` (and a `BRIEF_SECTION_FAILED` warning names it); the others stay. **Economy**: gold, last turn's income and gem income (your own score-graph row, RE_LOG E24), upkeep (units plus queued recruits), net, gems by path and from sites, province trend. **Nations**: human or AI, in the game, pact, proposals received, what you queued. **Own provinces**: fort, temple, lab, pop, unrest, PD, queue, commander points a month and stored, when each queued commander arrives; what each fort recruits (commanders with Rec and gold everywhere, troops in full at the capital and as differences elsewhere, capital-only units marked). **Commanders** by province: order and target (with this turn's border verdicts for moves), paths (`(+E1 items)` for carried boosters), afflictions, items, gems, army as `N x type` with afflicted and diseased counts, units outside any squad. **Research**: level and progress/cost per school, queue, points a turn, when the next levels come. **Frontier**, threats first: owner, fort holder and walls, scout report (about N, its uncertainty, at least the main types' exact count), the biggest rival army one move away (`next door`), foreign units seen, this turn's battle with the armies' sizes, border verdict from each own neighbour. **News** and **Attention** (dead commanders, a dead pretender to call back, commanders off the map, afflicted commanders and what that blocks, diseased or starving armies, units their commander cannot lead, a mage queued where the host would drop it, forts that can be upgraded and what the next tier gives, own provinces never searched, mages on defend, empty research queue, units outside squads, gold above two turns of net income, blocked moves, besieged forts with their walls, enemy forts we besiege whose walls are down, own mercenary companies in their last month, with the half-price `order merc` that renews them). `~` marks values from hypothesis fields. `--prev` adds provinces gained and lost and commanders new and gone since that file's turn |
| `summary` | game, turn, `date` (month, season, year: turn N is carried out in month N mod 12 from Early Spring, so turn 1 is Spring), nation, counts, nations, and how many messages, battles and scout reports this turn brought. The `game` block of every reply is this full one only for `summary` and `brief`; elsewhere it is `{turn, nation}` |
| `provinces [--owned] [--owner N] [--plane I] [--ids 1,2]` | compact rows: id, name, owner, population, unrest, PD, dominion, resources, fort, temple, lab, population type, `searched` (`F1E2S3`, `-` when never), terrain (the game's own, forests and swamps included, for provinces we have seen; `Land type not seen` for the others, where only sea, cave and the map file's marks are known), neighbours (from the `.map`, plus the cave entrances). Paging with `--limit/--offset` (see below); one province in full: `province <id>` |
| `thrones` | Thrones of Ascension the game has shown us: province, throne name and site id, points (level), owner, fort, `claimed_by`, and for a throne of ours not yet claimed the nearest pretender, prophet or H3 priest with its distance. Header: points to win, points on the map, claims per nation, thrones not found yet (E42). The brief opens with the same block |
| `summons [--mages] [--path D] [--all]` | ritual summons, nearest first: `ok: #cnr` (researched, a mage of ours has the paths), then `research <school N>` (a mage has the paths), with `--all` also those needing paths we lack. `unit`, `n`, `mage` (the summon's own paths, random picks as `+1 of EDNG`), `traits` (hp, prot, size, leadership, three abilities). `--mages`: only summoned mages; `--path D`: mages bringing that path |
| `connections` | the planes (name, province range) and every link between them (cave entrances, a hand-made map's `#gate`s): from and to province with name, plane and owner. A move crosses a link like an ordinary border (RE_LOG E26). The brief lists them too, under **Cave entrances** |
| `province <id>` | one province with every known field, `_unconfirmed` for the rest; `population` is people as the game shows them (the manual's income base is population / 100); `recruitment` is the queue, `repeat_recruitment` the game's list of units to queue again each month (the CLI reads it and does not write it); `plane` is the plane it lies on and `connections` the provinces on other planes it links to (also in `neighbours`); `borders` names the neighbours across a river, mountain pass, impassable border or road; `scales` is the six scales in the game's words, a pole and a level and never a sign (`Order 2, Productivity 3, Cold 1, Growth 2, Misfortune 2, Drain 2`; neutral is the first pole with 0, `Magic 0`); its Heat or Cold entry is the province's own temperature without the season (RE_LOG E20, E29); `walls` gives a fort's wall points now and at full strength (0 = breached: the fort can be stormed; walls are repaired once a siege lifts); `searched` gives, for each path, the highest level at which your nation has searched the province for sites (0 = never, 9 = revealed by a spell, the maximum; RE_LOG E25). A search finds the sites of each path up to the searcher's level, so a commander whose levels are all at or below these finds nothing new (`order search_sites` warns `SEARCH_NOTHING_NEW`) |
| `recruitable <prov> [--all] [--full]` | what the province can recruit now, as `columns` + `rows`: `id`, `name`, `cmdr`, `gold`, `res_cost` (the unit's resources), `rec` (commander points for commanders, recruitment points for troops), `months` (when a commander queued now arrives), `max` per month, `kind` (sacred, mage), `where` (forts, the capital, independent ...), `status` (`ok`, `suspect`, `blocked`) and `notes` (finding codes; each text once under `findings`); the header gives the province's resources, commander points a month and stored, lab and temple; `--all` lists the units it cannot recruit too (the CLI policy rules show here as `blocked`); `--full` gives every field per unit with the evidence behind each price |
| `buildable <cnr>` | temple, lab and the next fort in the commander's province: this nation's price with its evidence, the fort's tier data (months, admin, commander points), `builds_up_to` (the highest fort the nation builds, and with a mason), what the builder needs, a status |
| `castable <cnr> [--spell ID] [--all]` | known rituals the commander can cast where it stands, as rows `id, name, paths, gems` (the minimum), `range`, `target` (`own`: `--province` must be ours, `any`: any province in range, empty: no target), `reach` (provinces in range), `status, blocked` (codes; each code's message once under `blocked_by`); the paths include carried path boosters. `--spell` gives one ritual in full with the provinces it reaches |
| `commanders [filters] [--group prov\|type\|order] [--summary]` | one short row per commander, as after your pending orders: `cnr, type, name, paths` (`A1W2S2H1`), `units` led, `items` and `gems` carried (counts), `prov`, `order` (`move>24`, `cast 664@50`, `research` ...), `flags` (pretender, prophet, dead, not_arrived, afflictions such as `feeble_minded`). Filters: `--prov 46,50`, `--cnr`, `--type` (id or part of the name), `--name`, `--order`, `--mage`, `--priest`, `--path D2`, `--leading`, `--afflicted`, `--all` (other nations' commanders in provinces you see now; never a rival pretender: the game shows a rival god's name and title only). `--group` gives `groups: [{key, count, rows}]`; `--summary` counts per province (commanders, mages, priests, units, afflicted) |
| `commander <cnr> [--ids] [--raw]` | one commander in full, as after your pending orders: location and plane (or dead / not arrived), hp, `magic` (and `magic_effective` when an affliction takes some, `magic_with_items` with carried path boosters such as Earth Boots, or `magic_boosted` with `magic_boost` when the unit itself adds to its paths, as a dragon shape or a Naga does: casting, forging, site searches and research use these levels), `afflictions` with what each does, `leadership` troops/magic/undead with `max` and `used`, and `squad_morale` (what the commander's base leadership gives its squads, how many squads it leads without penalty, the morale now), each squad's and the commander's `position`, `research_points`, order (with `text`), ritual or forge target, battle plan, items, gems, squads (units, composition, afflicted, diseased, formation, order, target, placement; `--ids` adds each squad's unit ids as ranges); `special_orders`: the situational orders that apply where it stands (`storm_castle`, `break_siege`, `seduce`, `blood_hunt` with its odds for Blood mages, `empower` with the paths the pool can pay), each with its command |
| `units [--prov 50,61] [--commander CNR] [--unled] [--type T] [--afflicted] [--ids] [--foreign\|--nation N]` | your units grouped: one row per province, commander, squad and type with `count`, `afflicted`, `diseased` (commanders' own records and mounts left out; empty cnr = not in a squad); `--ids` adds the ids as ranges (`4822-4832,4840`); `--foreign`/`--nation` show other nations' units in provinces you see now instead |
| `research [--spells]` | per school: level, `progress`, `cost_next` (the game's table: 50 ... 8100), points still needed; the queue (a level 9 spell by name and id); `per_turn` (estimate and each researcher's points); `plan` (when each queue entry finishes at this rate: `to_level`, a level 9 `spell`, or `wasted` for a school name at 8); `level9`: for every school at 8, its level 9 spells still `to_research` and `known`, with ids, and how to queue them; `warning` when an entry will be wasted or dropped; `--spells` adds the known-spell counts by school and path |
| `spells [filters]` | known spells. Without a filter only counts by school and by path; with one, rows `id, name, school` (Evo 5), `paths` (F1N1: what the caster needs), `kind` (battle or ritual), `fatigue, gems` (4E), `effect` (what is summoned, the buff or affliction by name, or the damage, a battle spell's range and area; numbers are at the spell's own path level, as in the game manual's tables; `+N/lvl` = what each caster level above it adds; `x4` = number of effects). Filters combine: `--path F` (or `F,A`), `--school evo`, `--level 3` or `3-5`, `--battle`, `--ritual`, `--kind summon\|damage\|buff\|boost\|enchantment\|other` (boost: battle spells that raise magic paths for the battle, e.g. Phoenix Power +1 fire, Summon Earthpower +1 earth and Reinvigoration 4, with their conditions), `--caster <cnr>` (two groups: what the commander casts with its paths now, items included, then what +1 in a path it has would open; `caster.boosts_it_can_cast` names its own boost spells), `--name <words>`, `--all`. `--next` lists instead the spells not known yet that the next research level of each school adds (`--level` for other levels; from the data, hypothesis) |
| `treasury` | gold and gems by path after this turn's pending orders (`at_turn_start` when they differ), capital, lab items, mercenary bids (`slot` = company index) |
| `items` | items in the lab and carried; `inactive` marks an equipped item that does not work now (the file stores its id negative: Boots of Giant Strength on a mounted rider, E29) |
| `nations` | nations in the game, controller, pretender name and title (state and scales for your own god only: the game shows no more of a rival's), `bless` (own, known, unknown), `capital`: a rival's capital once you have seen its province; before that `capital_guess`, the province with the nation's name (a capital carries its nation's name; the brief writes it `(??)`) |
| `bless [--nation N] [--all]` | your nation's bless: each effect with how many times it was taken (`4x Resilient`), the pretender paths it needs, what it does, `incarnate` effects with `works_now`, your god's state, designed paths and bless points, your sacred troop types and how many priests can bless. `--nation N`: another nation's bless (not its god's state, which the game does not show), shown once your two nations have fought or signed a pact (a relation entry for the pair, which matched the game's bless screen); effects from thrones a nation has claimed are listed under `from_thrones`. `--all`: one row per nation |
| `messages [--kind K] [--province N] [--full]` | this turn's messages as `{id, kind, province, text}` (plus `from`, `commander`, `effect` where they apply; diplomacy keeps every field): `kind` is proclamation, event, commander (site searches, heroes), battle, scouting, research, ritual, retreat, site, or diplomacy (sent by another nation); `effect` is the `##EFF` line of events. Scout reports are left out unless `--kind scouting` (`show scouting` reads them better); `--full` gives every field of every message |
| `scouting [--province N]` | scout and scrying reports as of the start of this turn: `about_units` is an estimate (at 50% uncertainty the truth was between half and twice it in 71 battles against independents; a spy nearby narrows it to 10-30%), `main_units` the two main types with their exact counts, `at_least` their sum, and the report text (forts, local defence, monsters seen). Being in enemy land does not shrink a report; but a nation's armies move before battles are fought, so an army one move away can be there when you attack (independents do not move). The brief's frontier shows the biggest rival army next door (E29) `seen` is what else the report names, without counts: other types (`also`), the `huge` unit, the `leader`, units radiating power (`powerful`, strong mages; none named does not mean no mages). |; a report does not list everything: commanders, mages and single monsters can be missing (hellenika_test2, twice: two Wizards of High Magics and a War Minotaur stood with independents reported as militia and slingers only)
| `battles [--no-setup]` | this turn's battles, one row each: `n` (the index for `show battle <n>`), `where`, `kind` (field, storm, siege: a relief or a sortie at a besieged fort, arena, sneaker_found, nightmare, special; hypothesis from the battle header, E29), `attacker`, `a_left`, `defender`, `d_left`, `pd_left` (survived/started; the defender's province defence apart), `report` (the battle message: who won, what was conquered) and `before` (what stood out in the two armies: scripted spells, items, gems). Units summoned during a battle and kills by spells are not in the turn file's summary: not known, not zero. When the turn file cannot be read as far as the battles, a `TURN_FILE_PARTLY_READ` warning says so (never an empty list) |
| `battle <n> [--text] [--no-setup]` | one battle in full; `--text` gives the same as text in `data.text`, a third of the size (about 2 KB for a 150-unit battle). **Per unit type**: start, survivors, `kills` made by that type (its troops and its commanders together; by the troops a hypothesis: the number can exceed the other side's losses when units are raised in the battle or die twice), `lost_mounts` (rider alive, mount dead). **Province defence** (`defender.pd`): its exact units, survivors and kills. **`setup`**: both armies as they stood before the battle, read from the replay data in the turn file, the enemy's side included: every commander with magic paths, items, carried gems, battle script and the order after it, afflictions, pretender/prophet, units led; per side the item totals, `most_equipped` (commanders with 2+ items: look there for a thug or supercombatant), gems, `scripted` spells with the number of casters, and the squads with their battle orders; `rounds_about` is the battle's length. A script is the order given, not what was cast: the game replaces a scripted spell it cannot use yet (an attack spell with no target in range becomes a buff), and a mage may die, tire or lack gems. The province defence has no commanders in `setup` (the game creates it when the battle starts). The round-by-round replay is not readable |
| `mercs` | mercenary companies: `index` (what `order merc --company` takes), troops, `price` (the turn file's price; it drops 10% a turn, rounded up, while nobody hires the company), `ask` (the lowest bid your nation may make: the price plus your nation's mercenary surcharge, e.g. +25% for Muspelheim; empty while under contract), `hired_by` and `months` left, the leader (`boss`), and `your_bid` (gold and province in the order file). `count` is the company's listed size: a company that has fought can bring fewer (hellenika2: 30 listed, 25 came) |
| `enchantments` | enchantments the turn file lists: spell, casting nation, target province; a global enchantment has `global: true`, no province and `cast_from` (the caster's province, E51) |
| `diplomacy` | what other nations sent this turn, one entry each with `kind` (`message`, `gift_gold`, `gift_gems`, `gift_item`, `nap_proposal`, `nap_accepted`, `nap_declined`, `war`), the facts (`amount`, `path`, `item`), the sender and its `controller`, and a one-line `fact`; the relation entries of your nation (`pact`, or `fought` with a count from 1 to 100 that rises with every month of battle between you and that nation and never falls; it is not a declaration of war), any war countdown; and the messages, gifts and proposals queued in the current `.2h`. Only a `message` carries words another player typed: they are in `foreign_text`, apart from everything the game wrote. `show messages` and the brief follow the same rule: the brief names what arrived ("message, 212 characters", "sent 50 gold") and never quotes it |

Lists (`commanders`, `units`, `provinces`) come as `{"columns": [...], "rows": [[...]], "total", "shown", "offset"}`
(with `--group`, `groups` instead of `rows`), at most `--limit` rows (100; units 200) from `--offset`; a
`MORE_ROWS` warning gives the next offset. `--pretty` prints them as tables.

### Looking things up: `dom static`

The vanilla data tables, the same as the Dom6 Inspector's. Ids in `show`
output (unit types, spells, items) are the ids these commands take: look up
what you see before you rely on it.

| command | what you get |
|---|---|
| `static unit <id or name>` | cost, resources, stats (`prot` is natural protection; `mapmove_raw` is the data column, not the game's Map Move: the manual's unit tables give that), weapons, armour (slot and protection per hit zone), magic paths (fixed and random), leadership, who can recruit it or which spell summons it (`summoned_by`). `abilities` is the unit's special abilities as on the game's stat screen, name and value (`Exhaustion 10 (max 150)`, `Fire Res 15`), drawbacks first; `ability_notes` explains in one line each those that the name does not explain: read them before buying or summoning a unit in numbers |
| `static ability <label or word> [--nation N]` | one ability explained: what it does, what its value means, how many units have it (`--nation N`: the units that nation recruits, each with its value: `static ability stealthy --nation 57`). For any entry of `abilities` that has no note |
| `static spell <id or name>` | school, research level, paths, gem cost, ritual range; `effect`: what a summon brings (unit, count and the unit's `abilities`; `how` for remote, commander and battlefield-edge summons such as Call of the Winds), gold made (Distill Gold 250), or damage, each as `base` + `per_path_level` (Flame Bolt 11 +2 a level = the manual's 15 at F2), and a battle spell's range and area; `research` on a level 9 spell: how it is researched (on its own, by id in the queue) |
| `static item <id or name>` | construction level, paths, forge gems, `effects`, `path_boost` (magic levels the bearer gains), `ritual_range_bonus`, `other_effects` (the other data columns: `fixforge` forge discount, `siegebonus` ...) |
| `static bless [<id or name>] [--path N] [--max-cost 4] [--incarnate \| --always]` | the bless effects a pretender design can buy: `needs` (pretender path levels; their sum is the cost in bless points), the dominion scale an effect requires, `flags` (incarnate, passive, stackable); a filter adds what each effect does; one effect by name gives the game's full text |
| `static site <id or name>`, `static nation ...`, `static merc ...` | one site (the scales it pushes read `Order 1`), nation or mercenary company. Names in every `static <kind> <name>` ignore case and a leading "The" (`static site Throne of Night`); a name not found gets up to 5 close names with their ids |
| `static search <words> [--kind K] [--nation N]` | ids by name; every word must match (several words, no quotes needed); `K` is unit, spell, item, site, nation or merc; `--nation` drops other nations' recruits and the items and spells restricted to other nations; `static search --nation N [--kind K]` without words lists the nation's own: its recruits and the spells and items restricted to it |
| `static items [--const N] [--path E2] [--type boots] [--gives COLUMN] [--boosts D]` | items a smith can forge: construction level N or lower, a path at that level or lower (main or second), type; `--gives` an ability column (waterbreathing, giftofwater, fixforge ..., case and `_` do not count; an unknown one gets the closest columns; ritual range is one column per path: firerange ... bloodrange); `--boosts D` items that raise that magic path of the bearer; `--nation N` leaves out other nations' national items; rows `id, name, type, const, paths, gems`; a national item's name ends with `[<Nation> only]` |
| `static recruits <nation>` | what a nation can recruit, grouped by where: fort lists (every fort), terrain lists (plains, forest, mountain, waste, swamp, cave: only in provinces of that terrain), coast and underwater lists, capital-site recruits, heroes. The tables miss a few nations' capital-only troops: a unit recruited before is still recruitable where it was. `sacred` marks units that can be blessed, `priest` gives a holy level (priests cast the blessing) |

## Writing: `dom order`

Commander orders (one per commander; the commander must be yours):

| command | in the game | checks before recording |
|---|---|---|
| `defend <cnr>` | Defend (cancels the current order) | |
| `move <cnr> <prov> [--via <x>] [--direct]`, `move <cnr> <cnr> ... --to <prov>` | Move to `prov`; with `--to`, several commanders at once (all recorded, or none). **This is also how you attack: there is no attack order.** A commander that moves into a province you do not own fights whoever holds it, with the units under its command; if it wins you own the province, and a fort there is then besieged (`storm_castle` once its walls are down). Moving into your own province where an enemy army arrives the same month defends it. `prov` need not be next door: the army then goes one province this month (the neighbour on the shortest way over open borders; the reply names it) and the game continues the march by itself, month by month, as far as the army's map move reaches each month, until it arrives (E40). Nothing has to be ordered again; a new order cancels the rest. `--via <x>` names this month's stop yourself; `--direct` writes a plain move the whole way this month. A stop that is not next door (through `--via` or `--direct`) works only when the map move covers the way: a lone commander with map move 16 does two plains provinces a month, heavy infantry one; the game drops the whole order when it is too far | this month's stop next door (else the `NOT_ADJACENT` warning), cave entrances between planes included; river, mountain-pass and impassable borders on that leg with this month's temperature (E20, E29); `MOVE_MULTI_TURN` tells the way beyond, `NO_ROUTE` that none is open |
| `sneak <cnr> <prov> [--via <x>] [--direct]`, `sneak <cnr> ... --to <prov>` | Sneak (stealthy units); everything as for move, a destination further off included (E40: three scouts arrived after two and three months); the only way to walk out of your own besieged fort | as for move |
| `patrol <cnr>` | Patrol the province | |
| `research <cnr>` | Research | lab in the province, a mage (host-confirmed, E19), or a unit with a research ability: Fixed Research (philosophers, monks, Divine Insight priests), Researches Without Magic (`RESEARCH_NON_MAGE` warning: the order is kept; the host's verdict confirmed for Fixed Research, E73). A Divinely Inspired researcher needs our own dominion in the province: under another nation's dominion the host rejects the order (`RESEARCH_NO_DOMINION`, E80); more of them than our dominion strength there add nothing (`RESEARCH_DIVINE_LIMIT`, manual) |
| `search_sites <cnr>` | Search for magic sites (a site-revealing ritual such as Arcane Probing sets that path's `searched` to 9, ai40) | |
| `preach <cnr>` | Preach | |
| `pillage <cnr>` | Pillage | |
| `build_temple <cnr>` | Build a temple | own province, a priest, no temple yet, the nation's price in the treasury |
| `build_lab <cnr>` | Build a laboratory | own province, a mage, no lab yet, the price |
| `build_fort <cnr> [--type N]` | Build a fort; the type defaults to the next one this nation builds there (ai40: Palisades take 5 months, each upgrade 3 months and 600 gold) | the nation's fort ladder and cap, the price; the writer marks the province's construction like the GUI (without it the host aborts, E19) |
| `cast <cnr> <spell> [--province P] [--gems N] [--monthly]` | Cast a ritual once (the commander is back on defend afterwards) or, with `--monthly`, every month; the gems leave the pool when the order file is written, and replacing the order gives them back (ai40). A ritual without a range that acts on a province (a local enchantment, walls, Hellenika's Gold of the Korrigan) acts on the caster's own province: give no `--province`, the CLI names it (E77) | known spell, a ritual, a lab in the caster's province, the caster's paths, gems in the lab (the listed cost is the minimum), range and target conditions. A Teleport ritual into a province that is not ours warns `CAST_TELEPORT_ALONE`: the caster arrives without its troops and fights the defenders alone (E72). A global enchantment takes no `--province`; `--gems` above the minimum is its defence against Dispel (`GLOBAL_NO_EXTRA_GEMS` reminds when none are added) |
| `forge <cnr> <item> [--gems N]` | Forge an item (id or name); it is in the lab next turn | Construction level, a lab, the smith's paths, the forge gems; another nation's national item cannot be forged (`FORGE_RESTRICTED`) |
| `become_prophet <cnr>` | Become the prophet | no prophet yet, not the pretender (host-confirmed, E19) |
| `claim_throne <cnr>` | Claim the Throne of Ascension (host-confirmed, cc35) | a throne in the province (`throne_level`), the province is yours, the pretender, the prophet or a level-3 priest (manual 9.3.2) |
| `call_god <cnr>` | Call the dead god back (host-confirmed, cc35) | a priest; the pretender dead |
| `reanimate_warriors <cnr>` | Reanimate longdead (host-confirmed, cc35) | a priest |
| `reanimate_ghouls <cnr>` | Reanimate ghouls (host-confirmed, E49: 5 a month from an H1 priest) | a priest of a nation that has the order |
| `awaken_manikins <cnr>` | Awaken Manikins: Asphodel's carrion priests raise manikins and carrion beasts (GUI-captured, E49). Asphodel's dominion also raises them for free in its provinces, so the order adds to that | a carrion priest (Carrion Centaur, Lady, Lord) |
| `storm_castle <cnr> [cnr ...]` | Storm Castle: assault the enemy fort you besiege. Only commanders that carry the order take part, so name all of them | you hold the province, another nation the fort, its walls are at 0 (`show brief` says when) |
| `break_siege <cnr> [cnr ...]` | Break Siege: the commanders inside your besieged fort sortie against the army outside | your fort, in a province another nation holds |
| `empower <cnr> <path>` | Empower: one more level in one gem path (`fire` ... `blood`, not holy). The gems (blood: slaves) leave the pool when the order file is written; another order gives them back. The host does not check the pool, it trusts the debit (E31) | a laboratory in the province; 50 gems of the path for a first level, else 15 x the new level (1->2 30, 2->3 45, 3->4 60 ...) in the pool. `--check` shows the cost |
| `blood_hunt <cnr> [cnr ...]` | Blood Hunt: look for blood slaves, every month until the commander gets another order; the hunter carries what it finds (`gems <cnr> blood -N` returns them to the lab). Any commander may; the manual's odds (10 + 30 x Blood level %, then population / 75 %, then unrest / 4 % to fail) come with every order, and every hunt raises unrest | own province |
| `seduce <cnr>` | Seduce an enemy commander. The game picks the victim; a badly failed attempt becomes a fight | a unit with Seduction (dryads, nagini, oreiads ...), in a province that is not yours: `sneak` in one turn, `seduce` the next |
| `demolish_fort <cnr>`, `demolish_lab <cnr>` | Demolish the fort / the laboratory of the province. Scheduled: the building goes when the turn is hosted, and any other order (`defend`) withdraws it before then. Nothing is refunded. The lab goes before that month's research, rituals and mage recruitment there (E31). Temples cannot be demolished | own province with the building; a besieged fort cannot be demolished |
| `defend_castle <cnr> [cnr ...]` | Defend Castle: the game's menu name for defend inside a fort you hold (code 73; `show commanders` lists it as `defend_castle`). To the host it is the same as `defend`: everyone inside a besieged fort without another order adds to the wall repair (E44: siege defence 54 on 73 and on 0, 52 with two commanders researching) | none; outside an own fort it is plain defend |
| `assassinate <cnr>` | Assassinate an enemy commander (host-confirmed, E32). The game picks the victim; the assassin fights it alone, with any guards nearby, and can die | a unit with the Assassin ability, in a province that is not yours: `sneak` in one turn (without troops), `assassinate` the next |
| `hide <cnr> [cnr ...]` | Hide: a stealthy commander stays hidden where it is and takes no part in battles there (the host gives it to stealthy units that stop moving) | a stealthy commander |
| `auto_search <cnr> [cnr ...]` | Auto Search: the mage searches its province for sites, then walks on its own to provinces of yours not yet searched at its levels, month after month, and goes back to defend when nothing is left. Check where it is each turn: it may arrive somewhere on defend and need the order again (E32) | a commander with magic, in a province of yours |
| `reanimate_ghouls/soulless/horsemen/lictors`, `instill_uprising` | codes from the published table, not yet confirmed | need `--allow-unconfirmed` |

Battle plan (any number per commander, replacing the same setting):

| command | in the game |
|---|---|
| `script <cnr> [slot ...] [--default ORDER] [--target T]` | The first argument is the commander, or several joined by commas (`script 303,312 --default attack`); the slots after it are separated by commas or spaces (`script 303 312,313` = `script 303 312 313`). A refused slot number that is also one of your commanders gets a hint saying so. Up to 5 script slots: spell ids or `hold`, `attack`, `fly_attack`; then the commander's own battle order (`attack`, `cast_spells`, `retreat`, `stay_behind_troops`: codes confirmed in ai40; `advance_and_cast`, the game's "Advance and cast spells": moves up close to the front and casts, for short-range spells and buffs on the front line; snapshot-confirmed) and target. Without slots the script stays as it is (only the default order or target changes) |
| `squad <cnr> <index> [--formation F] [--position P] [--flank S] [--order O] [--target T]` | Formation (`box line sparse skirmish double_line`), starting position: `--position` is how far forward (`front`, `front-middle`, `middle`, `back-middle`, `back`), `--flank` the side (`left`, `middle`, `right`, as the army faces the enemy); squad order (`attack fire hold_and_attack`), target (`none archers closest large_monsters rearmost`). New squads start at `middle, middle`. `--x`/`--y` take raw offsets (-12 rear or one side .. 12 front or the other side) |; a second `squad` order for the same squad keeps what only the first gave (the reply's `recorded`)
| `placement <cnr ...> <position> [flank]` | Where the commander itself starts: the same names (`rear` = `back`), flank `middle` when left out. Several commanders, joined by commas or spaces, stand before the position word: `placement 154 246 back` = `placement 154,246 back`. Raw offsets (`placement 154 -12 0`) only after a single commander argument; a number outside the setup box with no position word after it is a `USAGE` error with an example |
| `gems <cnr ...> <path> <n>` | Take gems from the lab to carry in battle; negative returns them (the GUI needs a lab in the commander's province; the host does not check, E19: `GEMS_NEED_LAB` is only a warning). The amount is added to what the commander carried at the start of the turn; a second `gems` order for the same commander and path replaces the first (it is not added to it), so give the whole amount for the turn. The reply has `carried_at_turn_start` and `carries_after`. Several commanders joined by commas or spaces each take the amount: `gems 18 28 fire 2` |
| `give_gems <cnr> <path> <n> <to>` | Hand carried gems to another commander in the same province |
| `conservative_gems <cnr> [--off]` | The "conservative gem usage" checkbox |
| `change_shape <cnr> [cnr ...]` | Change Shape: a shapechanger takes its other shape when the turn is hosted (a dragon pretender starts as a wizard and becomes the dragon; a Sorgina a Black Cat). Not a commander order: it goes along with move, research or cast. Much changes with the shape: hit points, size, protection, strength, attack, weapons, abilities and item slots (a dragon has a crown slot and misc slots only). Items the new shape has no slot for stay on the commander and do nothing until it changes back (`SHAPE_ITEMS_IDLE` names them). The paths in the file stay; a shape can cast worse (a dragon's unit data: all paths -2, its own paths +1). `show commander` lists it under `special_orders` with the other shape and one `changes` line of base values; giving it again next month changes back. To withdraw it before the turn is written, remove it from the pending orders | a unit whose data has an other shape (`SHAPE_NO_OTHER`) |

Items, squads, provinces, nation:

| command | in the game | checks |
|---|---|---|
| `equip <cnr> <item> [--slot S]` | Take an item from the lab (id, or name or part of it as the lab lists it); loot found in battle is equipped by its finder (ai40) | item in the lab, a free slot of the item's type |
| `unequip <cnr> <slot>` | Put it back in the lab | slot occupied |
| `give_item <cnr> <slot> <to>` | Hand it to another commander | both in the same province |
| `transfer <to> <unit ...> [--squad I]`, `transfer <to> --type T --count N\|all [--from unled\|any\|CNR]` | Units join another commander (new squad unless `--squad`); ids may be ranges (`4822-4832`); `--type` picks N units of that type (id or part of the name) in the receiver's province, from the unled ones by default (`--from any`: also out of other commanders' squads, and with `--squad I` out of the receiver's other squads), and records their ids; a type id also takes the same-named variants (Black Plate Infantry 68 or 72), the exact id first; `--squad I` with an index the receiver does not have makes a new squad | own units, not commanders (`UNIT_IS_COMMANDER`), same province, the squad exists (`NO_SUCH_SQUAD`), the receiver can lead them (`NO_MAGIC_LEADERSHIP`, `NO_UNDEAD_LEADERSHIP`, `OVER_LEADERSHIP`), a free squad slot (`TOO_MANY_SQUADS`: five at most, pending orders counted; refused when recorded). A new squad keeps its slot's last battle orders (`SQUAD_SLOT_SETTINGS` names them; ai40): set them with `order squad` |
| `split <cnr> <unit ...>` | Units form a new squad of the same commander | |
| `merge <cnr> <squad> <into>` | Merge two squads | both exist |
| `garrison <unit ...>` | Units leave their commander (province garrison) | |
| `recruit <prov> <unit> [--count N] [--also P[:N] ...] [--remove]` | Queue recruitment; `--also` queues the same unit in further provinces, with `--count` or its own count (`--also 34 40:5`, commas work too). The entries the gold allows are queued in the order given and a `RECRUIT_LEFT_OUT` warning names each one left out; any other error refuses the whole call (or remove from the queue; emptying a province's queue resets its stored commander points, as the GUI does). Commanders go to the commander queue, the capital-only ones the manual lists included (ai40 E4). Independents of the province's population type are recruited like national units: silently when seen recruited there or named by the population type (`Hvy Inf`: Heavy Infantry), else with `NOT_NATIONAL` | own province; where the nation may recruit the unit (capital only, forts, no fort, terrain: the manual's nation entry, host-confirmed for the common cases, E19); unrest; gold; max per month; commander points (when it arrives); CLI policy: mages only with a lab, sacred units only with a temple |
| `pd <prov> <levels>` | Buy province defence: `levels` are added to what the province has (ai40: `pd 40 10` on PD 1 gave 11) | own province |
| `research_queue <school or spell ...>` | The research queue; the first entry is researched now, and an entry leaves the queue when it finishes. An entry is a school (one level) or a level 9 spell by id or exact name (`research_queue 757 Flames from the Sky conjuration`; commas separate entries as spaces do and end a spell name): level 9 is researched one spell at a time, 8100 points each | known schools; naming a school several times in a row queues that many levels; a school that comes back after another one is kept by the game too (`RESEARCH_DUPLICATE` warning). A school at 8 (not Construction) as a name: `RESEARCH_LEVEL9_SCHOOL` (pays, learns nothing); a level 9 spell whose school is not at 8 by then: `RESEARCH_SPELL_TOO_EARLY` (dropped); a spell below level 9: `RESEARCH_NOT_LEGENDARY`; a spell known or queued twice: `RESEARCH_SPELL_KNOWN` (E81) |
| `message <nation> "<text>"` | Send a message | nation in the game |
| `gift <nation> --gold N / --gems PATH N / --item ID` | Send a gift (the item by id or name) | enough gold, gems, item in the lab |
| `merc --company C --gold G --province P` / `merc --company C --cancel` | Bid for a mercenary company (`C` = the index or part of the name from `show mercs`), arriving in province `P` if it wins; without `--province` it renews your own company in the last month of its contract (`show mercs` marks it `renewal`, its `ask` is half the asking price; the GUI writes province -2 and the company stays where it is); the bid leaves the treasury at once, as in the GUI. The host gives a losing bid back; the winner pays once (no monthly wage) and the company stands in `P` the next turn for three months. Bids compete after each nation's surcharge: Muspelheim's 123 (98 after its +25%) lost to Arcoscephale's 110 (E30). `--cancel` withdraws a bid and returns the gold. A later bid or cancel for the same company replaces the earlier one. A company whose leader retreats from a battle, even alive, dissolves at once: the leader and all its troops are gone, the rest of the contract with them (losing troops without the leader retreating does not end it) | the company is listed and not under contract (`COMPANY_HIRED`, hypothesis), the bid is at least your nation's asking price (`BID_BELOW_ASK`), enough gold counting a bid it replaces, `P` is your province (`MERC_PROVINCE_NOT_OWNED`) |
| `alchemy <path> <n>` | Alchemy: `n` gems of a path (even) become `n/2` astral pearls. Not an order: the pools change on the spot, and the game offers no undo short of redoing the turn | path not astral, `n` even, enough gems |
| `nap <nation> [--text ...]` | Propose a non-aggression pact | |
| `nap <nation> --accept` / `--decline` | Answer the pact that nation proposed (`show diplomacy` lists proposals received) | the nation is in the game |
| `war <nation> [--text ...]` | Declare war (hypothesis encoding: needs `--allow-unconfirmed`) | the nation is in the game |
| `end_turn` | The End Turn flag | |

`dom orders list|remove <n>|clear` manage the ledger (`list` says `stale` when
the ledger belongs to an earlier turn; `list --brief` gives one line per order: index, kind, commander and main
target, `3: move cnr=212 to 31`; `remove` replies with the removed order and the count left, and the orders after
it move up one). Ledger positions count from 0: `order`
replies with the new order's `index` ("recorded ... as #3"), `orders apply` with
`indices`, and `orders remove 3` removes that one; `dom orders apply <file.json>` adds
orders from a JSON file (`{"orders": [...]}` with the same fields the
subcommands produce), the batch interface for an agent. The file is validated
as a whole, each order against the state left by the orders before it, and
nothing is recorded unless every order passes. A move in JSON is
`{"kind": "move", "cnr": C, "province": <destination>}`, with `"via": <this
month's stop>` or `"direct": true` when wanted. A squad order in JSON may say
`"index"` for the squad and `"position"` / `"flank"` by name, as the
subcommand does; a recruit without `"count"` is one unit. A list `"cnr": [41, 58]` (or `"41,58"`) is one order
per commander; numeric strings are numbers (`"province": "33"`, script slots `["938", "hold"]` or `"938,hold"`). A
`cnr` that is not one number is `BAD_CNR`, another number field that is not a number `BAD_PARAM`, and a field of a
type a rule cannot use `BAD_ORDER`, all before anything is recorded.
`--check`, `--strict` and `--allow-unconfirmed` may stand before or after the
order kind.

### Fewer calls

- Several commanders in one call: `move 18 28 63 --to 31` or `move 18,28,63 31`, `storm_castle 18,28 63`, `script 18,28,63 <slots>` (commas only: the slots follow), `placement 18 28 63 back`, `gems 18 28 63 earth 2` (each takes 2), `setup 28 63 --like 18`. Commas and spaces both separate, except in `script`'s commander argument and in `move` without `--to`. All recorded, or none.
- `setup 28,63 --like 18` copies #18's script, own order and target, position and carried gems (`--no-gems` to skip the gems).
- `dom orders apply -` reads a JSON list of orders from standard input. A JSON order takes the subcommand's words: `{"kind": "merc", "company": 2, "gold": 220, "province": 21}`, `{"kind": "gems", "cnr": 18, "path": "earth", "amount": 2}`, a squad's `index`, `position` and `flank`.
- Names need no quotes: `forge 18 Dwarven Hammer`, `equip 18 Ring of Water Breathing`.
- A second `gems` order for the same commander and path replaces the first (the amount is what the commander takes this turn). Any order that replaces another lists it under `replaced` (always a list, also in `orders apply`) and warns `ORDER_REPLACED` once per replaced order, naming it: "commander 212's earlier order research is replaced by move to 31" (a commander has one strategic order a month). The same order given twice is an `info` finding; a script or squad order merged with an earlier one says so.
- `SQUAD_MORALE_PENALTY` is judged after the whole list: a later `merge` takes it away, also at `dom write`.
- A new squad starts with attack, no target, box, the middle of the setup box (the game shows `<set order>` there); `order squad` changes it.
- `dom write` warns with `RESEARCH_QUEUE_EMPTIES` when every queued school levels this turn, and with `RESEARCH_LEVEL9_SCHOOL` when the queue (also one kept from an earlier turn) has a school name at level 8; the brief says the same.
- A subcommand given at the top (`dom alchemy`, `dom brief`) gets its place named; `show commander <province id>` says it is a province; a move across a closed border to a neighbour names the way round (`--via`).

### Sea, sieges, afflictions, risky rituals (ulm60)

- **Sea.** A land commander enters a sea only with water breathing of its own or an item (`dom static items --gives waterbreathing`); land troops come along within its Gift of Water Breathing, counted in size points (`--gives giftofwater`). `MOVE_INTO_SEA` is an error for the commander and a warning for troops. `UNDERWATER_BATTLE` warns once when squads on fire orders or scripted land-only spells go underwater. `show commander` has a `water` line next to a sea; frontier lines of sea provinces say how many of our commanders can enter.
- **Sieges.** Besieged in our own fort: mages research, cast rituals and forge as usual; only recruiting stops. Besieging an enemy fort: its lab and recruits are not ours (`FORT_ENEMY_HELD`).
- **Afflictions.** A feeble-minded commander casts nothing, researches nothing and leads no magic or undead beings; `show castable` is empty for it.
- **Astral cord.** Astral Projection and Mind Hunt get `ASTRAL_CORD_RISK` (a warning): an enemy astral mage in the target province can leave the caster feeble minded. The message names the pretender or prophet when one casts, and the target owner's astral mages.
- **Forge.** The price is the list price minus the forger's bonus and that of carried items (Master Smith 2, Dwarven Hammer 2; they add, and spread over a two-path item), with 20% off for national items (E41). `show commander` gives `forge_discount`.
- **Spell and item texts.** `dom static spell <id>` and `dom static item <id>` print the game's description; lists never do.
- **What cannot be seen.** An enemy fort in our province reads "its garrison and fort defence are not visible"; the PD on that line is ours, outside the walls. A rival's province on the frontier lists `unseen next door`: neighbours we have no report on, where an army can wait (ulm60 T38). A spy narrows a scout report only from inside the province.
- **Brief triggers.** News about our thrones, our pretender or a war is never cut by the news cap. Attention names unspent gold above one turn of net income and gem pools above 40 that no ritual or forge order draws on.

### The end of the game, site recruits, squads that do not mix (asph1)

- **Game over.** When a nation has won, `show brief` opens with `GAME OVER: <nation> has won the game`, `game_info` and `dom game status` carry `winner` (`game_over: true`), and `dom game host` returns `victory` from the host log. `order ...` and `write` answer `GAME_OVER`; `--check` and every `show` still work. The turn file written after a victory (it carries the map history for the replay) is read in full.
- **Site recruits.** What a magic site of the province offers is listed by `show recruitable <prov>` also when blocked, with what is missing (`RECRUIT_MAGE_NEEDS_LAB`: build a laboratory there). `static unit` has `recruitable_at_sites`; `static site` also lists what only the start nation or one nation recruits.
- **Attention: mages to recruit.** Site mages and the population's independent mages that bring a path no national mage can have, or a sure level above any national mage's sure level, while fewer than 3 are owned or queued. A random pick under 50% does not count.
- **Attention: site search lags.** For each path you have a mage of: own provinces searched for it to the level your best mage of that path reaches (at most 2: a level-1 search does not count while you have a level-2 mage) / all, when under 50% (from 5 provinces on); the first provinces still to search (thrones first, then where such a mage stands), and the ritual that searches from afar (Arcane Probing, Dark Knowledge, Haruspex ...) once researched, or the research it needs. The "never searched" line lists throne provinces first.
- **Attention: forts and patrol.** A fort province with a rival army of 15 or more next door, troops inside and nobody on `patrol`: commanders on defend stay inside the walls and the attacker fights only the province defence.
- **Attention: monthly rituals.** A monthly cast is paid a month ahead from the pool the turn's orders leave, before the month's gem income. When the pool cannot renew them all, the line names path, pool, need and casters; `order end_turn` gives the same as `MONTHLY_SHORT`. The casters that find no gems go back to defend with no message.
- **Research queue.** A school leaves the queue each time it gains a level; the brief says which school leaves this turn and what comes next. Name a school once per level to keep it going, up to 8; from 8 on, queue level 9 spells by id (the brief's Research section counts them; `show research` lists them).
- **Besieged.** `order move` out of your own besieged fort is against the game's rules (`MOVE_BESIEGED` with `--check`). Given anyway, a commander that is stealthy and leads only stealthy units is recorded as `sneak` (`MOVE_BESIEGED_SNEAK`); any other is not recorded and keeps its order (`MOVE_BESIEGED_STAYS`), each commander of a list on its own. `break_siege` is the way out with an army.
- **Mindless units.** Mindless units (morale 50: manikins, longdead, soulless, vine men) and all others never share a squad; the game leaves the misfits unled without a message. `order transfer` sorts them: the units that do not fit the squad go to another squad of the same commander (one of their kind, else a new one), with `SQUAD_MINDLESS_SPLIT` saying where.
- **Undisciplined units.** A squad with undisciplined units (satyrs, forest giants) keeps only the skirmish formation and no battle order; position and target stay. `order squad` warns with `SQUAD_UNDISCIPLINED`, a transfer that would mix them into a disciplined squad with `SQUAD_UNDISCIPLINED_MIX`.
- **Transfers in bulk.** `transfer <to> --unled` takes every unled unit in the commander's province as far as its leadership of each kind goes, one squad per unit type: a squad of the commander that holds only that type, else a new squad while the commander leads no more squads than its base leadership allows without a morale penalty; the rest join the squads it has (`SQUADS_BY_TYPE` says where each type went). `--type` takes names of several words (`--type Carrion Wolf`), several ids (`--type 313 715`) or names with commas (`--type Manikin, Carrion Wolf`); with several types the default count is `all`. A type's full name takes that type only (`Manikin` is not also `Harpy Manikin`). Units taken out of other commanders' squads are named in `TRANSFER_TAKES_FROM`.
- **Impassable border.** A move to a neighbour behind an impassable border is routed round it like a far move (`via` filled in).
- **Thrones under water.** A sea throne's line says how many of your troops and commanders can enter the sea.
- **Bramble Fort.** 2 commander points a month (measured in asph1), as a Fortress.

## How an order is checked

Three layers, each stricter than the last:

1. **Structural**, by the CLI: known order kind, required fields, the
   commander/unit/province belongs to you, enum values are legal.
2. **State**, by the CLI, from your own turn file and the current order file:
   adjacency from the map, gems and gold in the lab, spell known, item in the
   lab or in the named slot, squad exists, Construction level for forging.
   Orders already in the ledger are applied first, so an item equipped by one
   order can be handed on by the next, and a recruit is judged against the
   gold left after the earlier orders.
3. **The game.** `dom write --game-verify` runs `Dominions6.exe --verify` on
   the written file (checksum and structure). `dom game dryrun` hosts a scratch
   copy and returns the host's own verdict (rejected orders, cheat deltas,
   dropped recruits) without touching the game. When the turn is hosted, the
   host re-validates every order against its own state and drops illegal ones
   with a log line such as `has an invalid host_order 1`. The CLI never edits
   treasury, units or provinces beyond what the GUI itself mirrors for an order.

The rules of layers 1 and 2 live in `dom_adapter.constraints`, one small rule
per check, each tagged with the **evidence** that the game enforces it:
`confirmed` (seen in a GUI snapshot, a host log or a measured price),
`hypothesis` (manual, data tables, one observation) or `unknown`. A rule
blocks an order only when it asks for an error *and* everything it rests on
is confirmed; otherwise it warns. `--strict` (on `order`, `orders apply`,
`validate`, `write`) makes hypothesis findings block too. `dom rules
[--kind K | --code C | --tag T]` prints the catalogue; `docs/RULES.md` is the
same table, and `docs/CONSTRAINTS.md` the state of the module (confirmed
facts, open hypotheses, how to run a host probe). `dom order <...> --check` and `dom orders apply <file> --check`
report every finding of an order without recording it (exit 3 when it would
be refused): the way to ask "would this be accepted?" before committing.
Prices (recruits, temples, labs, forts, ritual and forge gems) come from one
place, `constraints.knowledge.prices`, which layers measured values, decoded
nation attributes, the data tables and the manual's defaults, each answer
with its evidence; the writer deducts from the same quotes.
When the order file state cannot be built (a broken `.2h`), `order` and
`orders apply` still validate against the turn file alone and say so with a
`STATE_FALLBACK` warning.

## Status of each order

`confirmed` means the encoding was seen written by the GUI in a controlled
diff and, where marked, executed by the headless host (docs/RE_LOG.md E12,
E13). `hypothesis` orders are refused by `dom order` and `dom write` unless
`--allow-unconfirmed` is given.

| order | GUI diff | host run |
|---|---|---|
| defend, move (1 and 2 hops), sneak, patrol, research, search_sites, preach, pillage | yes | move (2 hops: the host moves the first hop and leaves `move` to the end province, which the next turn completes when left untouched), sneak, patrol, preach, search_sites |
| cast (with/without province, monthly), forge | yes | cast, forge; a global enchantment (Mother Oak, E51) |
| build_temple, build_lab, build_fort | yes | build_temple |
| script, squad settings, placement, gems, conservative_gems | yes | yes |
| equip, unequip, give_item, transfer, split, merge, garrison | yes | equip, gems, transfer, split |
| recruit, unrecruit, pd, research_queue | yes | recruit, pd, research_queue (the host neither charges nor checks the PD price: the GUI's debit is the only payment, so the CLI debits it) |
| message, gift, nap, end_turn | yes | all: the receiving nation gets the message, the gold, gems and item, and the herald (E22) |
| nap --accept, nap --decline | no | yes: the proposer is told the pact was accepted (both relation codes turn negative) or gets its herald's head back (E22) |
| war (hypothesis) | no | indirect: the target answered "Let the war begin!" and a relation entry appeared (E22) |
| alchemy (gems to astral) | yes | yes: the host keeps the converted pools (E22) |
| merc (bid, cancel, renewal) | yes (E30) | yes: the winner's company arrives in the bid province, paid once; losing, below-ask and foreign-province bids come back; a renewal keeps the company where it stands for three more months (E30) |
| become_prophet (E19), claim_throne, call_god, reanimate_warriors (cc35, E27) | no | yes |
| awaken_manikins (E49) | yes | kept by the host; its yield is not told apart from the dominion's free arrivals |
| reanimate_ghouls (E49) | no | yes |
| build_fort upgrade (Palisades -> Fortress, 600 gold) | no | yes (E27) |
| storm_castle, break_siege, demolish_fort, demolish_lab, empower, blood_hunt, seduce | yes (E31) | yes: the fort is stormed and taken, the sortie is fought, the buildings are gone next turn (before that turn's research), the path rises, slaves are caught, the seduction is attempted (E31) |
| change_shape | no (the unit's monster number is set to its other shape; what the game's own button writes is not captured) | yes: the commander is the other shape next turn, hit points rescaled, no cheat line (E52: a Linnormr pretender on turn 1, a Sorgina on turn 17) |
| assassinate, hide, auto_search | no (codes from the published table and from turn files) | yes: an assassination attempt in independent land, the scout stays hidden, the mage searches and walks on (E32) |
| defend_castle | menu name only (user 2026-11-14) | yes (E44: same as defend) |
| other reanimate kinds, uprising | no | no |

Known gaps: alchemy gems-to-gold is not captured; changing the amount of a
mercenary bid already in the file is not GUI-captured (the writer returns the
old bid and takes the new one); the lowest renewal bid is not measured (half
the asking price rounded down is assumed; 49 and 50 renewed a company asking 99). Costs: temple and lab gold is deducted at the nation's price
(measured for MA Ind: temple 300, lab 600; otherwise the nation attribute
the data tables carry, else the game's default 600, with a `COST_DEFAULT`
warning until measured); a fort is deducted at the manual's tier price (a
first fort 1000, the next tiers 600, Grand Citadel 1000, `COST_DEFAULT`;
the nation surcharge is not modelled); recruit prices come from the unit
data (exact for troops, commanders rounded to 5, RE_LOG E17) and the GUI's
own rule applies: a recruit this turn cannot exceed the gold left after the
earlier orders (`NOT_ENOUGH_GOLD`, an error; `LOW_GOLD` only when the order
file state is unavailable). The queue from earlier turns persists and the
host buys what it can afford. Ritual gems: the listed cost is the minimum,
`--gems` above it is legal (limited-duration rituals take extra gems, one per
extra month). Forge gems follow the inspector's formula for both paths
(hypothesis until measured). The host's cheat detection reports any
remaining difference through `dom game host` and `dom game dryrun`.
PD costs each new level's own number (25 -> 30 costs 26+27+28+29+30 = 140), measured in the GUI up to level 30.
Sacred units: no temple is needed; the Holy limit caps how many arrive a month in each province, the rest wait
in the queue (`RECRUIT_HOLY_LIMIT` warns). The limit is your god's dominion strength (its candles, the temple
screen's "Dominion strength") plus one per five temples; Ind and Piconye get one per temple (Ind: 7 + 3 = 10
measured). Each province has the full limit: three forts can each bring in that many the same month.

## Game folder and headless host: `dom game`

For an orchestrator (not the player). `dom game status <game> [--save-dir D]`
reports the turn of every nation file, whether its `.2h` is fresh for that
turn and ended, the pending ledger, and the controller of each nation (human,
ai, defeated). `dom game host <game> [--verify-first] [--log FILE]` runs
`Dominions6.exe -g <game>` to generate the next turn and reports the orders
the host rejected (`rejected_orders`: the host's commander name and flags,
the order `kind`, the matching `candidates` with the ledger order each had
`written`, and `why`, the likely reasons), the recruits the host threw out of
a queue (`illegal_recruits`: unit name, province, nation file and the ledger
`recruit` that queued it), nations whose `.2h` was stale, cheat-detection
warnings, `cd_key_violations`, and the events the host logged; on success the
ledgers are archived as `<nation>.orders.t<N>.json`. Commander names are
matched against the turn files read before hosting, so a commander that dies
during the turn is still named. It refuses to run while the game is open.
`dom game dryrun <game> [--save-dir D] [--keep] [--root R] [--log FILE]`
copies the game's files (never the ledgers) to a scratch root outside the
save directory (`$DOM6_DRYRUN`, else `%LOCALAPPDATA%\dom_adapter\dryrun`),
hosts the copy and reports what the host did with the current order files:
`rejected_orders` with their lnr/myland/myfort/lab/sneaking flags,
`cheat_warnings` (the gold and gem deltas the host could not explain: a
price oracle when the writer deducts less than the host charges),
`stale_nations`, and per nation `gold_delta`, `gems_delta`,
`dropped_recruits` (queued units that neither arrived nor stayed queued) and
`buildings_changed`. `ok` means hosted with none of those; exit 5 otherwise.
The real folder is untouched; the copy is deleted unless `--keep`.
`dom game new <game> --pretender FILE ... [--era N] [--randmap N|--mapfile M]
[--ai NATION[=LEVEL] ...]` creates a game headlessly (see RE_LOG E16). A
relative `--pretender` path is looked up in the current directory, then the
save directory, then its `newlords/` folder. All arguments are checked before
the game folder is created, and an empty leftover folder is reused.

CD key check: every file one installation writes carries the same header
serial, and the host drops all of a nation's orders ("CD key violation ...
Your orders have not been executed") when (a) the nation's serial changes from
the one it has been using, or (b) two nations' files of one turn share a serial
but not the `compnbr` (one CD key on two installations; the GUI writes one
compnbr per session). So `dom init` and `dom write` keep the serial the nation's
order files already carry (`.2h`, `.2h.orig`, `.2h.bak`), give a nation's first
file a per-nation serial (the turn file's plus the nation id), and take the
compnbr of another nation's order file of this turn with the same serial;
`--keep-serial` leaves the file as built (byte-identical to the GUI). `dom game
host` and `dom game dryrun` report any violation under `cd_key_violations`
(RE_LOG E19, E30).

### A game on a server

In a game hosted elsewhere only your own turn file arrives and only your order
file leaves; there is no host log, so the only word on what happened to your
orders is the next turn file. Reading and writing work as in a local game.
What differs:

- **Serial.** The server's turn file carries the server's serial, not your
  installation's. If the game itself has written this nation's order file
  once, `dom init` and `dom write` keep its serial. If not, give it once with
  `--serial N` or `$DOM6_SERIAL` (the first header number of any order or
  pretender file the game wrote on this machine; the pretender files in
  `newlords/` are tried by themselves). Without it the CLI stops with
  `SERIAL_UNKNOWN` rather than invent one. A local game is not affected.
- **Password.** `dom pretender build ... --password-env NAME` (or
  `--password-file PATH`) protects a pretender; `dom pretender password
  <file>` sets, clears (`--clear`) or reports it. The password is read from
  an environment variable or a file, never from the command line, and no
  command prints it: `password_set` says whether one is there (`pretender
  show`, `game status`), and `dom re tree` shows `<set>`. Order files copy it
  from the turn file. Without a password anybody on the server can open the
  position.
- **Whole files.** An order file is written to a temporary file and renamed,
  so nothing ever reads half of one. A turn file that fails its checksum
  (still being written, or a download that broke off) gives `TRN_INCOMPLETE`
  (exit code 6): wait and read it again.
- **Download and upload: `dom net`.** The CLI talks to the server itself
  (`--server host:port`, the address the game's "connect to server" screen
  takes):

  | command | what it does |
  |---|---|
  | `dom net status --server H:P` | game, state (`running`, `hosting`, `over`), turn, turn key, timer, per nation: controller (`human`, `defeated` ...), orders `none` / `unfinished` / `ended`; `waiting_for`. A finished game (`over`) still hands out its last turn to `dom net fetch` |
  | `dom net fetch --server H:P --nation mid_ulm --out <game folder>` | downloads `<nation>.trn`, checks it, replaces the old one. `--if-newer` skips it when the folder holds this turn |
  | `dom net submit --server H:P --file <game folder>/mid_ulm.2h` | uploads the order file, then reads the status: `acknowledged` true means the server counts it |
  | `dom net pretender --server H:P --file <pretender>.2h` | uploads a pretender while the game waits for them |

  A protected nation needs `--password-env NAME` or `--password-file PATH`
  for `fetch` and `submit`. The password crosses the network as plain text
  (the game does the same): use one that is used nowhere else. Errors:
  `NET_UNREACHABLE`, `NET_TIMEOUT`, `NET_LOST`, `NET_PROTOCOL` (exit code 7:
  try again later), `WRONG_PASSWORD`, `ORDERS_REFUSED`, `STALE_ORDERS` (the
  file is for another turn than the server's; nothing is sent) (exit code 5).
  For a game server the map files are not downloaded: copy them into the
  game folder once.

  **A game on Illwinter's lobby** has no address of its own. Give
  `--lobby GAME` (the game's name in the lobby) in place of `--server`, and
  the game's lobby password with `--lobby-password-env NAME` or
  `--lobby-password-file PATH` (it is needed on every connection). `status`,
  `fetch` and `submit` work as above; `dom net maps --lobby GAME --out
  <game folder>` downloads the map files (`--images` adds the pictures,
  tens of MB, which the CLI does not need). The lobby wants this
  installation's serial: it is read from the game's own files, or given
  with `--serial N` / `$DOM6_SERIAL`. More errors: `NO_SUCH_GAME`,
  `LOBBY_REFUSED` (lobby password), `NET_HOSTING` (try again in a minute).
  A pretender is uploaded from the game, not by the CLI.

Headless runs pass `--nocrashbox`, so a host that aborts exits instead of
waiting on a dialog. Runs of one install share its `log.txt`, so only one may
run at a time; experiments can use a private copy of the install
(`DOM6_EXE=<copy>\Dominions6.exe`): it logs next to itself and does not collide
with the player's games (`tools/oracle/`, RE_LOG E19).
Cheat detection stays on (`--no-cheat-detection` turns it off): a host
warning such as "unexplainable increase of wealth (gold 300 ...)" means the
writer's treasury mirror differs from the host's accounting and is reported
by `dom game host` as `cheat_warnings`.

### Pretender design: `dom pretender`

Before a game exists; none of these needs a turn file. Rules (game manual
4.1, checked against the design screen, RE_LOG E47): 450 points, plus
150 for a dormant god (arrives after about a year) or 350 for an imprisoned
one (about three years). A path level above the form's own costs 8 for the
first, 16 for the second, 24 ...; a new path costs the form's `new_path`
price, then 16, 24 ... Dominion above the form's start costs 7, 14, 21 ...
A scale step costs 40 on the good side and gives 40 on the bad side, usually
two steps each way (nation and form limits move that); temperature gives
points only away from the nation's preferred value, three steps at most.
Bless points: one per path level above 1, plus the nation's bonus; an effect
costs the path levels it needs (`dom static bless`).

| command | what you get |
|---|---|
| `pretender options --nation N` | the forms the nation may pick: `cost` (`?` = no price known yet: pick another form), `cheaper_by`, `new_path`, `start_dom`, the form's own paths, hp, notes (immobile, immortal, scale limits), the nation's rules (scale limits, preferred temperature, extra bless points) and `sacred`: its sacred troops by where they come from (every fort, capital only, summons with their research level, free arrivals) and its priests with holy level. `--nation` takes an id, a file name (`mid_ulm`) or `MA Ulm` in every `pretender` command |
| `pretender sacred --nation N [--priests] [--any-nation]` | where the nation's sacred units come from, one row each: `recruit` (every fort, capital only, a terrain, hero) with the holy cost, `summon` with the spell, the research level that opens it (`Conj 5`), the caster paths and gems and the number per casting, `battle summon`, and `free` (arrives without an order: trained in a temple, appears at battle start ...). The same in short is the `sacred` block of `pretender options`. From the data tables: a sacred unit that only an event or another summon brings is not listed |
| `pretender bless --paths E6S4 [--nation N]` | the bless points of those paths and every effect they can buy |
| `pretender show <file.2h>` | a pretender file as a design: form, paths, dominion, scales, awake state, bless picks, and the point breakdown (`left_for_form` = what the rest leaves for the form's price) |

| `pretender check --nation N --form <id or name> --paths S3N3G2B3 --dominion 5 --scales "Order 2, Sloth 1, Heat 3" --awake dormant --bless "Undying, 2x Resilient"` | prices the design and says whether it is legal. `errors`: `DESIGN_OVER_BUDGET`, `SCALE_LIMIT`, `DOMINION_RANGE`, `BLESS_PATH_TOO_LOW`, `BLESS_SCALE_REQ`, `BLESS_NOT_STACKABLE`, `BLESS_POINTS_OVER`, `FORM_NOT_FOR_NATION`, `PRISON_LIMIT`; `notes`: unspent points, incarnate effects that wait for a dormant or imprisoned god. `--paths` are final levels (the form's own paths are kept). `design_json` is the design in a form `--file` takes back; `--file` also takes a pretender `.2h` |

The prices reproduce the design screen's "points left" on the user's files
(3, 153 and 353 for one design awake, dormant and imprisoned). Form prices
come from the game's own log (`constraints/data/measured/pretender_forms.json`);
a form without one shows `?`.

`pretender build <the same arguments as check> --out <file.2h>` checks the
design and, when it is legal, writes the pretender file (and the design as
`<file>.json` next to it); an illegal design writes nothing
(`DESIGN_NOT_LEGAL`). `dom game new --pretender <file>` takes the result.
Every form can be written: the game itself adds a form's mount, second
shape and starting item when it loads the file (host probe, RE_LOG E48).

## Reverse-engineering commands

`dom re tree <file>` prints the parse tree, `dom re diff <a> <b>` the changed
spans with their fields, `dom re roundtrip <file|dir>` checks byte-exact
serialization, `dom re verify <file>` the checksum. `tools/diffmap.py`,
`tools/map2h.py` and `tools/replay_snaps.py` work on the snapshot corpus.
