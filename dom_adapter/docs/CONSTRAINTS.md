# Order constraints: where things stand (2026-11-10)

The handoff for whoever works on `src/dom_adapter/constraints/` next. What it
is, what the game has confirmed, what is still a guess, and how to turn a guess
into a confirmed rule. The catalogue of rules is generated into `RULES.md`;
the experiments are in `RE_LOG.md` (E18 to E21); the open questions in
`DIFF_TODO.md`. The plan this was built from is
`plans/4. 2026-11-08. Constraints module.md` (option "1 + 4b": data tables and the
manual, confirmed by headless host experiments, exe-extracted tables later).

## What the module is for

The CLI writes `.2h` files the host accepts, but the host then re-checks every
order against its own state and silently drops the illegal ones, and with
cheat detection on, every price the writer gets wrong is logged as cheating.
The constraints module mirrors the game's legality before the file is written,
so an LLM player learns in advance what will be accepted, and so the writer
charges what the host charges.

Two layers, one entry point:

- `knowledge/` holds facts about the game, each with evidence and provenance:
  prices (`prices.py`), fort ladders (`forts.py`), where a unit can be
  recruited (`recruitment.py`, from the manual's nation chapter), rituals
  (`spells.py`), map distances (`geography.py`), border crossings
  (`borders.py`), nation attributes (`nation_attrs.py`), the manual's tables
  (`manual.py`), and host measurements (`measured.py`, reading
  `data/measured/*.json`).
- `rules/` holds small registered predicates: `structural`, `movement`,
  `recruit`, `buildings`, `prophet`, `research`, `rituals`, `forge`,
  `items_gems`, `units`, `battle`, `nation`. Each is `@rule(kinds, codes,
  severity, evidence, group, sources)` on a function `(order, ctx) -> Finding |
  list | None`.
- `check_order(order, Context(gs, od))` in `engine.py` runs the rules for the
  order's kind, group by group (structural 0, ownership 5, state 10, advisory
  20), and stops after a group that produced an error. `orders/validate.py`
  is a thin wrapper that keeps the old `Problem` name and replays the ledger
  through the `Editor`; `affordances.py` runs the same rules on synthetic
  orders for `show recruitable|buildable|castable`.
- `Context` derives facts once per check: own provinces, `facts(pid)` (owner,
  fort type, temple, lab, unrest, terrain, sites, capital, under construction,
  neighbours), commanders with magic paths, prophet and pretender flags,
  treasury net of the pending ledger, map graph.

## The evidence policy (a user decision)

Every rule and every fact carries `confirmed`, `hypothesis` or `unknown`. A
finding blocks only when its rule declares `error` **and** the weakest
evidence it rests on is `confirmed`; otherwise it is a warning. `--strict`
(on `order`, `orders apply`, `validate`, `write`) promotes hypothesis
findings to errors; `--allow-unconfirmed` lets unconfirmed order kinds through.
Evidence lives on facts too: a confirmed rule still warns for a price nobody
has measured for this nation. The resolution order for prices is: measured
JSON, then a decoded nation attribute or the manual's nation chapter (the two
agreeing counts as confirmed), then the inspector CSV, then the manual
default.

A fourth level, `policy` (user decision 2026-11-09), marks a rule the CLI
enforces on purpose whatever the game allows; it always blocks, like
`confirmed`. Two exist: `RECRUIT_MAGE_NEEDS_LAB` (a mage only where there is a
laboratory) and `RECRUIT_SACRED_NEEDS_TEMPLE` (a sacred unit, every priest
included, only where there is a temple). Their messages say "this CLI ...",
never what the game does.

Consequence for a future session: a new rule ships as `HYPOTHESIS`, gets a
host probe, and is flipped to `CONFIRMED` in the decorator or per finding,
with the measurement recorded in `data/measured/` and the experiment in
`RE_LOG.md`. Never flip evidence without a host observation or a GUI diff.

## What the host has confirmed (E13, E19, E20, E21, E26, E27, E31, E32, E33)

- Research, rituals and forging are rejected without a lab; research by a
  non-mage and a ritual without the path are rejected; a second prophet and
  the pretender as prophet are rejected. (The lab bit, prophet bit and magic
  path bytes of the file format were confirmed on the way.)
- Recruits in the wrong place are thrown out of the queue: capital-only units
  outside the capital, fort-list units in provinces without a fort, no-fort
  units in forts. The host logs these as `illegal com|unit: <name> in que
  <province>`; `dom game host` reports them as `illegal_recruits`.
- Ind's prices: temple 300, lab 600, Palisades 1000. Rituals cost exactly the
  gems written (a spell's listed cost is the minimum; a family of rituals,
  Astral Projection among them, takes extra gems for extra duration). Forge
  costs are per item and the inspector formula is wrong for some (Blacksteel
  Sword 2, Smasher 5).
- Commander points (E27): 1 a month plus the fort's bonus (no fort and
  Palisades 1, Citadel capitals 3); the province stores the rest while a
  commander waits (land `com_points_stored`), and a waiting commander stays in
  the queue. A mage the points cannot pay this month is dropped where there is
  no laboratory and waits where there is one; a commander without magic waits
  either way (probe on cc35 t28). Emptying a queue zeroes the counters (GUI
  t21_41 -> t21_42; the writer does the same).
- A feebleminded mage's research is rejected (cc35 T25; affliction bit
  0x2000000 of the unit's u64 affliction mask, E27). Magic beings given to a
  commander without magic leadership are left unled (cc35 T25).
- `claim_throne` 69, `call_god` 14, `reanimate_warriors` 23 are executed
  (cc35); a claim by a non-claimant outside a throne province is rejected
  (E27). A Palisades upgrades to a Fortress for 600 (E27). A two-hop sneak
  moves its first hop and keeps sneaking (E27).
- River borders (flag 2) and impassable borders (36 = 4 + 32) stop walking
  armies and sneaking scouts; rivers freeze at Cold +1 on both sides (the
  third province scale stores cold as positive). The season adds to the
  stored scale: turn N is carried out in month N mod 12 from Early Spring,
  winter +1 cold, summer +1 heat, caves none (E29). Replayed against the
  host (`tools/check_borders.py`): ai40 14/14 open crossings crossed; cc20
  25/25 blocked stayed, 10/11 open crossed (the 11th lost a battle at the
  destination and fell back), and one turn-1 scout crossed a [2, 0] river in
  Spring (unexplained). `--via` names this month's stop.
- Multi-turn moves (E40): the host routes. The file names this month's stop
  (parameter) and the destination (param2); after each month the host writes
  the next stop itself, as far as the army's map move reaches, also after a
  first stop that led away. A stop or a plain move that is not next door is
  executed when the map move covers it (3 -> 8, two provinces, map move 16)
  and is an `invalid host_order 1` when it does not (3 -> 12). The CLI fills
  the stop with the neighbour on the shortest way (`knowledge/routes.py`).
- Cave entrances between planes are ordinary neighbours for a move (E26: two
  Abbots ordered 35 -> 93 on van3 fought in 93; the control move 35 -> 94 was
  an invalid host_order 1). The turn file's per-province neighbour list holds
  them; `load_game` adds them to the map adjacency, so `NOT_ADJACENT`,
  ritual range, the brief's frontier and `show province` see them.
- ai40 (E29): order code 47 ("attack_province" in a published table) is neither a storm nor a sortie; the host
  reverts it to defend. The CLI no longer has the order: moving into a foreign province is the attack
  (the manual's `move` row and the command's help say so), storm castle is 31 and break siege 32 (E31). Capital-only
  commanders the manual lists go to the commander queue (the troop queue lost
  them). An order the file cannot take (a sixth squad) is refused when it is
  recorded. `GEMS_NEED_LAB` is a warning whatever the lab bit says (the host
  gives the gems). Independents a province's population type offers raise no
  `NOT_NATIONAL` (measured `poptypes.json`, or named by the population type).
  A new squad gets attack, no target, box, position (0, 0); the game shows `<set order>` for it (E43).
- Siege and special orders (E31, ea_diff_game t15/t18/t23): `storm_castle` 31 storms and takes a breached fort,
  `break_siege` 32 sorties, `demolish_fort` 44 / `demolish_lab` 45 remove the building within the month (before
  that month's research and recruitment), `empower` 5 raises the path (the host trusts the gem debit and does
  not check the pool), `blood_hunt` 8 repeats monthly and works for any commander, `seduce` 72 picks its own
  victim. Rejected by the host: storm where there is no enemy fort to storm (`STORM_NO_ENEMY_FORT`), empower
  without a laboratory (`EMPOWER_NEEDS_LAB`), blood hunt outside own land (`NOT_OWN_PROVINCE`), seduce in own
  land (`SEDUCE_OWN_PROVINCE`). Read back as defend without effect, which the CLI also blocks: break siege
  without a siege (`NOT_BESIEGED`), demolition of a missing building (`NO_FORT`, `NO_LAB`) or of a besieged
  fort (`DEMOLISH_UNDER_SIEGE`). A build order carried over from an earlier month is not refunded when
  replaced (the host flags the refund as unexplained wealth).
- Stealth and covert orders (E32, no GUI diffs): a sneak is rejected for a commander that is not stealthy and
  for one leading units that are not (`NOT_STEALTHY`, `SNEAK_WITH_TROOPS`); `hide` 74 stays on a scout and is
  rejected on a plain commander; `assassinate` 48 makes an assassin hidden in foreign land attempt a random
  commander and is rejected in own land (`ASSASSINATE_OWN_PROVINCE`); `auto_search` 85 searches the mage's
  province and walks it on, and does nothing for a commander without magic (`AUTO_SEARCH_NEEDS_MAGE`).
- Independent and site recruits (E33): a province offers exactly the troops and commanders of its population
  type (`data/poptype_recruits.json`, the executable's table; 24 types swept on the host with every unit id,
  no disagreement), plus its sites' recruits; anything else is `illegal unit|com ... in que`. Independent
  commanders must go to the commander queue although the unit data does not mark them. The commander queue
  holds 10 entries, a troop queue of 300 aborts the hosting (`RECRUIT_QUEUE_FULL`).
- A commander with a negative location (an imprisoned pretender at -7) has
  every order rejected: `COMMANDER_NOT_ON_MAP`.
- Writer facts found by the probes: a fort order must mark the province
  `under_construction` or the host aborts; the host's CD key check drops all of
  a nation's orders when its serial changes or when two nations' files of a turn
  share a serial but not the compnbr (E19, E30: the CLI keeps the nation's serial,
  a per-nation one for a first file, and aligns the compnbr); headless runs need
  `--nocrashbox`.

## What ulm60 added (plan 16, E41-E42)

Not host probes: a played game, the manual, the data files and the user's
readings of the game screen.

- Afflictions: a feeble-minded commander has no usable paths (research,
  rituals, forging, magic and undead leadership); confirmed by T69-T70. Mute
  stays a hypothesis.
- Sea: `MOVE_INTO_SEA` (error for the commander, warning for troops over its
  Gift of Water Breathing), `MOVE_ONTO_LAND`, `UNDERWATER_BATTLE`
  (`knowledge/sea.py`; T34 host rejections).
- Sieges: besieged in an own fort, only recruiting stops; besieging,
  `FORT_ENEMY_HELD` for research, rituals, forging, site search and recruits.
- Thrones: land `throne_level` (low 3 bits) and the claiming nation, settings
  `unk4` = points to win; confirmed against the GUI for ulm60 (E42).
  `NO_THRONE_HERE` is confirmed.
- Forge: list price minus the forger's and carried items' bonus, spread over
  the two paths, 20% national rebate (E41, screen readings). The host's cheat
  line is not a price oracle.
- Global enchantments (E51): `GLOBAL_ALREADY_UP` (confirmed over our own: the
  second cast replaced the first and the gems were gone; over another
  nation's it is the manual's contest, hypothesis), `GLOBAL_SLOTS_FULL` (5
  assumed, the game setting is not decoded), `GLOBAL_NO_EXTRA_GEMS` (a note
  from the manual's dispel mechanics). All warnings.
- `ASTRAL_CORD_RISK`: always a warning (the spells whose game text names the
  cord). `SPELL_NOT_KNOWN` also on battle scripts.
- Judged over the whole list, not per order: `STORM_ALONE`,
  `SQUAD_MORALE_PENALTY` (`orders/validate.py`,
  `orders/apply.py`). A new order is checked without the pending order it
  replaces. `gems` replaces per commander and path.
- `GEMS_NEED_LAB` is a one-line note (the host carries it out);
  `RESEARCH_DUPLICATE` is confirmed; `transfer --squad I` with a free index
  makes a new squad, so `NO_SUCH_SQUAD` is left for indices outside 0-4.

## What is still a hypothesis, and the experiment that would settle it

| Area | Hypothesis | Experiment |
|---|---|---|
| Commander points of Fortress and Castle | 2 a month (manual table); Palisades and Citadel measured | queue a 2-point commander at a Fortress |
| Fort upgrades beyond the Fortress, other ladders | the manual's tier prices; non-standard ladders on the same tiers by name | upgrade a Fortress, and a city or giant fort |
| Leadership | unit data + paths (+10/level, astral +20, death +50 undead) + items; experience not counted; units counted one each | transfer just over a commander's computed leadership and read the battle setup |
| Besieged (X7) | derived, not a field: the fort's owner differs from the province's owner (`facts.besieged` / `besieging`); the host's storm and sortie agree with it (E31) | a siege where the besieger does not hold the province, if such a state exists |
| `STORM_WALLS_UP` | Storm Castle is offered only with the walls at 0 (manual) | storm in a siege's first months |
| Empower, first level | 50 gems (manual, user); the host's cheat line said 25 (E31) | one GUI reading of the cost for a path the mage lacks |
| `ASSASSIN_NO_ABILITY` | only units with the `assassin` perk can (user, unit data) | order 48 from a scout hidden in foreign land |
| Auto Search's walk | the mage goes on to unsearched own provinces and keeps the order (user); two of three arrived on defend (E32) | follow one mage for several months |
| `SEDUCE_NO_ABILITY`, dream seduction, corruption | only units with `seduce` get order 72; `succubus` and `corrupt` units may use other codes | seduce by a plain scout hidden in foreign land; a succubus snapshot |
| Blood hunt odds | the manual's three checks, population = stored value x 10 | many hunts with known levels (E31: Blood 4 caught 12, above d6 + level) |
| Prices for other nations (X9) | attributes 133/134 hold temple and lab prices, 354 the first fort | needs pretender files for ~9 nations (user) |
| Forge costs | the exe holds per-item modifiers (4b) | sweep with the price probe or extract the table |
| Recruit `liberal` flag | 1 on wrong-place drops (E19), 0 on every mage-without-lab drop (cc35, E27) | compare more lines |
| Mercenary surcharge for other nations | attribute 271 (#merccost) is the percent added to the asking price (Muspelheim +25 measured, E30); bids compete as bid x price / ask | a GUI asking price for a +50 or +100 nation (Asphodel, Ashen Ermor) |
| `COMPANY_HIRED` | a company under contract takes no bids | bid on a hired company in a probe |
| `claim_throne` conditions one by one | throne in the province, own province, pretender/prophet/H3 (manual 9.3.2) | probe each condition alone |
| Research above level 4, magic scale | 50 x 2^level; +1 research per Magic step (user; cc35 fits) | `tools/check_research.py` on a longer game |

## How to run a probe safely

`oracle/experiment.py` (`Experiment(name, base, scratch_root, nations)`):
`setup()`, `orders(nation, orders, gold_override=, gems_override=)`,
`end_turn(nation)`, `run()` returns the host result with cheat lines,
rejections and dropped recruits; `record()` appends to
`tests/fixtures/oracle/raw/*.json`; `tools/oracle/promote.py` turns reviewed
entries into `data/measured/`. `tools/oracle/exp_phase1.py` is the worked
example (E19).

- Run on a **private copy of the install** (`DOM6_EXE=<copy>\Dominions6.exe`):
  runs of one install share `log.txt`, and the user plays dom_agent games on
  the real install at the same time. `game_running()` only refuses a process
  from the same install.
- Price probe: write the order, keep the treasury (the harness inflates it
  first so the writer does not refuse), host, read the cheat line: the gold or
  gem delta is the host's price. Cleared queues shift the gold line by the
  refunds, so measure against a baseline host.
- The game tests (`pytest -m game`) reproduce E13 and E19 on scratch copies
  and skip without the exe or the van3 corpus.

## Where the data comes from

- `data/manual_nations.json`: every nation's recruit list from the game
  manual (`tools/extract_manual_nations.py`): gold, resources, Rec points,
  commander flag, the location phrase ("can only be recruited in the
  capital", "forts", 36 phrases in `recruitment.PHRASES`), the temple, lab and
  fort prices where the manual names them.
- `data/forts.json`, `data/buildings.json`: the manual's fort tiers and
  building defaults with their exceptions.
- `data/measured/prices.json`, `host_matrix.json`, `recruit.json`,
  `format_bits.json`: host observations with experiment, date and log excerpt.
- The inspector CSVs through `staticdata/loader.py` for everything else.

## What the LLM sees

`show recruitable <province>`, `show buildable <cnr>`, `show castable <cnr>`
run the rules on synthetic orders and return `status` (ok, suspect, blocked),
`blocked_by`, `warnings`, prices with their evidence. `order --check` and
`orders apply --check` validate without recording. `rules` lists the
registry. Findings carry `evidence` and `rule` in the envelope. When the
harness hosts (dom_agent, `domplay run --host headless`), each seat's next
turn message starts with the host's verdicts on its own orders (rejected
orders with the order as written, recruits thrown out, treasury corrections),
built from `dom game host`'s `rejected_orders` and `illegal_recruits`
(`oracle/verdict.py`).

## Conventions to keep

- One rule, one code (or a small fixed tuple); a rule never imports
  `orders/apply.py`; the writer takes every price from `knowledge/prices.py`.
- A new confirmed fact gets: the measured entry, the RE_LOG paragraph, the
  evidence flip, a test (golden replay in `tests/test_orders.py` must stay
  green: a new error on a GUI-accepted order means the rule is wrong), and
  `tools/gen_rules_doc.py` to regenerate `RULES.md`.
- Nothing here is committed by the session; the user decides commits.
