## MA Asphodel, Carrion Woods

Claims marked (wiki) come from Dominions 5 player guides and are not confirmed for this game (Dominions 6):
test them cheaply before a plan depends on them. Everything else was checked against this game's data and
manual.

### The nation in five lines

- Asphodel's own dominion kills its population and raises the dead as manikins: free undead troops that arrive
  every month in provinces under the dominion, most of all in forests. They are the army.
- Gold shrinks as the dominion spreads, so the nation runs on mages and nature gems: Panic Apostates (death 2,
  nature 3) in every fort, cheap Dryad researchers, carrion priests bought with gems.
- The living recruits (centaurs, satyrs, minotaurs, harpies) carry the expansion and then fade: recruitment
  points come from population, and the population dies.
- Strong in expansion and in the early and middle game, weak late (fire, banishing priests and falling income).
  It is on a timer: win wars while manikins in numbers still beat what the neighbours field.
- The limits are nature gems, commander points and the supply of corpses. Gold is not the plan.

### National facts

- Capital: a Bramble Fort with The Carrion Grove, 6 nature and 1 death gems a month. The fort gave 1 commander
  point a month in a test game: a Panic Apostate needs 4, a Dryad 2 (`show buildable <cnr>` has
  `commander_points`). More forts mean more mages; nothing else does.
- Forts are very primitive and cost 50% more. Carrion Fortress (ritual, no research, nature 3 and death 2,
  45 nature gems, forests only) raises a Bramble Fort: any Panic Apostate casts it. It is the usual way to get
  a fort.
- Temples and labs cost 300 gold in forests, 600 elsewhere. Every temple produces 1 nature gem a
  month: a 300-gold forest temple pays for itself in gems alone, before the manikins it adds.
- In any forest province without a fort you can recruit Black Harpies, Minotaur Lords, both centaur
  hierophants, and Harpies, Satyrs, Satyr Sneaks, Minotaurs, Centaurs and Centaurides.
- Every unit has Forest Survival and Recuperation (battle afflictions heal); most are stealthy and move far.
- Mercenaries cost 50% more.
- Most summoned units pay no upkeep. Recruited ones pay gold cost / 15 a month, sacred ones / 30: a Panic Apostate
  (420 gold, not sacred) costs 28 a month, a Dryad Hag (370, sacred) about 12.

### The dominion: population, corpses and manikins

This is the mechanic everything else follows from. The game's own words: "Reanimates the unburied dead as
manikins. Carrion beasts everywhere but more in forests. Temples and a growth scale increase reanimation rates.
Magic scale increases the chance of better reanimations. Dominion kills population."

- **Population dies** in every province under your dominion, faster with more candles (wiki: about 1% of the
  population per candle each month). Gold income and recruitment points fall with it. Recruitment points are
  population / 100 for the first 5,000 people: a capital that has lost half its people builds half the
  centaurs.
- **Manikins rise for free**, with no order, in provinces under your dominion:
  - where there are human inhabitants or human corpses: Manikins and Mandragoras;
  - carrion beasts (wolf, boar, horse, bear and larger) can rise anywhere, people or not, and more of them in
    forests;
  - a test game's capital got, in single months, nothing, one Carrion Boar, or a Carrion Commander with a
    horse and a few manikins: expect a trickle per province, not a flood.
  - (wiki) the caps are about 4 a month from corpses and 4 more in a forest, per province; forests also give
    satyr, harpy, centaur and minotaur manikins; a forest with a temple gives a Sagittarian Carcass (a sacred
    archer) now and then.
- **What raises the yield** (the game's words above): forests, temples and Growth raise the number; Magic
  raises the share of the better types. (wiki) Candles help up to about 5; above that they mostly kill people
  faster.
- **Corpses are a resource.** `show province <id>` gives `corpses` where one of your death mages or undead
  priests stands. Battles, your own dying population and enemy armies all leave them. A province with many
  corpses is where a carrion priest works (see Reanimators below).
- **The policy that follows:**
  - Forests are worth more than farmland: count forests when you choose where to expand.
  - Build temples in safe forests early (300 gold): more manikins, a Carcass now and then, nature gems.
  - Keep your dominion moderate where the manikins come from and weak over the provinces that pay gold.
    Preach in forests, not in the rich plains. Land you own outside your dominion keeps its people and pays
    for the mages.
  - Collect the free arrivals every few turns: they stand leaderless in the province where they rose. A
    stealthy Black Dryad or a Carrion Centaur walks the forests and brings them to the army.
- A disciple or an enemy under your dominion loses population too: preaching in enemy land is an attack.

### Troops

Prices and stats: `show recruitable <province>`, `static unit <id>`. Only the ones worth gold:

| Unit | Job |
|---|---|
| Centaur Warrior, Centauride Warrior (forts) | The expansion line: lance and hoof, or spear and javelins, barding and shield. Centaur Warriors go berserk when hurt |
| Centaur, Centauride (forts and forests) | Unarmoured archers, the only massed missiles the nation has. Behind the line, or behind manikins later |
| Black Centaur, Black Minotaur (capital only, sacred) | The elite while the capital has people and if the bless helps them. Costly in recruitment points |
| Harpy (forts and forests; 7 gold) | Cheap flyers: patrols, siege defence, a strike at the enemy's back line |
| Satyr Sneak | Stealthy; raises unrest by 0.5 a month each in the province where it hides: a stack ruins an enemy's income |

Satyrs and minotaurs are front-line bodies, and manikins do that work for free: do not spend gold on them
after the first year.

### Manikins

All of them (`static unit`): undead, inanimate, mindless, need no food, pierce resistant, poison resistance 25,
spirit sight, morale 50, low attack, defence and protection. Three facts decide how to use them:

- **Sleep Vines.** Every manikin has them, three attacks a round at attack -1; a hit adds 33 fatigue instead
  of wounds unless the target resists with magic resistance. Armour does not help. Heavy, slow, low-defence
  enemies fall asleep and die; this is why numbers matter more than quality. The vines do nothing to
  inanimate enemies (undead, constructs) and little to troops with high magic resistance.
- **They do not heal like the living.** Inanimate units get nothing from normal regeneration or healers. Only
  Asphodel's own prayers repair them (Battle magic below). Losses are permanent, so avoid even trades.
- **They need undead leadership.** Panic Apostate 150, Black Dryad and Dryad Hag 100, Carrion Centaur 150,
  Carrion Lord 200 or more; a Minotaur Lord or Satyr Commander leads none (`show commander <cnr>` has the real
  numbers). Leaderless undead fall apart in battle.

Types that need thought: Carrion Behemoths trample and cause fear, in a squad of their own; wolves, boars and
horses are fast flankers with magic resistance 8, the first to be banished or charmed; Harpy Manikins are small
and weak, a second-line swarm; the Sagittarian Carcass and the Carrion Commander are not mindless.

**Do not expand with a handful of manikins.** A few die to any independents. Gather them into one large army
under a carrion priest with Apostates behind it, and use that army for wars.

### Commanders and mages

| Commander (gold; commander points) | Paths | Where | Job |
|---|---|---|---|
| Panic Apostate (420; 4) | D2 N3 +1 of water, earth, death, nature (10%: one more). Undead leadership 150 | forts | The workhorse: every national ritual, battle magic, site search, leads manikins and living troops. Too dear to research |
| Black Dryad (215; 2) | D1 N1 G1 H2, sacred, stealth 60 | forts | The researcher. Also: preaching, temples, leading manikins, Blessing |
| Dryad Hag (370; 2) | D1 N2 G1 H2 +1 of water, earth, death, glamour, sacred | forts | A battle mage at half the commander points of an Apostate; nature 2 forges and transforms |
| Centaur Hierophant, Centauride Hierophantide (170; 2) | H1 +1 of death or nature, sacred, fast | forts, forests | A priest and small mage from any forest: temples, Blessing, a blessed thug with a thorn weapon |
| Black Harpy (35; 1) | flying, stealth 60 | forts, forests | The scout, and the gem and item courier. Several from turn 2 |
| Minotaur Lord (95; 1) | leadership 75, tramples, berserk | forts, forests | Leads the living troops. Keep him behind them or he charges in and dies |
| Satyr Commander (60; 1) | leadership 50 | forts | A cheap leader for archers |

Use each Apostate's random for what only it can do:
- **nature (N4):** Dark Slumber; with a Thistle Mace nature 5: Mother Oak, Contact Lamia Queen, Relief.
- **death (D3):** Soul Vortex, Invulnerability, Summon Spectre, Summon Mound Fiend; with a Skull Staff death 4:
  Rigor Mortis and Darkness. The best body for a thug.
- **water (W1):** with a Thistle Mace, Foul Vapors (nature 4, water 1); Quicken Self and Liquid Body on a thug.
- **earth (E1):** Strength of Gaia (nature +1 for the battle, regeneration); Temper Flesh; forges the
  Kithaironic Lion Pelt.

Heroes arrive by chance (more with Luck): the Ettin Mandragora (a giant undead priest, 118 hit points, a
ready thug that can also awaken manikins) and the Apostatic Warrior (an assassin, D1 N2 H1).

### Reanimators, carrion summons, Twiceborn and Transformation

- **`order awaken_manikins <cnr>`** is the monthly order of an undead priest: Carrion Centaur, Lady and Lord,
  and (wiki) the Ettin Mandragora. It adds manikins on top of the free arrivals. A stronger priest raises more
  a month, of the same quality, and the order is much weaker under enemy dominion. (wiki) It needs corpses in
  the province and gives priest level + 1 units a month. You start with one Carrion Centaur: put it on this
  order on turn 1, inside your dominion, and count what arrives.
- **Manikins for gems** (rituals of every nation, and Asphodel has the paths in every fort):
  - Construct Manikin (Construction 2, N1 D1, 7 nature gems): 14 Manikins plus 2 per nature level of the
    caster: 16 from a Dryad, 20 from an Apostate.
  - Construct Mandragora (Construction 4, N2 D1, 10 nature gems): 6 plus 2 per level: 10 from a Hag, 12 from
    an Apostate. Mandragoras are twice the manikin.
  - Per gem these give far more bodies at once than any reanimator gives in a year. They are how spare
    nature gems become an army on the turn you need one.
- **The three summons** (no research; nature gems; `show summons --mages`):
  - Carrion Centaur, N1 D1, 8 gems, H1: the cheapest reanimator, and a leader of 150 undead with no upkeep.
    Worth it where it will stand for many months, or when you need leaders for the manikins.
  - Carrion Lady, N1 D1, 16 gems, N1 H2 and one of death or glamour: a reanimator that also researches.
  - Carrion Lord, N3 D2, 35 gems, D2 N3 H3 and a random: an Apostate's magic on a 53 hit point undead body
    with fear and the most undead leadership you have. The army's leader and a thug. Holy 3 claims thrones.
    Made your prophet it is holy 4 and casts Carrion Growth.
  - All three are summoned (no upkeep, as for most summons: check the first one). They are undead priests:
    they awaken manikins but (wiki) cannot preach.
    Keep living Dryads for preaching and temples.
- (wiki) The Amulet of the Dead does not raise the manikin yield. Summon Mound Fiend's undead priest awakens
  manikins too.
- **Twiceborn** (Enchantment 4, death 2, 10 death gems and more for large bodies): cast by a living mage on
  itself; if it dies it returns as an undead mage in the province of the casting, if that province is still
  yours. Apostates cast it; a Dryad needs a Skull Staff. Only the hero Apostatic Warrior returns as a Carrion
  Lord. Every other Asphodel mage returns as a plain Wight Mage (death magic, no priest level, no nature):
  Twiceborn does not make reanimators, whatever older guides say. It is insurance for thugs and for mages
  that fight in front.
- **Transformation** (Alteration 6, nature 2, 8 nature gems): the caster becomes a random monster or animal,
  young and healthy, sometimes with a new magic path. An option to weigh, not a plan: a sturdier body for a
  mage that fights, a cure for old age, a chance at a path the nation lacks. Compare the mage's upkeep
  before and after the first one: a new body may cost something else to keep.
  - the risk: 20% failure, less with Luck and more with Misfortune; a failure can leave a mindless beast
    without magic. The new body may also lose stealth, item slots or the sacred status: read the result with
    `show commander <cnr>`;
  - it cannot be cast by the undead or the inanimate: transform the living mage first. A carrion priest or a
    twiceborn Wight can never be transformed, and Twiceborn refuses many non-human bodies;
  - Apostates and Hags cast it as they are; a Black Dryad needs a Thistle Mace;
  - try it on one mage first, in a lab province far from the front, and read what came out before a second.

### Expansion

- Party (wiki; size it against what the scouts see): a Minotaur Lord (behind the troops) with 9 to 12 Centaur
  and Centauride Warriors; add Centaurs as archers when the capital's resources run short. Two or three such
  parties in the first year.
- If the bless suits them, Black Centaurs replace the warriors while the capital can build them.
- The starting satyrs are weak alone: add them to the first party as a screen.
- Go for forest clusters first: forest recruits without a fort, half-price temples and labs, the best manikins,
  and Carrion Fortress only works there.
- A Black Harpy from every forest you take: scouts are cheap and the map decides your wars.
- Start the dominion's free manikins toward a rally point from the first months, but do not fight with them
  until they are a real army.

### Research

Dryads research; Apostates work. Check a level with `static spell <name>` before you queue it.

1. **Alteration 5**: Mother Oak (nature 5, 50 gems: 10 nature gems a month for the rest of the game). On the
   way: Quicken Self (2), Barkskin (3), Temper Flesh, Liquid Body and Group Barkskin (4), Ironskin and
   Invulnerability (5).
2. **Enchantment 4, then 5 and 6**: Twiceborn and Dark Slumber (4), Horde of Skeletons (5), Foul Vapors and
   Rigor Mortis and Relief (6).
3. **Construction 2 to 5**: Construct Manikin (2); Thorn Spear, Vine Whip, Kithaironic Lion Pelt and Effigy of
   War (3); Construct Mandragora (4); Thistle
   Mace, Skull Staff, Skull Standard, Vine Shield, Frost Brand (5). Construction 5 is what turns an Apostate
   with the right random into a nature 5 or death 4 caster: bring it forward if no Apostate reaches Mother
   Oak without the mace.
4. **Conjuration 3 to 6**: Sleep Vines (3), Vengeful Vines and Strength of Gaia (4), Howl (5),
   Contact Lamia Queen and Summon
   Spectre (6).
5. **Alteration 6 and 7**: Wooden Warriors, Darkness, Soul Vortex, Transformation (6), Creeping Doom and Curse
   of the Frog Prince (7).
6. Later: Conjuration 7 and 8 (Summon Mound Fiend, Call Wraith Lord, Well of Misery, Wild Growth), Thaumaturgy
   3 and 4 (Panic, Terror), Evocation 5 (Shadow Blast), Alteration 8 (Army of Giants, Disintegrate),
   Enchantment 8 (Haunted Forest).

### Battle magic

The aim of every script: lose fewer manikins, and pile fatigue, poison and fear on the enemy while the vines
do the killing. `show spells --caster <cnr> --battle` lists what a mage can cast now.

- **The prayers (no research, no fatigue cost listed, priests only):**
  - Quick Roots (H1): swiftness (faster on the field) for manikins in a small area. Every hierophant and
    Carrion Centaur.
  - Regrowth (H2): regeneration for manikins in an area; Mend the Dead (H2): heals one. Dryads, Hags, Ladies.
  - Puppet Mastery (H3): swiftness for the whole field; Carrion Growth (H4): regeneration for the whole
    field. Both can miss strong Mandragoras: script each twice. H3 is a Carrion Lord, H4 a prophet Carrion
    Lord: one such caster is worth more than ten more manikins.
- **Bodies:** Horde of Skeletons (Enchantment 5, D2: every Apostate) and Raise Skeletons before it; Howl
  (N3, 3 gems, twice as good in forest); Creeping Doom (N3, 1 gem). They take the arrows and the charge.
- **The vine spells** (national): Sleep Vines (Conjuration 3, N1 G1: every Dryad and Hag) entangles and
  exhausts an area; Vengeful Vines (Conjuration 4, N1 D1: every Dryad, Hag and Apostate) entangles and poisons
  an area, and whoever dies there rises as a manikin on your side. These make the cheap Dryads battle mages.
- **Buffs:** Wooden Warriors (N3, 1 gem): +7 natural protection on a large group, but fire hurts them more:
  not against fire mages. Army of Giants (N5, 3 gems) late.
- **Whole-field spells and who they hurt on your side:**
  - Rigor Mortis (D4, 3 gems): fatigue on everything alive, both sides. Manikins and carrion priests are
    immune; your living Apostates, Dryads and centaurs are not. Best in an all-undead army.
  - Darkness (D4, 4 gems): all manikins have spirit sight and fight on; your living troops do not.
  - Foul Vapors (N4 W1, 2 gems): poison clouds everywhere. Manikins resist poison; living mages need
    Personal Poison Resistance first, or stand out of it.
  - Relief (N5): less fatigue for your living casters.
- **Fear and control:** Panic (N2), Terror (D3), Curse of the Frog Prince (N2) on thugs and commanders.
- Give gem casters their gems before the march (`order gems <cnr> nature <n>`), and script the mages of one
  army together (`order script 18,28,63 <slots> --default advance_and_cast`, or `order setup 28,63 --like 18`).
- Area buffers stand in the manikin mass: a priest casting Quick Roots or Regrowth and a mage casting Wooden
  Warriors get the same position and flank as the squad they buff, or the prayer lands on empty ground. Every
  other mage stands behind the mass. Living archers behind the manikins, shooting `rearmost` or `archers`:
  manikins shrug off stray arrows (pierce resistant).
- Manikins, vine men, longdead and the carrion beasts are mindless; Carrion Furies, Sagittarian Carcasses,
  centaurs and giants are not, and the two kinds never share a squad. Satyrs and Forest Giants are
  undisciplined: always skirmish, no squad order.

### Forging

- Boosters first (Construction 5): Thistle Mace (nature +1, N2, 10 gems) for the nature-random Apostates,
  Skull Staff (death +1, D2, 10 gems) for the death-random ones and for a Dryad that should cast Twiceborn.
  `static items --boosts N` lists the rest; Treelord's Staff and Moonvine Bracelet are Construction 7.
- Thorn Spear, Vine Whip and Skull Standard are cheaper for Asphodel (a national rebate). National items at
  Construction 5, N1 D1: the Carrion Bow (3 nature and 2 death gems; its arrows halt the target and seed it,
  so that it rises as a manikin if it dies) and the Carrion Seed (`static item` has both).
- A cheap thug kit for a Carrion Lord, a death or earth Apostate or the Ettin: Kithaironic Lion Pelt, Frost
  Brand or a thorn weapon, Vine Shield. Skull Standard adds fear to an army leader.
- Effigy of War on a scout or a small party makes it look like an army: cheap feints.
- Regeneration items do not work on inanimate bodies: not on carrion thugs.

### Rituals, globals and summons

Nature gems, in this order of claim on them:

1. **Carrion Fortress** (45) in a forest two or three provinces from the capital, then a lab and temple (300
   gold each). Each fort is one more stream of commander points.
2. **Mother Oak** (50, nature 5) as early as a caster reaches nature 5. Globals can be taken by others first
   and can be dispelled: it is worth racing for.
3. **Construct Manikin** (7) and later **Construct Mandragora** (10) whenever a war needs bodies now; a
   **Carrion Lord** (35) to lead them, prophet if the plan allows; **Carrion Centaurs** (8) as extra leaders
   and long-term reanimators.
4. **Dark Slumber** (Enchantment 4, N4 D2, 15 gems, range 5, forest targets only): the villagers of a distant
   forest province die and an army of manikins attacks it. Against raiders, lone thugs, weak garrisons, and
   to support an attack.

Death gems (1 a month from the capital; search for more): Twiceborn, Skull Staffs, Summon Spectre.
Later: Well of Misery (Conjuration 8, death 6), Haunted Forest (Enchantment 8, N5 D1: whoever dies in your
dominion fights for you as a manikin for a while), Enchanted Forests (Conjuration 9, nature 7; a level 9 spell:
once Conjuration is at 8, queue it by id, `order research_queue 1082`).
Site searching: Apostates find nature and death sites and their random's path; Dryads and Hags add glamour.

### Widen the paths

Nature, death and a little glamour, water and earth are at home. For fire, air, astral and blood, and for
death 4 and nature 5 and above, build a ladder and write it in the notes (`show summons --mages --path D`,
`static items --boosts D`; `order empower <cnr> <path>` as the last resort). The first job of a sole path
holder is to make the second one. Asphodel's rungs, each to be checked:

- Summon Spectre (Conjuration 6, death 3, 22 death gems): a death mage with two picks from water, astral,
  death and glamour. The way into astral.
- Contact Lamia Queen (Conjuration 6, nature 5 and death 2, 25 gems): a strong mage; check her paths with
  `static unit`.
- Forest Troll Tribe (Conjuration 6, nature 3, 37 gems): a shaman with one of earth, death, nature, glamour.
- Summon Mound Fiend (Conjuration 7, death 3): death 3, holy 2. Call Wraith Lord (Conjuration 8, death 5).
- Faerie Court (Conjuration 8) needs glamour 4: only with a glamour-random Hag and boosters.

### Mid-game armies

- **The carrion host:** every manikin you have, in squads by speed (beasts on the flanks, behemoths alone,
  the slow mass in the centre), led by a Carrion Lord and one or two Carrion Centaurs for the leadership;
  behind them three to six Apostates and Hags and a few Dryads for Regrowth. It wins by numbers and fatigue:
  never split it for small gains.
- **Thugs:** a Carrion Lord or a twiceborn death or earth Apostate with the cheap kit, with a Dryad that
  casts Regrowth and Blessing on it and retreats. They raid provinces the host cannot reach.
- **The quiet war:** stealthy Dryads preaching in enemy land spread a dominion that kills his people; Satyr
  Sneaks raise unrest; Dark Slumber hits his forests. Use them against an enemy too strong to meet.
- **Sieges:** Bramble Forts are weak and so is your siege strength. Harpies and archers hold your walls;
  take enemy forts with numbers and time, or go around them.

### When the pretender is gone

A dead pretender comes back through priests on `order call_god` (the dom manual has the rule). Asphodel has
many living priests: Dryads and Hags (holy 2), hierophants (holy 1). Whether the undead carrion priests count
is not confirmed: keep the living ones. A Carrion Lord (holy 3) claims thrones, prophet or not.

### Late game

Asphodel fades: fire magic and priests burn and banish manikins by the hundred, the corpses run out, and gold
falls every year. Before that:
- hold thrones behind Bramble Forts and win the neighbour wars in years two to four;
- Mother Oak and summons so that the mage corps does not depend on gold;
- death 4 and nature 5 casters for the whole-field spells, and the ladders above for paths you lack;
- land outside your dominion as a tax base, and enemy land inside it.

### Weaknesses

| Threat | Answer |
|---|---|
| Fire: fire shields, fire elementals, flame spells, thugs that burn attackers | Do not feed manikins to them. Living archers, skeleton hordes and thugs with magic weapons deal with burning thugs. No Wooden Warriors against fire |
| Priests banishing undead; spells that control or destroy undead | Kill the priests first: harpies and carrion beasts at `rearmost`. Mix in living troops. Beasts (magic resistance 8) go behind the Mandragoras |
| Inanimate or high magic resistance enemies (undead, constructs, elite sacreds): the vines do nothing | Mandragoras, behemoths and bears for their plain damage; living archers; battle magic does the killing |
| Even trades: manikins do not heal | Regrowth and Carrion Growth in every real battle; fight only with numbers on your side |
| Gold falling every turn | Tax land outside the dominion, summons instead of recruits, gems instead of gold |
| Nature gems short | Mother Oak early, temples, site searches by every idle Apostate; do not spend gems on small manikin batches |
| Few commander points | More Bramble Forts. Hierophants from forests need no fort |
| Mind and soul magic on the few key mages | Spread them over squads at the back; Twiceborn on the best ones; magic resistance items for the Carrion Lord |
| Weak forts | Hold with armies and harpies, not walls; keep the mage corps out of forts under siege |
