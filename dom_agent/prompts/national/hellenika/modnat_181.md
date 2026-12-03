## Makedon, the Hero Cult (Hellenika nation 181, files `modnat_181`)

A northern Greek kingdom: hoplite phalanxes, Kaeonian skirmishers and cavalry, and a warrior-aristocracy of
battle-mage priests who grow stronger with every battle they survive. Magic: strong Air and Earth, some Astral and
Nature. Facts marked "(data)" come from the mod's unit and spell texts (`dom static unit|spell <id>`).

### The army (data; gold)
- Line: Makedonian Hoplite 10 (longspears, dense formation), Citizen Hoplite 6 (militia), Sacred Band Hoplite 20
  (sacred, sarissas), Kaeonian Falxman 10 (two-handed falx, good against shields).
- Skirmish: Kaeonian Peltast 10 and Slinger 8; also recruitable in forests and mountains without a fort, like
  Kaeonian Prodromoi 20 (skirmish cavalry) and the Kaeonian Warchief 15 (a cheap commander for them).
- Cavalry: Makedonian Lancer 20, Royal Makedonian Lancer 45 (sacred, capital only).
- Commanders: Makedonian Captain 60 (good leader, map move 20), Scout 35, Sacred Band Commander 115 (H1).
- Mages: Kaeonian Seer 70 (S1), Sage of the Wilds 285 (E1 S1 N1 H1, sacred), Kaeonian Warsmith 195 (E1 + random,
  forger), Makedonian Noble 330 (A1 E1 H1, sacred), Lord of Heroes 525 (capital only, A3 E1 H2, pegasus).

### The Hero Cult (data)
- Makedonian Nobles can only be recruited while the nation owns a hero-cult champion: the Divine Strategos
  pretender, a Hero Cult Champion, a Champion of Heroes, a Son of the Gods, a Demigod. The CLI warns
  (RECRUIT_NEEDS_UNIT) when none is owned.
- Nobles grow with experience: Noble -> Hero Cult Aspirant (50 xp, +1 Air) -> Hero Cult Champion (100 xp,
  +1 Air, Earth, Holy) -> Exalted Champion (175 xp) -> Son of Demigods / Son of the Gods. Keep them in battles
  they win, behind the phalanx; a dead Noble is 330 gold and all its experience.
- Lord of Heroes -> Champion of Heroes (125 xp) -> Demigod Elect -> Demigod Incarnate.
- Heroic Manifestation (Thau 0, A3 H2, 30 gems; Thau 6 version 15 gems): a Lord of Heroes becomes a Champion of
  Heroes at once with about ten years of experience. Heroic Initiation (Thau 6, E1 H1, 15 gems): a Noble becomes a
  Hero Cult Champion with the same experience.
- Apotheosis (Thau 7, 50 gems; A4 H2 for a Demigod Incarnate, A4 E2 for a Son of the Gods): the hero becomes a
  pretender: blessed in your dominion, blesses sacreds in battle, can claim thrones, can be called back by
  priests.

### Priest spells for the sacreds (data)
Blessing of the Winds (Ench 4, A2 H1, 1 gem: quickness for many sacreds; Ench 8 version free), Ktonian Shroud
(Thau 4, E2 H1: stygian skin and iron will; Thau 8 free), Sacred Warcraft (Evo 4, E2 H1: speed and attack; Evo 8
free), Blessing of the Clouds (Conj 4, A2 H1: mirror images; Conj 8 free). A Noble reaches A2 as an Aspirant: the
cult casts these. Script them first, then attack spells.

### Communion (data; Communion Master/Slave descriptions)
- Communion Master (Thau 1, S1) and Communion Slave (Thau 1, S1; and a Holy version, H1, divine 0): the master
  gets +1 to every path with 2 slaves, +2 with 4, +3 with 8, shares fatigue with the slaves, and casts more
  slowly (+25% casting time). Spells that affect only the caster affect every slave too.
- Field communion: an S1 master (Kaeonian Seer, Sage of the Wilds) and 2-4 slaves (more Seers on Communion
  Slave, or H1 priests - Sacred Band Commanders, Nobles - on the Holy Communion Slave). Script: master casts
  Communion Master, slaves cast Communion Slave, before anything else; the master then casts its big Earth or
  Astral spells with the bonus.
- Fort communion: Craft Keledone Trio (Const 6, E2 S2, 5 gems): three golden statues, sacred, automatic communion
  slaves, immobile: a battery for a fort's defenders, never for a field army.
- One master per communion: two masters split the slaves; a master who dies ends it.

### Summons worth knowing (data)
Summon Celestial Hoplites (Conj 4, S2, 24 pearls; Warband Conj 6, Warhost Conj 8), Enliven Bronze Automatons
(Ench 5, E3, 20), Enliven Brass Colossus (Ench 7, E4, 40), Summon Stormborn (Conj 7, A4, 30), Sow Dragon Teeth
(battle, Ench 6, E2, 1 gem), Return from Elysium (Ench 6, A4, 20, only at the Royal Palace of Makedon: brings a
fallen hero of the Hall of Fame back for a while).
