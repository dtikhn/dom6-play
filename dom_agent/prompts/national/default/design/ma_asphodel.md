## MA Asphodel: pretender and bless

For the design run only: the player of the nation does not see this file.
No build is given here on purpose. Each point is a trade: price both sides with `pretender check`.

- **Dominion strength is the hardest choice.** High candles: more manikins sooner, a higher holy limit for
  sacred recruits, safety from being preached out. But the capital's people die faster, and with them the gold
  and the recruitment points that the living recruits need. Low candles: the living army lasts longer and the
  gold with it, but few manikins and a weak bless window. The dominion you start with spreads from the capital
  first: it is the capital that pays.
- **Scales.** Growth feeds the manikins and slows the dying; Magic gives better manikins and research; both may
  go further than for other nations (Growth two steps, Magic one: `nation_rules`). Luck brings gold, gems
  and the two heroes. Order and Productivity pay
  less here than elsewhere, because the population they multiply is dying and the resources go to troops you
  will stop recruiting; but they are what pays for mages in the first two years, and Turmoil cuts income at
  once. Decide how long you expect to live on gold before you sell them. Check each scale in the game manual
  (4.1.5.1, Scales).
- **The bless has more targets than it seems, and they change with time** (`pretender sacred --priests`):
  - Black Centaurs and Black Minotaurs, capital only: strong early, gone when the capital empties;
  - every Dryad, Hag and hierophant (sacred mages and priests), for the whole game;
  - Carrion Centaurs, Ladies and Lords, and Sagittarian Carcasses: undead and inanimate, so check which
    effects work on them before you pay for one (some need a living body);
  - a thug: a Carrion Lord, the heroes, a hierophant with good items.
  Ask which of these you will still field in year three, and whether the effect is on without a priest's
  Blessing (`static bless`).
- **Paths.** The nation has nature and death in every fort, glamour 1 on every Dryad, and water, earth, death,
  nature or glamour as randoms. It lacks fire, air, astral and blood. What a god can add: the missing paths
  (site searches, items, summons); nature 5 or more from turn 1 (Mother Oak without boosters, nature items);
  high death (Rigor Mortis, Darkness, Well of Misery and the death summons years before an Apostate gets
  there). Carrion Fortress and Carrion Lord need only nature 3 and death 2: an Apostate casts both, so the god
  is not needed for them.
- **Awake or not.** A pretender raises the dominion where it stands every month (one sure step and two temple
  checks: game manual 9.3), so an awake god at home speeds the capital's dying. Awake: an expander or a
  caster from turn 1 that secures forests, casts the first fortress
  and searches sites while Apostates are 4 commander points each. Dormant or imprisoned: points for scales
  that pay every turn in a nation whose yield is driven by scales. The living troops can expand alone
  ("Expansion" in the guide), so an awake god is a choice, not a need. Imprisoned also means no god for about three
  years in a nation that peaks in years two and three.
- **Forms.** `pretender options` lists them with `cheaper_by` and `new_path`. A form whose own paths are the
  ones you want is a discount; a fighting body is wasted on a god that sleeps.
