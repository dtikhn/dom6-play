## MA Ulm, Forges of Ulm

### The nation in five lines

- The heaviest human infantry in the game, armour-piercing arbalests and good knights, all for 10 gold and a lot
  of resources. Troops carry the early game and the middle game.
- One kind of mage, the smith: earth 2 and fire 1, cheap, recruited in every fort, and the best forger in the
  game. Magic is narrow: earth, a little fire, rare air and astral, nothing else.
- Magic resistance 9 on every soldier and no sacred troops (so the bless hardly matters). Enemy mind magic, armour-negating damage and long
  battles in plate are what beat Ulm.
- Strong early and in the middle game, weak late. Win the wars before the enemy's high magic arrives: expand
  fast, then go for a neighbour's forts with massed troops, sappers and smiths.
- Resources and commander points limit Ulm, not gold. Gold that piles up should become forts, labs and more
  smiths.

### National facts

- Capital: Citadel, 3 commander points a month, sites Forges of Ulm and Keep of Ulm, 5 earth gems a turn.
- Forts make 25% more resources. Forts go Palisades, Fortress, Castle; a Master Mason upgrades them to Citadels.
- Laboratory and temple cost 600 gold each in the last game (`show buildable <cnr>` has the price).
- Every Master Smith and Priest Smith adds 10 resources to the province it stands in, and both ignore Drain when
  they research. A fort where smiths research builds more troops.
- No special effect of Ulm's own dominion. Dominion is usually weak: Black Priests and Black Acolytes preach.
- A second fort next to the capital takes resources the Citadel would collect: build forts two provinces out.

### Troops (10 gold each unless noted; ids from `show recruitable <province>`)

| Unit | What it is | Job |
|---|---|---|
| Black Plate Infantry | protection 23, about 40 resources; battleaxe, flail, maul, or hammer or morningstar with tower shield | The line. Flail (two attacks) against light troops and with Strength of Giants; battleaxe against heavy armour; maul against elites without helmets; shields only against crossbows and massed archers |
| Infantry of Ulm | protection 19, about 30 resources, same weapons | The line when resources are short |
| Crossbowman | arbalest: armour-piercing, heavy damage, one shot every three rounds; protection like infantry | The killer of the early game, behind the line. Their misses kill your own front: use a shielded front line before a large crossbow block, or shoot at `archers` or `rearmost` |
| Sapper | crossbow every two rounds, Siege Bonus 5; 20 gold | Twenty of them break a small fort's walls in a turn or two. In every siege army |
| Black Knight | lance, protection 23, shield, defence 12, morale 14; 60 gold, many resources | Expansion with a Black Lord; later the flank, against archers and mages. Poor against barbarian mobs and elephants |
| Pikeneer, Black Plate Pikeneer | pike | A front that takes less damage; against cavalry |
| Guardian (capital only; 20 gold) | Black Halberd: magic damage, long, and it tires every sacred unit in the square it swings at | The answer to sacred elites and to ethereal or magic-weapon-only enemies. Mix with flails |
| War Dog (7 gold) | undisciplined, cheap | Filler against light troops only |

### Commanders and mages (gold; commander points)

| Commander | Paths and abilities | Where | Job |
|---|---|---|---|
| Master Smith (185; 2) | F1 E2, 20% chance of +1 in fire, air, earth or astral. Forge Bonus 2, +10 resources, MR 14 | every fort with a lab (a mage is recruited only where there is a lab) | Researcher, forger, battle mage, site searcher. Recruit one every turn in every fort with a lab. Only Master Smiths forge |
| Priest Smith (245; 2) | F1 E2 H1, sacred. Forge Bonus 1, +10 resources. Morale 9, leads nothing | capital | The Iron Darts and Iron Blizzard caster (they need holy). The capital's standing recruit: as many as its commander points allow, once a few Master Smiths forge |
| Black Priest (145; 2) | E1 H2, 10% random, Inquisitor | capital | Dominion: preach, fight enemy dominion; Iron Darts at earth 1; banishing undead |
| Black Acolyte (65; 1) | H1 | every fort | Temples, preaching. A priest for every fort |
| Commander of Ulm (95; 1) | leadership 100 | every fort | Leads the infantry and crossbows in `line` |
| Black Lord (150; 1) | leadership 100, mounted, strong fighter | every fort | Leads the knights; the only recruit worth equipping as a thug |
| Master Mason (80; 1) | Siege Bonus 30, Castle Defence 20, Mason | capital | With every siege army: one adds the siege strength of a squad of infantry. Upgrades forts |
| Spy (80; 2) | Stealthy 60, Spy | every fort | One or two, in the enemy capital and on its roads |

Note every smith's random in the mage roster and use it for what only it can do: earth 3 forges the Dwarven
Hammer without boots and reaches earth 4 in battle; fire 2 casts Phoenix Power and Magma Eruption; air forges Owl
Quills and searches for air sites; astral opens the matrix items, Power of the Spheres and communions.

### Expansion

- Party 1: a Black Lord with 8 to 12 Black Knights. It beats most independents with few losses.
- Party 2 and 3: a Commander of Ulm with 15 to 25 Black Plate Infantry and 10 or more Crossbowmen. Never infantry
  without missiles against horse archers or other shooters.
- A Master Smith with a party once Evocation 3 or Conjuration 3 is in.
- The capital's resources set the pace: take its neighbours first, and queue troops every turn.

### Research

1. Evocation 3 (Magma Bolts: every smith; Iron Darts: Priest Smiths) and Conjuration 3 (Summon Earthpower,
   Summon Lesser Earth Elemental, Phoenix Power). With these two the smiths are battle mages.
2. Enchantment 1 (Strength of Giants) on the way: one level.
3. Construction to 5: blacksteel items at 1, Clockwork Soldiers at 2, Dwarven Hammer at 3 (it needs earth 3),
   Earth Boots at 5 (earth 2 forges them). Construction is Ulm's own school.
4. Alteration 3 and 4 (Earth Meld, Destruction, Curse of Stones).
5. Evocation 6 (Iron Blizzard, Magma Eruption), then Construction 6 and 7 (Mechanical Men, Legions of Steel,
   Lightless Lanterns), Alteration 7 (Marble Warriors), Enchantment 5 (Weapons of Sharpness).
6. Thaumaturgy late. Tempering the Will (level 5) raises the army's magic resistance, but a mage left
   on `cast_spells` may cast it again and again instead of better spells: script it once on one mage.

### Battle magic

- Summon Earthpower is slot 1 of every smith in every real battle: it makes the smith earth 3 for the battle,
  which opens the earth 3 spells (`show spells --caster <cnr> --battle` lists them). After it:
  - Master Smith: Magma Bolts until the lines mix; in the `middle` on `advance_and_cast`.
  - Buffing smith: Strength of Giants on the flail or battleaxe squad. Its range is very short: stand right
    behind that squad.
  - Priest Smith: Iron Darts (armour-piercing, double damage to magic beings), later Iron Blizzard. They are
    very strong: script Summon Earthpower first, then Iron Darts or Iron Blizzard in every slot after it. Several
    at the back of a big army are Ulm's artillery; the capital recruits as many Priest Smiths as it can.
- For the toughest and the most important battles every smith also calls an earth elemental right after
  Summon Earthpower: Summon Lesser Earth Elemental (Conjuration 3), or Summon Earth Elemental (Conjuration 5)
  once research allows. Each costs an earth gem, and the gems must be carried into the battle: give each smith
  its earth gems from a lab before the army marches (`order gems <cnr> earth <n>`).
- The smiths of one army share a plan: script them in one call (`order script 18,28,63 <slots> --default
  advance_and_cast`, the same for `gems` and `placement`), or set up one and copy it (`order setup 28,63 --like
  18`).
- Earth Meld once per smith (it is tiring) against a few large or elite enemies: stuck in the ground,
  they die to the crossbows.
- Phoenix Power needs fire 2: a fire 1 smith pays one fire gem for it. Worth it only for a mage that then casts
  fire spells all battle.
- Earth Boots on a battle smith add one more level: Legions of Steel, and stronger spells all round.
- Smiths are not fighters and lead badly: never in the front line, never with the main squads.

### Forging

- Master Smiths forge 2 gems cheaper (Priest Smiths 1), and a Dwarven Hammer takes off 2 more: a 5-gem item
  costs 3 gems, and 1 with a hammer. Ulm's national items cost 20% less on top. The CLI's price includes all of
  it (`show commander <cnr>` → `forge_discount`).
- First: Earth Boots for the best smiths, then Dwarven Hammers for every forging smith (an earth 3 smith forges
  them).
- Then cheap 5-gem items in numbers: Lightless Lanterns (Construction 7, fire 1: research), Owl Quills (air
  smith: research), Boots of Giant Strength, Fire in a Jar for fire gems in battle.
- Blacksteel armour and a shield (Construction 1) make a Black Lord or a hero hard to kill. Add regeneration or
  healing before you send one alone.

### Rituals and summons

- Clockwork Soldiers (Construction 2, earth 2, 4 gems for ten and more): mindless, need no food, need magic
  leadership (a smith leads about 30). They tire fast (Exhaustion): a cheap wall for the first clash, in front,
  on `attack`. Mechanical Men (Construction 6) are the sturdier version.
- Siege Golem (Construction 8, earth 3): Siege Bonus 100. Contact Iron Angel (Conjuration 8, earth 5 and astral
  2): a flying thug that needs almost no items.
- Site searching: smiths search earth 2 and fire 1 only. The rare air and astral smiths and the pretender search
  the rest.

### Widen the paths

Ulm's own mages give earth and fire, with rare air and astral randoms. Every other path comes from outside, and
it usually starts with a single holder, often the pretender. Gems of a path nobody can use pile up for nothing.
For each path you lack or hold once, build a ladder and write it in the notes:

1. **First rung**: the pretender; independent mages that your provinces recruit (`show recruitable <province>`,
   then `static unit <id>` for the paths); a smith with a random in that path; `order empower <cnr> <path>`
   (50 gems for a first level, then 15 times the new level).
2. **Next rungs**: `show summons --mages --path D` lists the summons that bring mages of that path, those you
   can cast now first; `static items --boosts D` the items that add a level. The first job of a sole holder is
   to make the second one.
3. **Spend**: with two holders the path has a job: its summons, its items, its battle spells.

An example of a death ladder (check every step with `static` and `show summons`): a pretender with death 3 or
more at Conjuration 6 casts Summon Spectre, and at Conjuration 7 Summon Mound Fiend; each brings a death mage.
With no death holder at all, a smith empowered to death 2 (80 gems) forges a Skull Staff (death +1) and casts
them itself. Astral: an astral smith forges the Sky Metal Matrix and Slave Matrix.

### Mid-game armies

- The main army: Black Plate Infantry in a `line` at the front (`double_line` when the numbers pass 100 or so),
  Crossbowmen behind, 20-30 Sappers against forts, Black Knights on a flank against archers and mages, Commanders of
  Ulm to lead, smiths for the magic (Priest Smiths at the back, Master Smiths in the middle). How many of each
  depends on the enemy: size the army and its mages against what the scouts and the last battle report show,
  not against a habit.
- Against sacred elites or ethereal troops add Guardians; against undead a Black Priest (more than 1-2 if lots
  of undeads).
- Against a fort add two Master Masons. Ulm breaks walls faster than most nations: take forts before the relief
  arrives.
- Defence: crossbows and smiths behind walls beat much larger armies.

### When the pretender is gone

A dead pretender comes back through priests on `order call_god` (the dom manual has the rule): Black Priests,
Priest Smiths and Black Acolytes. Until then every path only it held is gone, and so is every claim it made
if the throne's fort falls. That is why the ladders above and a second claimer (a prophet, a level-3 priest)
come before the god is risked.

### Late game

Ulm is weak late: the enemy's high magic (mind and soul spells against MR 9, armour-negating damage, summoned
monsters) outgrows plate and crossbows. Win the wars before that, and prepare for it:
- thrones held behind forts, so that the game is decided before the late game decides it;
- Tempering the Will against the magic that targets magic resistance;
- the Priest Smith artillery (Iron Darts, Iron Blizzard) in every army, Construction 6 to 8 for Mechanical
  Men, Siege Golems and Iron Angels;
- the summoned mages of the ladders above, so that Ulm casts more than earth and fire.

### Weaknesses

| Threat | Answer |
|---|---|
| Mind and soul magic against MR 9 (astral and death nations, sirens, enslaving) | Kill or reach their mages first: knights at `rearmost`. Tempering the Will, or Antimagic from an astral 3 caster |
| Armour-negating damage: lightning, poison clouds, life drain, ethereal attackers | Spread squads (`skirmish`), end the battle fast, Guardians and Iron Darts against ethereal troops |
| Fatigue in plate: long battles, heat, spells that tire | Short battles: more crossbows and bolts, not more armour. Summon Earthpower on the mages |
| Lance charges into crossbows or clockwork | Pikeneers or shielded infantry in front; your own knights on that flank |
| Slow, resource-bound armies | Forts near the front that build troops; mercenaries |
