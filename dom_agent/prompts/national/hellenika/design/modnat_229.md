## Designing U's pretender (designer only)

The national guide is the place for the nation itself. Facts below come from the mod's unit and spell data
(`dom static unit <id>`, `dom pretender options --nation 229`). Prices come from `dom pretender check`.

### What the god does and does not do
- The god is not a priest in the data. No U body has a Holy level, and Holy cannot be bought. So the god cannot cast
  U's big rituals (E2 H3: Terminae, Mu-Atlaï, Titanic Protozoon, Eternal Return, Guts of U) or the E1 H1 ones
  (Sophotatoi, Thinking Protozoon, Call Angel Egg). Satraps (capital, 420 gold) and Priests of the Palm cast those.
  Check the design screen for a priest level; if one shows, this changes.
- What the god can add to the national game:
  - Earth gems: every national ritual is paid in Earth gems, and the capital makes 5 a month.
  - Dominion: Song of the Palm and the Foot makes protozoons in proportion to it.
  - Research.
  - The E-only spells: Song of the Palm (E1), Through the Navel / Through the Insides (E1, cave teleports).
  - A body-specific spell or item.
  - Making the horde win battles.

### U's own bodies (data)
- Mu-Atlas Prime, Cosmic Androgyne, Sophotatos King and World Egg lose 2 levels on every path in play. The design
  screen and the bless points still count the full levels. E4 on the screen is E2 in play.
- **Mu-Atlas Prime** (11641, E2, new path 60, dominion 3):
  - +2 earth gems a month.
  - Its keystone casts Apocatastasis and blesses every non-inanimate friendly unit at battle start, sacred or not.
    With the Prime in a battle, the bless covers the whole army.
  - Superior leader, 120 hp. It comes back with its keystone when called back.
- **Sophotatos King** (11496, E1 S1 B1, new paths 10, dominion 1, can go one step further on Productivity):
  - Call of the Gidouille: a Titanic Protozoon (600 hp, flying, holy) at Conj 6 for 22 E with E1 in play, so E3
    on the screen. Satraps need Conj 8 and 30 E for the same thing.
  - Starts with a Sacred Shell. Superior leader and magic leader, 150 hp.
- **World Egg** (11497, 360 points, immobile):
  - An Angel Egg for free shortly after awakening.
  - Its Great Syzygy is a Wish but needs B7 in play (B9 on the screen), out of reach.
  - Little budget remains after the body.
- **Cosmic Androgyne** (11495): immortal in its dominion, spreads dominion like three prophets, awe, returns
  damage; weak magic.
- **Rock of Ages** (11424, 40 cheaper): cannot use magic at all; a fighter and siege body.
- **Great Primogenitor** (12571, 70 points, no paths, new path 40, dominion 3): the cheapest body, with no path
  penalty. Earth bought on it is real Earth, for forging and vanilla rituals; it adds nothing national.
- Vanilla bodies (forge Titans, dwarves, Cyclopes, dragons ...) keep their full paths. Forge bonuses matter, because
  almost every blemmye pays 1 extra gem per item.
- Eternal Gate and Divine Egregore are open to U, as to everyone (see the Hellenika rules).

### Bless (data; `dom pretender bless --nation 229 --paths ...`)
- Sciapods have protection 0-1 and magic resistance 7-9; most of the army is cheap and soft. Effects that cut
  damage are the ones that change battles:
  - Earth: Hard Skin (E6, +5 protection), Fortitude (E7, half damage from weapons), Strength of the Earth,
    Reinvigoration.
  - Astral: Magic Resistance (S2).
  - Blood: Strong Vitae, Strength of the Flesh.
- Hard Skin and Fortitude are incarnate: they work only while the god is awake and alive.
- Who gets blessed: without an army-wide blesser, only sacreds take the bless. U's sacreds are Dancers of the Foot,
  priests, Satraps, Sophotatoi, Terminae, Mu-Atlaï, Titanic Protozoons, Androgynes and Sacred Snails. With the Mu-Atlas
  Prime or a Mu-Atlas Harbinger (Ench 8) present, every non-inanimate friendly unit in that battle is blessed.

### Scales (data)
- Heat 1 is U's preferred value, so it costs nothing. Each step away gives points and costs 5% taxes.
- Death and Growth affect U's income and population growth only half as much: Death is cheap points (supplies
  still drop 10% a step), and Growth is worth half.
- Productivity makes Sciapod Athletes, Champions and Autoktonioi stronger and Thinking Protozoons research more.
  Sloth does the opposite.
- Magic gives +1 research per mage and less fatigue. The national ritual tree runs through five schools to levels
  4, 6 and 8.
- Order and Productivity income bonuses are percentages of an income that is already halved.
- Dominion drives Song of the Palm's protozoon output and how fast the scales spread.

### Awakening
- Dormant gives +150 points and imprisoned +350, but the god arrives later. A late god delays everything the god
  itself provides: the gem income, the army-wide bless, incarnate bless effects and its own spells.
