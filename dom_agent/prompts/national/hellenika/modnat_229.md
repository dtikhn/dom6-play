## U, Belly of the World (Hellenika nation 229, files `modnat_229`)

Headless blemmyes: one-legged Sciapods, rolling Triskelioi, mindless Protozoons (walking limbs), cannibal Epiphagoi,
Gavagai giants. Cheap, numerous, soft troops; almost no ordinary mages. Instead U has priests who cast a large
national ritual list, one-spell Sophotatoi, and the Angel Egg, which makes impossible things happen once each
season. Facts marked "(data)" come from the mod's unit, spell and nation entries (`dom static unit|spell <id>`).
"(untested)" means reasoning you must check in your first turns.

### The nation (data)
- **Halved income** (nation income -50%). Death and Growth scales affect U's income and population growth only half
  as much as other nations'. Forts cost half; temples 300.
- **Starts in a cave** (cave nation 2). Cave provinces give U +15 income, resources and recruitment (exact meaning
  untested). Prefers Heat 1.
- **No heads**: item slots are 2 hands, body, feet and 1 misc. No helmets or crowns, so most path boosters are out.
  Almost every unit pays 1 extra gem per forged item (fixforgebonus -1).
- Capital sites: **Navel of U** (5 earth gems; recruit Satraps and Gavagai Chieftains, plus Blemmye Cows and
  Dancers of the Foot) and **The Living Hill** (2 blood slaves). Several Syzygies must be cast there.

### The army (data; gold)
- Troops: Sciapod Tribesman 3 (naked rabble), Sciapod Athlete 10 and Champion 20 (3 a month; both stronger under
  Productivity, weaker under Sloth), War Boulder 25 (siege, castle defence), Gavagai 75 (90 hp giant, fear, 1 a
  month), Triskelios 9 (fast trampler), Protozoon 1 (3 hp swarm, mindless), Lilliputian 3, Epiphagos 7 (eats 20
  people a month in groups of 5+ and breeds), Blemmye Cow (caves, acid spit, supplies).
- Commanders: Sciapod Chieftain 50 (good leader, can also lead protozoons/magic beings), Scout 15, Megatriskelios
  50 (expert magic leader: a commander for protozoon hordes), Anthropophagos 50 (B1, 25% chance of E1, unrest and
  population loss), Priest of the Palm 75 (E1 H2 with priest -1, so about H1; every fort; trains one Dancer of the
  Foot a month for free in a temple province).
- Capital only: **Satrap 420** (E1 H2, +1 to every path for rituals, +2 ritual range, research +14, casts
  Fanaticism at battle start, can use the Sacred Shell). **Satraps are your ritual casters**: with the ritual bonus
  they meet the E2 H3 that almost every big national ritual needs. Gavagai Chieftain 135 (105 hp, fear; at 70 xp
  becomes a Gavagai King: E1 H2, expert leader, builds forts).
- Heroes (arrive by chance): Pantagrua the Wisest Sophotatos (E1 H3, Satrap rituals, healer), Urizen Son of Mu (E3
  D4 H3), Ptyx the Astral Protozoon (S4 B4, teleports), Panurgios the Trickster King, Gargamuel the Sciapod General
  (destroys or builds a fort in a month), the Protozoic Abomination.

### Who casts what
Paths are written as a ritual needs them; Satraps meet every E2 H3 requirement.
- **E1 H1** (Priest of the Palm, Satrap): the Sophotatos summons, Thinking Protozoon, Call Angel Egg.
- **E2 H3** (Satrap, Mu-Atlaï, Pantagrua, Urizen): Terminae, Mu-Atlaï, Eternal Return, Titanic Protozoon,
  Protozoic Amalgamation, Guts of U / Guts from U, Dreams of Mu, Sacred Snail.
- **E1 only** (any Earth mage, the god too): Song of the Palm and the Foot, Through the Navel / Through the
  Insides, Summon Blemmye Cows, Supreme Architecture.
- **Blood** (Anthropophagos B1 is enough for most): Surreal Aberration, Contact Eye Tyrant, the blood Amalgamation,
  'Pataphysical Transmutation.
- **Pretender only**: Call of the Gidouille 3172 (Sophotatos King: a Titanic Protozoon at Conj 6, E1, 22 E) and
  Great Syzygy (World Egg: a Wish).
- The god is not a priest in the data: no U pretender body has a Holy level, and Holy cannot be bought. It cannot
  cast the H rituals. Check the design screen for a priest level; if one shows, this changes.

### Rituals by research (data; spell ids for `dom order cast <cnr> <id>`)
- **Level 0**: Song of the Palm and the Foot 3105 (Conj 0, E1, 60 E): global; every friendly province makes
  protozoons each month in proportion to your dominion, many more with a temple or in caves; sometimes triskelioi.
  Also brings an immortal Autoktonios (E1 H2, 100 hp) at once, more later. Call Angel Egg 3057 (Conj 0, E1 H1, 100
  E). Thinking Protozoon 3126 (Conj 0, E1 H1, 8 E): immobile researcher, fixed research 15, better under
  Productivity, can wear Ioun Stones. Through the Navel 3053 (capital to any cave within 10, caster only, 1 E),
  Through the Insides 3054 (cave to cave, 10). Guts from U 3051 / Guts of U 3052 (E2 H3, 10 E): the same for a
  whole army.
- **Level 2**: Summon Sacred Snail 3118/3119 (swamp source; E2 H3 4 E or W1 3 W), Summon Blemmye Cows 3120/3120.
- **Level 4 Sophotatoi** (E1 H1, 4-15 E, one school each; every one is a holy commander that knows a single
  trick): Geomancer (Thau, 6: E3 plus random paths, a site searcher), High Priest (Ench, 15: H3 priest, makes
  Dancers of the Foot), Theogonist (Evo, 6: E1 H2), Mind-smith (Ench: Antimagic), Corypheus (Ench: Haste, Gift of
  Flight), Earth-singer (Alt: Curse of Stones), Diviner (Alt: Solar Eclipse), Stone-breaker (Alt: Shatter),
  Shaman (Conj: E2 battle mage), Fist Master (Thau: Farstrike), Pyromancer (Evo: Fireball), Lilliputian Sophotatos
  (Alt, 4: gathers Lilliputians), Spiritist, Rain-dancer, Witch-Doctor, Beastmaster, Totemist, Animist, Hermit,
  Gymnosophist. Sophotatoi cannot cast rituals or forge.
- **Level 6 Terminae** (E2 H3, 5-18 E; 90 hp holy giant eyes, each with a fixed power): Destroyer (Conj: mind-
  killing gaze), Corruptor (Alt: Iron Bane, Petrify), End-bringer (Alt: Doom), Beholder (Alt: Darkness, Drain
  Life), Skyscraper (Evo: Rain of Stones), Nightmare (Evo: Wailing Winds, fear), Spectator (Evo), Mediator (Ench:
  Astral Healing), Psychopomp (Ench, D2), Abyssal (Ench, W1), Summoner (Conj: Corpse Candle), Madness-bringer
  (Thau: Confusion), Nomad (Thau, 5 E: teleports, ethereal), Incanter (Thau, 5 E: communion slave).
  Also Protozoic Amalgamation 3169 (Conj 6, E2 H3, 22 E; or 3170 Blood 6, B1 E1, 50 slaves): a 197 hp devouring,
  regenerating meat monster that is hard to control. Shape Mu-Atlas 3162 (Const 6, E9, 110 E).
- **Level 8**: Titanic Protozoon 3171 (Conj 8, E2 H3, 30 E): a 600 hp flying holy foot or fist that crushes
  armies. Eternal Return 3168 (Ench 8, E2 H3, 40 E): an Androgyne (E1 H2 immortal mage-priest, awe, returns
  damage). Awaken Mu-Atlas (E2 H3, 85 E each): Harbinger 3163 (Ench: E2 B2 H3, immortal, spreads dominion, blesses
  ALL friendly units at battle start), Progenitor 3164 (Conj: E6 H3, +2 earth gems a month), Annihilator 3165
  (Evo: 240 hp, Meteor Shower), Dominator 3166 (Thau: Master Enslave), Guardian 3167 (Alt: A2 E3 N3 H3, Army of
  Lead, -50 unrest). Mu-Atlaï are E2 H3 casters themselves: each one is another ritual caster.
- Blood: Surreal Aberration 3125 (Blood 3, B1, 9 slaves: stealthy assassin), Contact Eye Tyrant 3123 (Blood 9, B1,
  45 slaves: B4 sorcerer, eats 30 people a month; level 9: once Blood is at 8, queue it by id 3123), 'Pataphysical Transmutation 2253/2254 (Alt 7 E1 or Blood 7 B1):
  the caster becomes a sacred Infernal Bagpipe with no upkeep that casts Call of Delirium.
- Divine (priests, U only): Sacred Oils (H1 E1: reinvigoration), Semaphore (H1) / Sacred Palm (H2) /
  Apocatastasis (H3, several targets): paralyze, Mind Merge (H5: soul slay).

### The Angel Egg (data; the heart of the nation)
- Call Angel Egg (100 E). The egg is immobile, 25 hp, gives weak research, raises Magic and can build labs. At the
  solstice or equinox 4-6 months later (the season opposite to the one it was called in), it matures for one
  month: it either gives research 300 or casts one Syzygy ritual (needs S3, which the mature egg has). Then it is
  gone. Guard it: it dies easily, and a mature egg that is killed explodes.
- Syzygies the egg can cast (research level of the school they sit in): **Rebirth** 3055 (0): the egg starts its
  cycle again AND a second egg appears in a random province of yours a few months later (at most 5 pending). This
  is the egg engine: one 100-gem egg becomes many. **Flesh** 3091 (Const 2): about 3 Chieftains, 70 Tribesmen, 20
  Athletes and 10 Champions. **Creation** (level 8): about 10 gems of every path except Blood. **Blood** (8):
  about 100 slaves. **Power** (8): an awakened Titan or Monster commander. **Perfection** (8): an Androgyne.
  **Dementia** (8): world-wide darkness, unrest, disease. Exultation / Excruciation (Ench 0): every scale world-wide
  up or down. Origination (Thau 0): Ioun Focus (teleport for eggs and Aberrations). Ubiquity 3058: long teleport,
  to blow the egg up in an enemy province. Dissonance 2252 (Const 4): two Infernal Bagpipes. Most Syzygies work
  once per province per month.
- **U's own way to win** (spell texts): Syzygy of Prophecy (at the Living Hill) reveals Crucibles of Mu. The
  Syzygies of the Mouth, Nose, Eye and Ear (Living Hill) hatch God Shards (H4 priests). Each shard walks to its
  Crucible, finds it and casts its Oracle there; the whole world is told. When all four Oracles are done, the Brain
  Crucible appears. Bring the four shards and a maturing egg there and cast Syzygy of Recombination: one month
  later U's dominion takes the world unless thrones are claimed first. It takes many eggs and a long game. Rivals
  are warned, and the shards must survive.

### Items (data; forge with `dom order forge`)
- Enchanted Stone Tool (Const 1, E1, 1 gem; hand): cancels the +1 gem forging penalty for Sophotatoi and lesser
  blemmyes (not Satraps); stacks with a Dwarven Hammer. Give one to every forger.
- Sandals of Giant Jumps (Const 3, E1 H1; feet): flies 3 provinces a turn and carries 10 human-sized units (6
  horse, 4 giant).
- Sacred Shell (Const 7, E1 H2; Satraps, Sophotatos King, Pantagrua only): permanent bless, nearly immune to
  ordinary weapons, luck, +1 priest level, Twist Fate.
- Ioun Stones (Const 7, E1; crown): research, magic resistance and penetration, for Thinking Protozoons and Eye
  Tyrants only (they are the only blemmyes with a crown slot).
- The five lost Keystones (Const 9, E3 H1): Cataclysmic (Earth, earthquakes), Gnomonic (Astral, time stop, half of
  bad events), Ekpyrotic (fire, 1 earth gem a month), Nephritic (Blood, disease), Palingenesic (Nature, rebirth).
- U forges most vanilla boots with Earth gems, some cheaper. Stone Idol and Amulet of Giants need Earth only,
  Gloves of the Gladiator Earth, The Copper Arm E2.
- Path boosters that fit a headless body: Earth Boots (Const 5, feet, +1 E), Blood Stone (Const 5, misc, B3 E2),
  Staff of Elemental Mastery (Const 7, both hands). The Sacred Shell is the only Holy booster.

### Fighting
- Mass cheap bodies plus priests. Script Priests of the Palm with Sacred Oils, then Semaphore or Sacred Palm.
  Satraps open with Fanaticism on their own. Protozoons and triskelioi soak arrows and spells; Champions, War
  Boulders and Gavagai do the killing.
- MR is low on sciapods (7-9). Expect enemy mind and battlefield magic to hurt.
- Mu-Atlas Harbinger, and the Mu-Atlas Prime pretender, bless every non-inanimate friendly unit in the battle. With
  a strong bless that turns the whole horde into blessed troops.

### Opening (untested; adjust from what turn 1 shows)
1. Expand with the start army (36 Tribesmen, 18 Athletes) and Champions/Gavagai. Recruit a Priest of the Palm and
   build temples: they make Dancers and more protozoons once Song of the Palm runs.
2. Research: Enchantment and Thaumaturgy to 4 (Sophotatoi: a Geomancer finds sites), then each school toward 6
   and 8. Thinking Protozoons (8 E) are cheap research.
3. Earth gems are the bottleneck. Spend the first ones on Thinking Protozoons and a Geomancer, then Song of the Palm
   (60 E) or the first Angel Egg (100 E). Keep the egg engine running with Syzygy of Rebirth.
4. Buy a Satrap whenever gold allows: each one is another E2 H3 ritual caster.
