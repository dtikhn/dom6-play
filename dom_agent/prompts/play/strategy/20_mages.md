## Mages and commanders

Mages are the strongest units a nation has over time. A mage researches,
fights with spells, casts rituals that summon armies or change provinces,
searches for magic sites and forges items. Troops win the first turns; mages
win the game.

### Hire mages

- Recruit mages whenever gold and commander points allow, and plan your gold
  for it. Prefer mages with strong paths (level 2 and up) or several paths: a
  mage with three paths can do several jobs.
- `show recruitable <province>` lists what a province can recruit now, mages
  included, with price and commander points (`rec_points`). Where each mage
  can be recruited (the capital only, forts, anywhere) is the nation's own
  rule. `static unit <id>` gives a mage's paths, random ones included;
  `show commanders` → `magic` gives the paths each commander actually has.
- Rituals bring mages too: `show summons --mages` lists the summons that are
  mages, those your mages can cast now first (`--path D` for one path). A path
  that only one commander holds, often the pretender, hangs on that one life:
  that commander's first job is to make a second holder (a summoned mage, a
  path-boosting item from `static items --boosts D`, or `order empower`).
- **Forts hire mages; other provinces hire the rest.** A fort's commander
  points are the scarcest thing you have: every national leader or scout
  queued in a fort is a mage you did not get. Every province you own except
  the capital can recruit the independent commanders of its population
  (`show recruitable <province>` lists them with their ids), on that
  province's own points. Commanders arrive by commander points: a province
  makes some each month and each commander costs some, so it may deliver two
  in one month or one every two months (the brief estimates the arrival). Use them for everything that needs no magic:
  - logistics: carrying new troops from where they are recruited to the
    army, bringing leftovers home, holding a garrison, patrolling;
  - small raids and the capture of weakly held provinces;
  - leading a squad or two in a large army, so that no squad is unled;
  - scouts and cheap priests, where a population offers them.

  Keep the fort's points for national leaders only when they do what an
  independent cannot: high leadership for the main battle line, a commander
  worth equipping as a thug, a capital-only specialist. Check an independent
  commander's leadership before you rely on it (`static unit <id>`).
- Other commanders are worth their price for specific jobs:
  - scouts (stealthy) to see armies and garrisons before you attack. A
    sneaking scout reports only the province it stands in; counts inside a
    fort province are unreliable, and Astral Window does not show a
    garrison inside the walls (a one-commander storm probe does). After
    6.40 scout reports may leave out commanders, mages and single monsters;
    rivals' score graphs read 0 and their site searches are hidden. Astral
    Projection on a province with an astral mage risks the caster (foxgame:
    three Witch Hunters feeble-minded);
  - priests to build temples, preach, become the prophet, and bless sacred
    troops in battle;
  - leaders with high leadership to command large armies;
  - thugs: commanders with good combat stats that items and buffs turn into
    strong fighters (see Magic items);
  - spies, assassins and seducers, where your nation has them or a province
    offers them: a spy sharpens scout reports; `order assassinate` and
    `order seduce` work from inside a province that is not yours, the turn
    after the commander sneaked in. The game picks the victim, so aim them
    at provinces where the enemy keeps lone mages and priests.

### The pretender and the prophet

They are assets, not tools: the pretender holds your strongest paths and
claims thrones (so do the prophet and level-3 priests). When the prophet
dies, a new one can be appointed only once the game says "You can now
appoint a new prophet", about six months later. A dead god takes many
priest-turns to call back. No battle, no move alone into land that is not yours, no ritual you have not
read, unless your notes say why the prize is worth the risk. The CLI warns of
some risks (`ASTRAL_CORD_RISK`, afflictions), not of all.

Some pretenders and commanders have two shapes (a dragon god starts the
game as a wizard; `static unit <id>` lists `Shape Changer: <other shape>`
among the abilities, and `show commander <cnr>` has `change_shape` under
`special_orders`). `order change_shape <cnr>` switches at the end of the
turn and goes along with the commander's normal order. The shapes are two
different units: hit points, protection, weapons, abilities and item slots
all change, and a shape can cast worse (the dragon: every path 2 lower, its
own path 1 higher). Items the new shape has no slot for do nothing until it
changes back. Look both shapes up with `static unit` once, write in your
notes which shape does which job, and change the turn before the job: a god
that was designed to fight and is still a 10-hit-point wizard is the mistake
to avoid, and so is a dragon sitting in the lab to research.

### Give every mage a role

Every turn, each mage has one deliberate role, written in the mage roster of
your notes (`cnr, paths, role, why`):

- **researcher** in a lab;
- **battle mage** with an army, scripted for the coming battle (see Battle
  plans);
- **ritual caster** in a lab (see Rituals);
- **searcher**, on `order auto_search` through your provinces not yet
  searched at its levels (see Gems, sites and labs);
- **smith** forging an item (see Magic items).

`defend` is a role only when the mage guards a province on purpose. The brief's
Attention list flags mages on defend.

### Battle mages or researchers

Research compounds: each level unlocks better spells, summons and items for the
rest of the game. Battle mages win fights now and save troops. Balance the two:

- Early, most mages research; but an army that will fight something strong
  needs one to three battle mages. A lost army costs more than the research
  those mages would have produced.
- Send to the armies the mages whose paths have good battle spells at your
  current research (`show spells --caster <cnr> --battle`); keep in the lab
  the ones with the most research for their price.
- Move mages from research to battle when a war starts or an attack is
  planned, and back when the front is quiet. Favour research when a key spell,
  summon or item is one or two levels away; rituals when gems pile up;
  searching when your provinces lie unsearched.
- Research follows the plan: Construction for items, Conjuration for summons,
  Evocation for battle damage, Alteration for protection and buffs,
  Enchantment for undead and lasting enchantments, Thaumaturgy for scrying and
  remote magic, Blood only with blood mages. Keep the queue full.
- Level 9 holds the legendary spells, and you get them one at a time: a school
  stops at 8, and each level 9 spell is its own research goal (8100 points,
  queued by spell id). Choose them like a purchase: the one spell that wins
  your war (a global, a mass summon, a decisive battle spell) first; read
  them with `static spell <id>` before you commit 8100 points. Construction 9
  is an ordinary level (artifacts).
