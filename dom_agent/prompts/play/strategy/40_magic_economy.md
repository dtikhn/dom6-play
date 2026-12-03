## Gems, sites and labs

Gems pay for rituals, items and gem-cost battle spells. They come from magic
sites: the capital's from the start, any other site once it has been found and
the province is yours. More gem income means more summons, more items and
stronger battles every turn for the rest of the game. The brief shows your gems
by path, the gem income, and the search levels of your provinces.

### Search for sites

A search finds the sites of each path up to the searcher's level in that path
(path boosters from items count). Level 4 in a path finds every site of that
path. `show province <id>` → `searched` gives, for each path, the level your
nation has already searched there ("F4H3": fire to 4, holy to 3; a 9 means a
spell revealed that path's sites). A province searched at level 1 still
holds level-2 sites for a level-2 mage: the brief counts a province as
searched only to the level your best mage of that path reaches (up to 2) and
names the provinces left, thrones first.

- **Auto-search is the normal way to search.** `order auto_search <cnr>`
  makes the mage search its province, then walk on its own to your provinces
  not yet searched at its levels, month after month. You give the order once.
- Put a mage on it whenever it has strong paths (level 2 and up, or several
  paths) that your provinces are poorly searched in. Keep one or two mages
  on it until everything they can reach is searched at their levels, add a
  mage with other paths when you get one, and send the searchers out again
  after new conquests.
- Each turn only check where the searcher is: it may arrive somewhere on
  `defend` and need the order again, and it goes back to `defend` when
  nothing is left. Do not let it walk through provinces an enemy can reach.
- `order search_sites <cnr>` searches one province you choose for one turn.
- A found site pays every turn from then on, so searching pays most early and
  in newly taken provinces. Many sites also give recruits or other bonuses
  (`static site <id>`).
- Site-revealing rituals search a path for you from a lab, at any level (the
  manual names Haruspex and Arcane Probing): for paths your mages are weak
  in, and for provinces a searcher cannot reach.
- **Every path you have a mage of gets searched**, also a path that came
  late: an empowered mage, a summoned commander, a mage hired from a site.
  One level-1 mage of a new path is enough to start, and the first provinces
  to search are your capital and your throne provinces. The brief's
  Attention names a path whose search lags and the ritual that does it from
  afar.
- Mages a site or the local population offers can bring paths your nation
  lacks (Attention: "mages to recruit"). Such a mage usually needs a
  laboratory in its province first; that lab is worth its gold.

### Labs

A laboratory lets the mages in its province research, cast rituals and forge,
and move gems and items between them and the national pool. The capital has
one. Build more where mages must work away from it, above all at forts near the
front, so that battle mages can forge and cast between battles and gems can
reach an army. `show buildable <cnr>` gives the price and what the builder
needs.

### Budget gems and mage-turns

Each turn decide where the gems and the mages' turns go, and keep it in the
`## Magic plan` of your notes:

- rituals: summons, every-month effects, enchantments;
- forging: items for mages, thugs and tricks;
- searching: more income later;
- battle gems carried by battle mages, and an emergency reserve for a battle
  you cannot afford to lose (see Battle plans);
- empowerment (`order empower <cnr> <path>`): one more level in a path for
  good, for 50 gems for a first level or 15 times the new level. It is dear:
  worth it when one level opens a key spell, a key item or a path your
  nation lacks, on a mage you can keep safe. A path-boosting item is usually
  cheaper;
- alchemy (`order alchemy <path> <n>`): two gems of a path become one astral
  pearl, at once and for good, for gems you have no use for.

The same gems and the same mage-turn can buy a summon, an item or a search:
which is better depends on your nation, its paths and the situation. Gems kept
without a purpose are wasted power. A pool that grows turn after turn is
rituals and items you did not make.
