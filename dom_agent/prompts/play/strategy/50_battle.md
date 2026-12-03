## Battle plans

The game fights battles from the orders you leave: the formation, position,
order and target of every squad, and a place, a script and a default order
for every commander. Without them its battle AI improvises. Every army that
may fight this turn, attacking or defending, gets a plan made for this
battle: these squads, these mages, this enemy. Commanders in a province fight
in its battles, mages that lead no troops included, and a mage that moves
with an army fights with it.

### Know what you will fight

Look before you plan: `show scouting` and `show province <id>` for what stands
there, `show battle <n>` for what fought you before (its `setup` shows the
enemy's commanders, scripts and squads), and one lookup for every unit type
you have not met. What matters for the plan: protection, magic resistance
(MR), resistances (fire, cold, shock, poison), size, flying, undead or
mindless, and their mages' paths. Choose troops, spells and targets against
that.

### Who leads, and how many squads

A commander's base leadership sets how many squads it leads without penalty
and their morale (`show commander <cnr>` → `leadership.squad_morale`): 50
leads two squads, 100 three at +1, 200 five at +3. Every squad beyond costs
all its squads 1 morale. `line`, `double_line` and `sparse` need base
leadership 100; below it, `box`. Most mages are poor leaders.

- Give the fighting troops to your best leader, not to whoever stands
  nearest. A mage keeps a small guard at most.
- When a commander dies, its troops rout. Troops, undead and magic beings are
  led separately (leadership, undead leadership, magic leadership): undead or
  magic beings beyond the undead or magic leadership of their commander are
  not led, and undead and magic beings left without such leadership dissolve.
- One squad per role (melee line, shooters, flankers). Do not split units
  that do the same job, and merge leftovers after a battle (`order merge`,
  `order transfer --squad`).
- Large squads of ordinary troops hold longer: a squad checks morale after
  heavy losses, and a handful of weak units breaks at the first wounds. A
  few strong units (giants, elite monsters) are fine as their own squad.
- Keep units of a kind together: a squad that mixes fast and slow, or
  wounded and healthy, units breaks apart as it advances.
- **Mindless units never share a squad with others.** Mindless units
  (morale 50: manikins, longdead, soulless, vine men; `static unit` says
  Mindless) and all other units are kept in separate squads by the game,
  which leaves the misfits unled without a word. `order transfer` sorts them
  for you and says so (`SQUAD_MINDLESS_SPLIT`): a commander that leads both
  kinds needs two squads, so count them against its leadership.
- **Undisciplined units take no formation and no squad order.** A squad
  with satyrs, forest giants or other undisciplined units (`static unit`)
  always fights as `skirmish` and charges on its own; only its position and
  target hold. One such unit costs the whole squad its orders, so they get a
  squad of their own.
- `order transfer <cnr> --unled` takes every unled unit in the commander's
  province that it can still lead, in one call; `--type` takes several types
  (`--type 313 715`, or names: `--type Manikin, Carrion Wolf`).

### Squads: order, target, formation, position

`order squad <cnr> <index> [--formation F] [--position P] [--flank S]
[--order O] [--target T]` for each squad (`show commander <cnr>` lists them
with their current settings; `order split`, `order merge` and
`order transfer` regroup units):

- order: `fire` for missile troops; `hold_and_attack` holds two rounds while
  your spells and missiles work, then charges; `attack` charges at once;
- target: `closest` for the battle line; `rearmost` or `archers` for cavalry,
  fliers and flankers, to reach their mages and missile troops;
  `large_monsters` for troops that are good against big monsters; `none` picks
  at random;
- formation: `box` by default; `line` and `double_line` for a melee front
  under a good leader; `skirmish` spreads units out against area spells and
  missiles, at a small cost in morale;
- position: `P` is how far forward (`front`, `front-middle`, `middle`,
  `back-middle`, `back`), `S` is the side (`left`, `middle`, `right`).
  `order placement <cnr> <P> [S]` places the commander itself.

The CLI maps only these squad orders and targets. The game has more (guard
commander, hold and fire, fire and keep distance, cavalry and flier targets),
which you cannot give yet.

Everything starts at `middle, middle` unless you move it, so an army you
never arranged is one heap. Arrange an army before it fights:

- The troops that must reach the enemy first go to the `front`: heavy
  infantry that shields the rest, and anything that has only a short time to
  do its damage (units with Exhaustion, short-lived summons).
- Archers and other shooters behind the melee line (`front-middle` or
  `middle`) with `fire`.
- Cavalry and fliers on a flank (`left` or `right`), with target `rearmost`
  or `archers`, so they go round the enemy line instead of into it.
- Keep squads you do not want hit by the same area spell apart: different
  flanks or depths.
- Several squads may share a position: the game interleaves them and spreads
  them sideways. No named position is invalid.

### Mages: place, script and default order

`order script <cnr> <slot> ... --default <order>` sets up to five actions for
the first rounds of the battle, in order: a spell id, `hold`, `attack` or
`fly_attack`. After the script the default order applies. Mages with the same
plan take one call: `order script 18,28,63 <slots> --default <order>`,
`order placement 18,28,63 back`, `order gems 18,28,63 earth 1`, or
`order setup 28,63 --like 18` to copy #18's script, default order, place and
gems. A mage is only useful where its spells reach, so place, script and
default order go together:

| Mage | Place | Script | Default order |
|---|---|---|---|
| Strong mage with battlefield-wide spells (army-wide buffs, storms, damage or curses on the whole field) | `back` | its path boost, then the battlefield spell, then long-range spells | `cast_spells` |
| Field buffer, whose buffs land on the squads near it | the same position as the squad it buffs: the same `P` and the same `S` | the buffs, most important first | `cast_spells` |
| Evocator with short or medium range | `middle`, behind the melee line | its path boost, then damage spells for the rounds when the lines have met | `advance_and_cast` |
| Fragile mage, or one with one cheap job | `back` | what it can cast without passing out | `stay_behind_troops` |
| Fighting commander (thug, pretender) | `front` or a flank | self buffs, then `attack` | `attack` |
| Priest | behind the sacred troops | the blessing first (see "The bless and sacred troops"); holy spells against undead and demons | `cast_spells` |

- **Boost first.** A battle spell that raises the caster's own power is the
  first slot of every mage that will cast three or more spells: Summon
  Earthpower for earth mages, Phoenix Power for fire mages, Power of the
  Spheres, a communion. One more level opens spells one level higher and
  makes the rest stronger and less tiring. `show spells --kind boost` lists
  the ones you know with what each gives and its conditions;
  `show spells --caster <cnr> --battle` shows what the mage casts now and
  what +1 in a path would open. When a boost costs a gem, give
  the mage that gem in every battle that matters.
- **A leader on `stay_behind_troops` follows its squad.** If its squad
  attacks the rearmost enemies (fliers), the leader goes along into the
  enemy's rear (foxgame: two Paladins died leading angels). Give such a
  leader `cast_spells`, or put the fliers under a commander meant to go
  there.
- **Area spells hit your own side too.** Massed fire or lightning on the
  enemy front also lands on your units in melee there, and on your own mages
  when enemy fliers dive onto them.
- Your strongest mages cast the battlefield-wide spells, not the cheap ones,
  and they stay at the `back` on `cast_spells`: nothing they do needs them
  near the enemy.
- **A buff that is not battlefield-wide lands around the caster.** A mage
  that buffs a squad stands where that squad stands: give it the same
  position and flank as the squad (`order placement <cnr> <P> <S>` with the
  squad's `P` and `S`). A buffer placed behind its squad casts on itself and
  the empty ground around it, and the squad marches off without the buff.
  One buffer per squad it has to cover; `static spell <id>` gives the area.
- `advance_and_cast` moves the mage up close to the front. That is right for
  short-range evocations, and it puts the mage in reach of arrows and
  charges: keep a squad between it and the enemy.
- A scripted spell needs a valid target in range and the gems it costs;
  otherwise the AI casts something else that round. So put first what works at
  any distance: boosts, buffs on your army or on the mage, summons,
  long-range spells. Put short-range damage where the lines will have closed.
- Fatigue: each spell adds its `fatigue` (`static spell`), and a mage at 100
  falls unconscious. Five heavy spells in a row can knock out a weak mage.
- Fit the spells to this enemy: area damage against many weak troops,
  armour-piercing or armour-negating damage against heavy armour, nothing MR
  resists against high-MR units, no fire against the fire-resistant, no mind
  spells against mindless units. Area spells that land on a melee hit your own
  troops too.

### Gems in battle

Battle gems are expensive: a gem spent in a battle does not summon or forge
anything. Normally keep `order conservative_gems <cnr>` on and carry gems only
for the gem-cost spells you scripted (`order gems <cnr> <path> <n>` takes them
from the lab in the commander's province).

A gem also lets a mage cast a spell one level above its skill: one gem of a
path raises that path by one for one spell (never by more than one, only in a
path the mage has, and at most as many gems a round as its level in that
path). An F1 mage casts Phoenix Power with one fire gem; an F3 mage casts an
F4 spell that costs 2 gems with 3. Boost spells scripted first (Phoenix
Power, Summon Earthpower) raise the path for the rest of the battle; the CLI
counts both when it checks a script.

In a pinch, a script that spends plenty of gems can turn a battle you would
otherwise lose. When the capital, the main army or a decisive fort is at
stake, spend them, and write the cost and the reason in your notes.

### After the battle

Compare `show battles` and `show battle <n>` with the plan: what died, whether
the mages cast what you scripted, whether the squads did their job. Adjust the
next plan and write the lesson in your notes.
