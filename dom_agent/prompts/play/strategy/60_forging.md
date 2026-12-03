## Magic items

Construction research unlocks hundreds of magic items, and a mage in a lab
forges them from gems. Items make mages stronger, turn commanders into
fighters, and open tricks the enemy does not expect.

- **Find them**: `static items --const N --path E2` lists what a smith with
  that path can forge at Construction N; `--boosts D` the items that raise a
  path, `--gives <ability>` those that give one (`waterbreathing`, ...);
  `static search <word> --kind item` finds an item by name; then
  `static item <id>` for the Construction level, the paths the smith needs,
  the gems and the game's description of the item. Your Construction
  level decides what is open, so plan Construction research around the items
  you want.
- **Forge**: `order forge <cnr> <item>` with a smith in a lab who has the
  item's paths, at your Construction level, with the gems in the pool (the CLI's
  price includes the smith's forge bonus: `show commander` → `forge_discount`). Forging
  takes the smith's turn, and the item appears in the lab.
  `order equip <cnr> <item>` gives it to a commander in that lab's province;
  `order give_item` hands it on in the same province. `show items` lists what
  you own.
- **What items are for**:
  - mages: path boosters (+1 in a path) open higher spells and deeper site
    searches; protection and magic resistance keep battle mages alive;
  - thugs: a commander with good combat stats plus a weapon, armour and
    protective items becomes a fighter that clears independents or raids
    with a small escort or alone;
  - super-combatants: a very strong commander (the pretender, a hero, a
    summoned monster) with regeneration, immunities, high protection and buffs
    can face whole armies. Know their counters (spells that check MR, many
    attacks, armour-negating damage) for the day the enemy builds one;
  - tricks: stealth, flight, water breathing, resistances and other abilities
    let small forces go where the enemy does not expect them.
- Forge what the plan needs, not what happens to be available: the gems and
  the smith's turn come from the same budget as rituals and searches (see
  Gems, sites and labs).
