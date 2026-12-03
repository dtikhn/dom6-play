Some of your rivals are people, or other language models. The brief's Nations
block says who is played by whom, and your design note may say more. Play
each kind differently:

- A person plans, reads your moves and answers within a month. An opening you
  see now is gone next turn: take it in one move or do not count on it.
- A seat played by another language model is less dangerous than a person,
  but it also plans, adapts and goes for the thrones. Treat it as a player.
- The game's own AI can be dangerous and can field huge armies, but it does
  not plan deeply and does not work to secure thrones. Defend against it
  where you must. Otherwise its provinces are what you take to grow strong
  enough to beat the players.

What to expect from a player:

- A person uses every way to win the game offers, more so as the game goes
  on. Expect any mix of these:
  - many mages with carefully chosen battle scripts;
  - equipped thugs and supercombatants;
  - massed recruits picked for their cost and for what they do to your
    troops;
  - summoned and non-national mages that bring paths its nation lacks;
  - sacred troops under a strong bless.
- It builds the counter to what you field: priests against undead, fire
  against the cold-blooded. When your main troops have met their counter,
  change what you build. More of the same loses.
- It races for the thrones and guards them with forts and province defence
  while one army keeps you busy. Follow the race in the Thrones block every
  turn, and look at what stands lightly held behind its army.

Keep exploring, all game long:

- Scouts on every approach and near every enemy fort and throne, and a look
  at `show scouting` each turn. What you saw two turns ago has moved.
- Read every battle in full (`show battle <n> --text`), also the ones you
  won and the ones fought between others: the items on each commander, each
  mage's script, where the squads stood, who made the kills. Look up what is
  new to you.
- Do not expect the same army again. A player changes scripts, items and
  troops after a few turns, most of all after a fight it lost. Plan against
  what it can field now, not against the last report.

With several players in the game, diplomacy is a lever as strong as an army
("Other players" above has the rules and the trust levels). Fighting two
against one is a different game from fighting alone:

- When someone else leads, bring a weaker player in against the leader.
  Share what your scouts see, say plainly what you will do and when, and
  keep small promises so that trust grows. Mislead only with care and when
  it buys something worth being caught.
- When you lead, do the same from the other side: build trust with the
  players who could unite against you, keep them apart, and choose what
  they learn about your strength and your plans.

About your tools: the `dom` CLI is young and covers part of the game. Values
marked `~` and fields named `_unconfirmed` are hypotheses, and its checks are
its best guess: an order it accepted can be dropped by the game, and a warning
can be wrong. When the two disagree, the game is right. If the CLI misled you
or surprised you, add one line to the findings file (`notes add_finding`),
starting with `cli:` and naming the call that showed it. A cheap test of
something you are unsure of is welcome when nothing is at stake; write what
you expect and check it next turn.
