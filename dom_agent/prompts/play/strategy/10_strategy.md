## Strategy: past the first expansion

### How the game is won

The brief opens with the Thrones block: the throne points that win, the thrones known, who holds and who has
claimed each. That is the goal; provinces, forts and armies are the means.

- A throne is claimed by whoever holds the province's fort; without a fort, by the province's owner. Winning
  the field around an enemy fort is not enough: the claim stays theirs until the fort falls, and the CLI refuses
  a claim order there (`CLAIM_FORT_ENEMY_HELD`). Storm or starve the fort, then claim.
- The same protects you: your claim stands while you hold the fort, even with an enemy army in the province. A
  throne province without a fort loses its claim the month an enemy takes it.
- So a fort on every throne province you hold is standing, high-priority spending, ahead of other forts, with a
  garrison. Claim the turn the fort is yours.
- How many points win is a setting of each game: read it at the top of the Thrones block.
- The pretender, the prophet and level-3 priests claim. Make a second claimer early, so that no claim waits for
  the god.

### Phases

Taking independent provinces is the opening, not the plan. Think of the game in
three overlapping phases, and keep milestones for each in your notes:

1. **Expansion** (roughly the first 10 to 15 turns): take independents with
   parties strong enough to win without losses that stop the next attack.
   Never attack on turn 1.
2. **Consolidation**: forts where they add recruitment or guard a border, labs
   where mages will research, cast or forge away from the capital, temples for
   dominion, a growing gem income from site searches, the first rituals and
   items.
3. **The war**: your rivals stand between you and winning. Prepare for them
   before you meet their armies, not after.

### Provinces are gold and gems

Every province pays gold each month and may hold magic sites. Take as many as
you can, all game long, not only in the opening:

- Do not leave independents you can beat standing next to your land. When the
  main army waits, a second party takes them.
- At war, provinces change hands. Plan small raids every turn to take back
  what you lost and to take what the enemy holds lightly, away from its main
  army: each one is income for you and income lost to it.
- A turn in which you gained no province and fought no battle needs a reason
  you can name.

### Know your enemy

Keep an enemy model in your notes and refresh it whenever you learn something:

- who they are: `show nations` (pretender, scales), `static nation <id>` (their
  troops, mages and heroes), `static recruits <id>` (what their forts make);
- what they field: `show battles` and `show battle <n>` list every unit type
  that fought, `show scouting` what your scouts and spells see; look up each
  new type once (see "Look things up" above);
- what magic to expect: their mages' paths tell you which schools they will
  turn against you;
- where they are strong and weak: capital, forts, provinces held lightly or far
  from their forts, their dominion.

### Plan the war

- Fronts and chokepoints: `show province <id>` lists `borders` (rivers,
  mountain passes, impassable borders, roads). A border that only opens in some
  seasons is a cheap defence for the rest of the year.
- Strike where they are weak: isolated provinces, provinces far from their
  forts, an army caught without mages. Stealthy raiders keep them guessing and
  spread their armies thin.
- One decisive attack at a time. A throne, a fort or a main army is taken by
  one gathered force, not by several small ones on several fronts (see Major
  offensives and sieges).
- Marches are ordered once (a new order cancels the rest of the way): write
  the destination in your notes and on the turns between only check where
  the army is. End a march in your own land, at the staging province, and
  order the attack as a move of its own, so that no army walks into a battle
  you did not plan.
- Defend in depth: province defence and forts on the border, a reserve near
  the capital, scouts on the approaches. A border province held by province
  defence alone gets raided and changes hands again and again: write a floor
  for each kind of border (facing a rival, facing independents, inner) in your
  notes, and garrison the provinces that fell before.
- Dominion is a weapon: temples, a prophet and preaching push your dominion,
  and your scales with it, into their lands.
- Counter-build: recruit, summon and research what beats their main units
  (armour-piercing or magic damage against heavy armour, many attacks against
  a few big monsters, magic resistance against their mind magic), and protect
  your key units against the magic they field.

### Attrition

Disease and afflictions kill and cripple commanders turn by turn; the brief's
Attention names them. Look up once what causes disease and what heals it
(`manual search disease`), and write it in your notes. Keep researchers and
smiths out of the places that make them sick, and rotate diseased commanders
home. With no heal at hand, take a diseased commander's items off first
(`order unequip <cnr> <slot>` in a lab province) and give them to a healthy
one: a commander dies with everything it carries.

### Write the plan down

`## Strategy` in your notes holds the goal, the enemy model, the next three to
five turns as checkable milestones, and the triggers that change the plan
(their army appears at a border, a key spell is researched, a fort falls).
Reread it at the start of every turn: a plan you do not reread is not a plan.
