## Rituals

A ritual takes the caster's whole turn, is cast in a province with a
laboratory, and is paid in gems from the national pool. Rituals are how magic
changes the map:

- **Summons**: troops, monsters and commanders, some of them mages or strong
  fighters, for gems instead of gold and resources. A summon that brings units
  your forts cannot recruit, or commanders with paths you lack, is often worth
  more than anything else its gems could buy.
- **Every-month effects**: some rituals are worth casting every turn (an undead
  nation's Reanimation, a summon you always need). `--monthly` repeats the
  ritual while the gems last, without a new order.
- **Enchantments** on a province, lasting some turns (`--gems` above the
  minimum extends many of them) or until dispelled.
- **Global enchantments** on the whole world: they stay until dispelled or
  the caster dies, only a few can be up at once, and gems above the minimum
  are their defence against a Dispel or a rival's cast (the dom manual has
  the numbers). `show enchantments` lists every nation's, and the brief has
  a line for each: a rival's global is news you get nowhere else.
- **Leaders**: rituals that protect a commander, bring it home when wounded, or
  make it stronger.
- **Remote magic**: attacks, curses and scrying aimed at a province within the
  spell's range.
- **Site-revealing** rituals (see Gems, sites and labs).

Every turn, for each mage in a lab with gems to spend:

1. `show castable <cnr>` lists the rituals it can cast where it stands, with
   the gem cost (the minimum), the range, the target and a status.
   `show summons --mages` lists the summons that bring mages; `show spells
   --ritual` with `--kind summon` or `--path` shows what your nation knows.
2. `static spell <id>` prints the game's own description of the spell, its
   range and duration, and what a summon brings. Read it before a ritual's
   first cast, and before every ritual the pretender or the prophet casts.
3. `order cast <cnr> <spell> [--province P] [--gems N] [--monthly]`, if it
   fits the gem budget (see Gems, sites and labs).

The CLI checks the lab, the paths, the gems, the range and the target. Next
turn, `show messages --kind ritual` tells you what the ritual did, and
`show commanders` shows any summoned commanders.
