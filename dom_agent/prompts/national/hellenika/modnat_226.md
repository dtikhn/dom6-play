## Karanaac, the Geodetic Awakening (Hellenika nation 226, files `modnat_226`)

Sentient megaliths: nearly everything you recruit is an immobile stone. Stones do not eat, heal, cost upkeep or
resources, and they barely fight: Menhirs and Singing Stones cannot attack at all. Your armies move by ritual and
fight by magic. This is the hardest nation in the game to play well; the sections below are the whole plan. Facts
marked "(data)" come from the mod's own unit and spell texts (`dom static unit|spell <id>`), "(host)" were seen
on the game's host, "(untested)" are reasoning you must check in your first turns.

### What the stones are
- Immobile (data, host): `dom order move` on a stone is refused (IMMOBILE); the host rejects it too. Only a
  ritual moves a stone, and only a ritual that allows immobile casters or carries troops.
- Walkers: Korrigans (14 gold, stealthy 40, at most 10 a month) and Korrigan Elders (265 gold, E1 D1 G1 plus
  random Earth/Nature/Glamour/Death, stealthy, leadership 10). They are the only units that walk; they are weak.
- Communion (data): Menhirs, Singing Stones and Cairns are automatic communion slaves; the Ageless Cromlech is an
  automatic communion master. A mage who casts Communion Master (Thau 1, S1) in a province full of stones gets +1
  to every path for 2 slaves, +2 for 4, +3 for 8, +4 for 16, and shares fatigue with them. Every stone mage is a
  spellsinger (data: casting takes longer).
- Your mages and priests (all immobile): Arcane Menhir (E1 S1 G1 H1, 260), Speaking Stone (H2 plus ONE random
  path among E/S/D/G at level 3, 360: your best ritual caster per gold), Wise Figure (E1 + random, leader 40,
  magic leader 80, 200), Dolmen (H1, leader 120, 135, can be recruited without a temple), Elder Stone (capital
  only, 600, E1 S1 D1 N1 G1 H2 + random).
- Research (data): a Cairn (250 gold, 1 commander point) has fixed research 20 with no magic at all; it is also a
  communion slave. Cairns are your research engine. Commander points are scarce (1 a month at the start).
- Economy (data): no upkeep on stones, mercenaries cost double, your dominion kills 0.1% population per candle
  each month. Lift the Curse (Alt 4, N3 E3, 5 gems, range 1) adds about 2000 population to a province once a
  month. Gold of the Korrigan (Alt 4, G3, no gems, in a fully owned province, needs 900 gold in the treasury)
  turns the 900 gold into about 16 glamour gems: your gold has little else to buy, and Glamour pays for movement.

### Moving: the rituals (data; ids for `dom order cast <cnr> <id> --province <p>`)
- Geodetic Pathways 2979 (S1) / 2980 (E1) / 2981 (G1): Conj 0, 1 gem, range 2. Teleports the CASTER only.
  (host: it works; a pretender that teleported alone into an independent province died in the battle there.)
- Dolmen Gate 2983 (Thau 0, G3 S3, 3 glamour gems) / 2982 (Thau 6): like Gateway: caster and ALL its troops to
  one of your own laboratories, castable by immobile beings. This is how a stone army changes front.
- Telluric Convergence 2985 (Thau 5, G3 S3, 10 glamour gems) / 2986 (Thau 6): like Astral Travel, range 2,
  caster and all its troops into a province: your attack order. Astral Convergence 2984 (Thau 8): full Astral
  Travel range.
- Ageless Cromlech 2993 (Conj 1, S3, 36 astral pearls): summons an immobile S3 G3 H2 commander, leadership 160,
  automatic communion master, that casts Gateway, Astral Travel and Telluric Convergence and can break sieges and
  storm forts with the stones it carries. Every army you send needs one (or a G3 S3 caster) to go and come back.
- Paths of the Korrigans 2998 (Thau 5, D1 E1, 10 gems, range 2): Stygian Paths for walkers only (spellsinger
  caster; immobile troops stay behind).

### Expanding
- End the Long Dream 2970 (Alt 6, S3 E3, 36 gems, range 1): at month's end an Arcane Menhir, a Dolmen, Menhirs and
  Singing Stones rise in the target province and attack it if it is not yours: an army out of nothing, one target
  province per month. This is your main way to take land; research Alteration to 6 early.
- World Shard 2990 (Conj 1, E2 N2, 30 gems, range 3): a huge E3 N3 stone rises in the target province and fights
  everything there, with earthquakes that also hurt it. A remote attack you can use from turn 1 with an E2 N2
  caster. It cannot be teleported until Great Slumber (2968, by the Shard itself) removes its earthquakes.
- Ancient Tumulus 2991/2992 (Conj 1, E2 D2 or D3, 20 gems, range 1, own provinces only): a defensive mage that
  never moves; about 30 gold a month.
- Korrigans: walk out and take empty or weak provinces next door early, while the rituals are out of reach.
  Their commanders lead only 10 units: many small groups, never into a real army.
- A conquered province keeps whatever garrison you left; stones there are its defence.
- Astral Megalith 2994 (Conj 1, S3 H3, 70 pearls): +4 astral pearls a month and spreads dominion. Ubiquitous
  Crystal (hero, and 2995 Conj 1 S7): teleports at will, +4 pearls a month.

### Fighting
- A battle is a contest of spells. Stones stand; your mages cast. Give every mage a script (`dom order script`):
  Communion Master first where stones are present (Cromlech: automatic), then the strongest battle spells.
  National battle spells: Encosmic Harmony (Ench 6, S3 E3) and Hypercosmic Harmony (Ench 8, S7 E3) make your side
  ethereal; Rain of Stones (Evo 5 / Evo 8, E3); Lights in the Fields (Conj 5, D1 G1) brings corpse candles.
- A province with stones and no mage is a wall that does not hit back: defend with mages present.

### Opening (untested; adjust from what turn 1 shows)
1. Research: queue Thaumaturgy and Alteration (Telluric at Thau 5, End the Long Dream at Alt 6); put Cairns on
   research from the first months.
2. Recruit a Cairn when a commander point allows; Korrigans and one Korrigan Elder to take next-door provinces.
3. Spend astral pearls on the first Ageless Cromlech as soon as an S3 caster and 36 pearls are there.
4. Keep the capital's stones: they are your defence until the rituals come online.
