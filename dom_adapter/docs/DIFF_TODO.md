# Controlled-diff backlog

What is still worth capturing or probing, and what is deliberately left alone. A GUI capture: open the
nation, do one action, "save and quit", `.\tools\snap.ps1 <label> -Game <game> -SaveRoot <dir>` (it prints the
folder it copied and warns when nothing changed), one note line in `corpus/snaps/<game>/tNN_notes.txt`. Compare
the GUI's `.2h` with the file `synthesize_2h(trn)` builds, not with an older "base" folder. A host probe:
`tools/oracle/exp_*.py` on a private install copy. Findings go to `docs/RE_LOG.md`.

## GUI captures still wanted (the user)

| Action | Needs | Why |
|---|---|---|
| Bless screen: which nations' blesses it shows, and your own effect list | a late turn of ulm60 or ai40 | confirms the effect ids (E45) and gives the turn to search for the "bless known" flag; until then `show bless --nation` shows a bless from first contact |
| Pretender tool saves: one base design and one-change variants (dominion, a scale, dormant, imprisoned, a path, a new path, a bless effect, the same effect twice), each with ctrl+s, ctrl+shift+s and the "points left" number | the pretender creation tool, no mods | decodes the pretender file for `dom pretender build` and checks every design-point price (plan 17, part B) |
| Corpse count of a province as a necromancer sees it | a nation with corpse-sensing commanders, a province after a battle and under a population-killing dominion | which of land `unk_b1` / `unk_b2` (or the sum) is the game's corpse number (E50) |
| Defend Castle picked by hand | a commander with another order inside an own fort | the host writes 73 on arrival, the GUI's cancel wrote 0; which does the menu write (E31) |
| Empower a path the mage lacks: the cost the GUI lists | a mage in a lab province | manual and user say 50, the host's cheat line said 25 (E31) |
| A turn opened and saved untouched | any turn | settles two `dom init` differences: research (4) on fresh mages, and 8 in the land field `throne_level` on some provinces (E31; E42: the throne level is the low 3 bits, 8 / 128 / 256 are other flags, still unnamed) |
| Dream seduction (succubus), corruption | a succubus or corruptor hidden in an enemy province | may share seduce's 72 or have codes of their own |
| Reanimate ghouls, soulless, horsemen, lictors (21, 22, 24, 25) | a nation whose priests offer them (Ermor, C'tis) | codes from the published table only |
| Uprising / incite unrest (34) | a province where the option exists | code from the published table only |
| Declare war | the diplomacy screen | kind 3 is host-probed (E22), the GUI's text is not captured |
| Enter site | a province with an enterable site | no code known |
| Change the amount of a mercenary bid; the lowest renewal bid | a bid in the file; an own company in its last month | the writer refunds and re-debits (E30); 49 and 50 renewed a company asking 99 |
| Recruit prices of commanders, read off the GUI | any recruit screen (e.g. Commander in Kishia, Abbot Magus Supreme 470) | the formula is a hypothesis for commanders; the host's cheat line does not report recruits (E33) |
| The `repeat` checkbox of a recruitment queue | one snapshot toggling only it | not decoded |
| Change Shape on a commander (e.g. a dragon pretender), saved untouched otherwise | any shapechanger | the CLI writes only the unit's monster number and the host takes it (E52); does the game's button change more (hit points, items, a flag)? Also: the paths a dragon shape casts with (unit data: all paths -2, own paths +1; the Carrion Wyrm's screen shows D5 N5 in both shapes), e.g. the ritual list of a dragon with a third path |
| A teleport-style movement ritual | the research | ritual targets |
| The F6 screen with a global up; the "max global enchantments" game setting | any game with a global | where the turn file keeps the slot limit (the CLI assumes 5, E51) and the extra gems of a global |
| One province's scales, read off the GUI | any province | all six store their second pole as positive (E20, E27, E34 from data); a GUI read would make the other four host-confirmed |
| PD raised past level 30 | gold | the price is GUI-measured to 30 only |

## Host probes still wanted (no GUI needed)

- `STORM_WALLS_UP`: storm castle while the walls still stand (a siege in its first months).
- `ASSASSIN_NO_ABILITY`, `SEDUCE_NO_ABILITY`: order 48 / 72 from a plain scout hidden in foreign land.
- Whether a commander on order 0 inside a besieged fort repairs the walls as one on 73 does.
- Auto Search (85): why two of three mages arrived on defend in a province not yet searched (E32).
- More population types: `tools/oracle/exp_e33.py` on any game folder (24 of 82 are host-checked); the
  transcribed table against the original `vanilla.dm` once it is in `corpus/dl/dom6browser/`; site recruit ids
  (169 sites offer recruits, five were checked and Merman Village's were wrong).
- Commander points of a Fortress and a Castle (manual: 2 a month).
- `claim_throne` conditions one by one; a claim by a level-3 priest.
- `COMPANY_HIRED`: a bid on a company under contract.
- Research cost above level 4 and the research difficulty option (`tools/check_research.py` on a longer game).
- The Holy limit for a nation without attribute 427 (needs five or more temples).

- Map move against terrain: mostly done (E44, E54). Real map move = data + 2 for a commander - armor encumbrance,
  less with old age (user, game screen). E44's misfits came from pricing the ways with the map file's terrain, which
  has no forests on a random map; with the real terrain (E54) and `snowmove` the manual's table (plains 3, forest 5,
  waste 5, highlands 6, swamp 7, Mountains 3, snow +1, enemy +4) fits every sure mover of the Muspelheim,
  Arcoscephale and Ulm probes (`constraints/knowledge/mapmove.py`, still not used for orders). Open: mounted
  commanders (Black Lord: 10 by the formula, made a way of 18) and unit types with an old-scale data value (Master
  Smith); a few old or afflicted movers one point off; waste, highlands and swamp seen only refusing; caves, flying
  and survival not measured. Next: a probe aimed at those, then wire the table into multi-turn moves; until then
  the CLI stops next door on a long way, which costs a fast army a month.
- Terrain bits not decoded (E54): `terrain_cur` 61 / 62 on most seen land, 37, 35, 40, 59; whether bit 3 really is
  Freshwater (38-63% of a random map); a handful of provinces named as the game screen names them would settle it.
- Long routes: the host answered "no way" (order 0, the destination kept in param2) to a move 31 -> 39, three
  provinces off by independent 37, and to one nine provinces off, and routed moves four to eight provinces off
  (E44 `far`; ulm60 T57: eight off refused, six routed). What makes a way too long or closed to the host is not known.

## In the files, not understood

- Order codes the host leaves in turn files: **51** (van3: Bhattara the Bishop Vicomte in 33 for 52 turns; the
  province gains a few units each turn), **50** and **76** (one commander each, other authors' files).
- `dom init` keeps a dead hero the GUI's saved file drops (ea_diff_game t13, Eurybated, hp -11 at location -7).
  Which dead units the GUI drops, and whether the host cares.
- The host's `illegal com|unit ... (liberal L, ...)`: 1 on wrong-place drops, 0 on mage-without-lab drops.
- Research queue: the second half of the 20-slot array.
- Land counters `unk_a0`, `unk_d1`, `unk_d2` (all go to 0 when the GUI empties a recruitment queue).
- Commander `unk_146/unk_148` (hero related?) and unit `unk_40` (experience?).
- Calling-god progress (about 50 priest-level points, manual 4.1.7.2): the field is not found.
- Border flag 16 (101 times in 16 random maps): crossed like an ordinary border in cc35.
- Relation codes: the positive values (independents 9..21, 5 after an attack, 12 at war) and a pact's countdown.
- The 10 x i32 block before the messages (hall of fame?); the statistics rows' other values.
- Battles: the GUI's kill columns against `show battle`; counts of 256 or more of one type; squad battle orders 0
  and 4; the replay data before the unit list; ticks per round.
- Leadership (units counted one each or by size, experience), mute, starving: the rules, not the format.

## Not available in Dominions 6 (do not request again)

- Province tax rate.
- Rename province.
- Reinvigorate as a separate order.
- Retire / disband a unit (only "to garrison").
- Remove or lower province defence (the GUI only raises it; user).
- Demolish temple (only fort and laboratory; manual).
- Alchemy as an order (the GUI edits the gem pools on the spot; user).

## Closed by decision (do not propose again)

- **Building prices by diff** (fort, laboratory, temple for further nations). The standard prices the user gave
  are what the CLI uses; the national exceptions are too many to diff one by one. If completeness is wanted it is
  a per-nation table, not more snapshots.
- **`attack_province` (47)**: refuted (ai40, E29: neither a storm nor a sortie; the host reverts it to defend).
  Storm castle is 31 and break siege 32 (E31). Nothing left to capture; the order kind was removed from the CLI
  (its name invited a try), and `move` says that moving into a foreign province is the attack.
- **Parsing the host's debug log for battles** (plan 7 tiers B and C): the battle report is built from the turn
  file alone (E28).
- **Thrones** (E42): claims and points to win are confirmed against the GUI (ulm60 T75). Open: whether kingdom
  `unk_a8` counts points or thrones (needs a level 2 claim), and the 8 / 128 / 256 flags in `throne_level`.
- **Forge prices from the game screen** (the host does not price a forge, E41): the cost table above level 3
  (code 25/40/60/80, manual 20/30/40/55/70), an odd forge bonus on a two-path item, the rebate's rounding and order,
  the lowest price, the percent forge bonus, site bonuses.

## Captured (for reference)

- van3, turns 7 and 21: move (1 and 2 hops), sneak, patrol, research, search, preach, pillage, rituals (plain,
  province target, monthly), forge, build temple / lab / fort, recruit and unrecruit, PD, research queue, items
  and gems (lab, commander, between commanders), alchemy, squads (transfer, split, merge, garrison), formation,
  placement, battle orders and targets, script, conservative gems, mercenary bid, message, gifts, NAP, rename
  commander, end turn (E12).
- ea_diff_game: mercenary bids, cancel, renewal (t10, t13, E30); blood hunt (t15), seduce (t18), storm castle,
  break siege, demolish fort and lab, a cancelled move, empower (t23, one cumulative snapshot, E31).
- ea_diff_game t24/t25: "Advance and cast spells" (E39); two multi-turn moves and the turn the host made of them
  (E40).
- Settled without a GUI diff, by host probe: multi-turn move variants (E40), become_prophet, claim_throne, call_god, reanimate_warriors (E19,
  E27), nap accept / decline (E22), assassinate, hide, auto search (E32), independent and site recruits (E33).
