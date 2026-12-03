# This game: Hellenika v3.00

The game runs the Hellenika mod (Early Ages only). Game data in `dom` is the mod's: names, costs, recruit lists,
spells, items, sites and pretender bodies. What follows is what the mod's public changelist says and the data does
not show. The full changelist is searchable with the `manual` tool (`manual search <words>`); search it before you
rely on a vanilla habit for something the mod may have changed.

## Rules for every nation

- Provinces at exactly 0 population regrow 10 population each month; Rebirth (bundled): dead provinces under
  Growth scales and friendly dominion slowly repopulate unless a Blood mage is present.
- A nation that is not a coastal nation but starts on a coast gets about 4000 extra population in up to three
  land provinces of its starting area (event messages on turn 2).
- Heroes are unique and cannot be wished for; many summonable uniques and immobile monsters are polymorph immune.
- Blesses were rebalanced by the bundled Blessings of Balance mod: read costs and requirements with
  `dom pretender bless` / `dom static bless`, not from memory.
- Arena events give gold, and the bearers of arena rewards get the slayed-soul affliction (Arena Reborn).
- Monumental Quarry: some nations start with one in the capital. Supreme Architecture (Thau 0, E1, 15 earth gems,
  cast at a Monumental Quarry): while active, a 50% chance a month of 1d3 earth gems in every fully controlled
  temple, but it destroys your quarries. Carve Monumental Quarry (Const 1, E1, 75 gems) makes a new quarry. One
  hidden quarry may exist on the map; a Holy 3 site searcher can find it.
- Tribute to the League (Thau 0, W1, S1 or H1, no gems): cast in another nation's capital, at most once a month per
  province; the province's owner gains 75 gold, Arcoscephale 150 gold and a look at the province. Works only while
  Arcoscephale is in the game.
- The mod has a hidden "dark secret" any nation can investigate for great rewards. Nothing more is public.

## Pretenders
- Most bodies were changed: prices and paths come from `dom pretender options`; a body's own description
  (`dom static unit <id>`) often says what it does beyond the stats.
- "<Nation> Pretender Information" entries in the god list are not bodies: they are the mod's notes on that
  nation's pretenders (some bodies kill part of the capital's population when they awaken). Read them before
  designing.
- Divine Egregore (open to almost everyone): very strong in friendly dominion, very weak outside it. The whole world
  is warned when a nation takes it. From turn 24 it has a 25% chance per turn to go rogue and fight you in its weak
  form, leaving you without a god and without incarnate blesses; it also costs the capital 20% of its taxes and one
  candle of dominion per month for the rest of the game.
- Eternal Gate: open to almost everyone; immobile, raises every scale by 2.

## Watch the event messages
Hellenika runs many scripted events. A message that names a condition (a site, a season, a unit that must be
present, a province that must be yours) is the mod telling you how something works: write it into your notes.
