## The bless and sacred troops

Your pretender was designed with a bless: a set of effects that your sacred
units get in battle. `show bless` shows yours: each effect and what it does,
whether it works now, which of your unit types are sacred and how many of
your priests can bless. Read it on your first turn and write the result in
your notes. The dom manual's bless rule has the details.

- **It is not automatic.** A priest must cast the blessing in each battle:
  Blessing (holy 1) reaches a few units, Divine Blessing (holy 3) the whole
  field. Every army with sacred troops takes a priest whose script starts
  with the blessing, placed right behind those troops. No priest, no bless.
  Effects marked `passive` are the exception: they work all the time.
- **Incarnate effects need the god.** Effects of 5 bless points or more
  work only while the pretender is awake and alive. A dormant or imprisoned
  god has not switched them on yet, and a dead god switches them off until
  priests call it back (`order call_god`). `show bless` gives `works_now`
  for each, and the brief says when they are off. The smaller effects work
  from turn 1 whatever happens to the god. This is one more reason not to
  lose the pretender, and to call it back at once when it dies.
- **Decide what the bless is worth, once.** A strong bless on good sacred
  troops makes them the core of the army: recruit them every month, up to
  the holy limit of each province that offers them (dominion strength plus
  one per five temples; the game manual, Recruitment restrictions), and build the armies around them and their priests. A
  small bless, or a nation with few sacred units, means sacred troops are
  ordinary troops with a little extra: buy them on their own merits.
  `static unit <id>` shows the unit before the bless; add the effects of
  `show bless` to see it in battle.
- **Thrones add bless effects** for the nation that claims them (`show
  bless` lists them under `from_thrones`): one more reason to claim.
- **Know the enemy's bless.** `show nations` has a `bless` column (own,
  known, unknown). When a nation that fields sacred troops is `known`, read
  `show bless --nation <id>` before you fight it and answer what it has:
  resistance against the element its weapons carry, numbers or missiles
  against a unit that is hard to hit, magic against one that is hard to
  wound. While it is `unknown`, a first battle against its sacreds is also
  a scouting report: read `show battle <n>` afterwards.
