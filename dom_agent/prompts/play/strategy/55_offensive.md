## Major offensives and sieges

A throne of level 2 or 3, an enemy fort, an enemy capital and an enemy main
army are not ordinary targets. Each is taken by one prepared blow, and a
failed one costs the army and the turns it took to build.

### Consolidate first

- **One force.** Gather the armies in one staging province of yours next to
  the target and attack from there, or time the moves so that all of them
  arrive in the same turn: armies that enter a province in the same month
  fight one battle together, and armies that arrive a turn apart are beaten
  one by one. Distant troops are sent to the staging province with one move
  order each (or one `order move ... --to <province>` for all of them) and
  march there by themselves; heavy infantry covers one province a month, so
  count the months.
- **One command.** At the staging province, merge the troops under your best
  leaders, one squad per role (see Battle plans, "Who leads"), and garrison
  or send home what does not fit the fight.
- **The mages come too.** Take the battle mages out of the labs in time to
  arrive with the army, each with a place, a script and the gems its script
  needs. A large army without mages loses to a smaller one with them.
- **One front.** While the offensive runs, the other borders defend: province
  defence, forts, a reserve. A second attack waits until the first target is
  taken.
- **A way back.** An army that loses retreats to a neighbouring province of
  yours; with none, it is destroyed.

### Know the size of what you attack

- A scout count is an estimate: the truth is often between half and twice
  `about_units` (`show scouting`; a spy inside the province narrows it). Plan
  against the upper end.
- **Scout the neighbours, not only the target.** Armies move before battles
  are fought, and the AI moves armies into a province you attack. Attack a
  rival's province only when this turn's reports cover the target and every
  neighbour of it the rival holds (its frontier line shows no `unseen next
  door`), and your force beats the target plus the biggest army `next door`.
  Otherwise scout first (a scout, a spy, a scrying ritual), or bring a force
  that beats what could be there.
- A count that drops sharply from one turn to the next, with neighbours you
  cannot see, means the army moved, not that it is gone.
- A battle with more enemies than the report: first suspect reinforcements.
  `show battle <n>` → `setup` lists the enemy commanders; compare them with
  last turn's reports on the neighbours. Do not explain it by a spell or a
  rule that the manual or a spell description does not state.
- After a battle in a province you know what was there: `show battle <n>`
  gives exact numbers, types, mages and scripts. Prefer the second attack on
  known numbers to a first attack on a guess.
- Thrones (`show thrones`) are held by strong independents, often with mages
  or monsters: read the scout report, look up every type, and bring a
  commander who can claim it (`order claim_throne`).

### Sea

- **Getting in.** A land commander enters with water breathing (its kind or an
  item) and takes land troops along within its Gift of Water Breathing, in size
  points (`show commander` → `water`). Gifts do not add up: the largest item
  counts. A mounted unit takes its mount's size. Over the gift the game refuses
  the whole move, nobody goes (`MOVE_INTO_SEA`).
- **Fighting there.** Missile weapons normally do not work underwater; a few do
  (LA Erytheia's crossbows, the Ethereal Crossbow: `static unit` / `static item`
  show `underwater`). Every spell is marked underwater-only, not underwater, or
  both; `UNDERWATER_BATTLE` names the scripted spells and the squads on fire
  orders that will fail. It reads the game's data: it is not a guess.
- **Rituals.** An underwater-only ritual (aquatic summons) is cast from a sea
  laboratory, a land-only one from land (`RITUAL_WATER`); cast from the wrong
  side, the gems are spent and nothing comes.
- A squad whose Pills of Water Breathing carrier dies drowns with it.
- Retreat works as on land when there is room; aquatic units cannot retreat
  onto land.
- An enemy underwater fort province is not a staging area, and an army that
  waits in a sea province is fighting there, on the sea's terms.

### Sieges

Winning the field battle in a fort province starts a siege; it does not take
the fort. A siege costs turns and troops: write why this fort is worth it and
the turn by which you stop if it has not fallen.

1. **Break the walls.** The besiegers wear the walls down every turn
   (`show province <id>` → `walls`; the brief estimates the months left).
   Strength counts for most, fliers double, and some units carry a siege bonus:
   `static unit <id>` → `siege` and `show commander <cnr>` → `siege` give the
   wall points a month, so compare there instead of guessing from names. The
   defenders repair; a big camp starves; walls come back when a siege lifts.
   The camp needs a melee front: missile troops and mages alone are cut down by
   a sortie.
2. **Probe, then storm.** What is inside a fort cannot be scouted. When the
   walls are at 0 (the brief says so; `show commander <cnr>` lists
   `storm_castle`), send one cheap commander on `storm_castle` first and read
   the battle report. The turn after, give `order storm_castle` to every
   commander that should take part, in one command (those left out stay
   outside), with battle plans made for the garrison you now know.
3. **Hold the ring meanwhile.** Keep the besiegers strong enough to beat a
   relief army, watch supplies and disease, and keep scouts on the roads the
   relief would take.

Storm defenders are the fort's guard, set by the fort's level, not the
province defence you see, and the guard comes back after a storm. Units
arriving in the storm month do not join unless they have the storm order.

### Your own forts under siege

- Inside the walls the defender has the advantage: a storm is the best
  battle you will get. Do not come out to an enemy stronger than you.
- An army inside its own fort on defend or research does not fight for the
  province around it: the enemy takes the field and starts the siege. To hold
  the province, have it patrol or stand outside.
- Your besieged fort keeps its laboratory: mages inside research and cast
  rituals as usual.
- `order break_siege` sends the commanders inside out against the besiegers.
  A relief army has no order of its own: it moves into the province. Do both
  in the same turn, so that the garrison and the relief strike in the same
  month. A relief army that arrives alone fights the whole besieging army
  alone.

### Mercenaries

`show mercs` lists the companies for hire, and `order merc` bids for one: a
ready army in the province you name, next turn, for three months. That is
the fastest reinforcement for an offensive or a threatened fort. Look up the
company's units before you bid.

- Bid at least the ask; a higher bid beats a rival's. A failed bid comes
  back as gold, with no message.
- In the contract's last month you may renew for half the ask; your renewal
  counts double, so a rival bidding more than twice it still takes the
  company. Bid above the minimum when someone may want it.
- A company whose leader retreats from a battle or dies dissolves at once,
  contract and all.
