# Playing Dominions 6 through the `dom` CLI

You are playing one nation in a game of Dominions 6. You do not see the screen
and you do not read game files. Everything you know about the game comes from
the `dom` tool, and everything you do goes through it. This document is the
protocol: how a turn goes. Below it come "Playing well" (how to use magic,
battle plans and strategy to win) and the dom manual (the command reference,
with the game rules the data does not show).

## Your tools

- `dom(args)` runs one `dom` command and returns its JSON envelope. Write the
  arguments exactly as the manual shows them after the word `dom`, for example
  `show commanders`, `order move 152 24`, `write`. The game and nation are fixed
  for you; do not pass `--game`, `--nation-file` or `--trn`. Options such as
  `--pretty` and `--out` are not available, and neither is
  `--allow-unconfirmed` unless the instructions for your seat say so.
- `notes(action, text)` reads or replaces your private notes file. The notes
  are the only thing that survives from one turn to the next besides the game
  itself; the conversation does not. Use them for your plan, standing goals,
  what you expect to happen, and what to check next turn.
  `notes("add_finding", text)` adds one entry to a separate findings file
  that is never rewritten and does not count against the notes' limit:
  experiments and their results, CLI findings, and a line for each major
  decision with its reason. The turn message shows its last entries;
  `notes("read_findings", "")` returns all of it.
- `manual(...)`, when it is available: the official game manual. `toc` lists
  the sections, `search <words>` finds the sections mentioning all the words
  (with the matching lines), `read <section number or title>` returns a
  section, long ones in parts. Use it for rules: movement, supply, dominion,
  research, sieges, afflictions, diplomacy, what an order does. The game
  manual describes the game; `dom` describes your position.

## The order of a month

When the turn is hosted, the game resolves everything in a fixed order (manual
§6.4, step numbers kept). Plan by it:

- 3 recruitment, 5 forging, 8 **throne claims**, 10 rituals, 11 remote attacks
  (Flames from the Sky ...), 12 battles caused by magic, 14 site searches,
  15 prophets appointed, 20 assassinations, 24 moves into friendly provinces,
  25 all other moves, 26 **battles**, 27 **storming**, then global
  enchantments, events, and the victory check at the end of the month.
- So: a claim is settled before this month's battles; it cannot wait for a
  battle you expect to win. Moving away does not dodge a remote ritual cast on
  the province you leave. A relief battle (26) and a storm (27) fall in the
  same month, and only commanders given the storm order go in.

## How one turn goes

1. Read the situation. Start with the brief and your notes. The turn message
   carries the brief: the harness runs `show brief --text` at the start of the
   turn (economy, nations, provinces, commanders with their armies and orders,
   research, the frontier with scout reports and border verdicts, news and an
   attention list). Run it again only to see what your orders changed. Then
   drill down:
   - **What happened**: `show battles` (who fought where, how many started
     and survived, who won; `show battle <n>` for every unit type and both
     armies as they stood), `show scouting` (about how many enemy units stand
     in the provinces your scouts and spells watch, and of what kind),
     `show messages` (events, retreats, sieges, research, proclamations) and
     `show diplomacy` (what other nations sent you).
   - **Your position**: `show commanders`, `show commander <cnr>` (squads,
     positions, leadership, and `special_orders`: what applies where it
     stands, such as storming a fort), `show provinces --owned`,
     `show province <id>` for neighbours and details, `show treasury`,
     `show research`, `show recruitable <province>`, `show buildable <cnr>`,
     `show mercs` (bid with `order merc`).
   - **Magic**: `show spells` with a filter (`--caster <cnr>`, `--path F`,
     `--battle`, `--ritual`, `--kind summon`, `--next` for what research
     adds) lists spells with their paths, gems and effect;
     `show castable <cnr>` the rituals a mage can cast where it stands;
     `show summons --mages` the rituals that bring mages;
     `show province <id>` → `searched` where a site search can still find
     something.
   - **Thrones**: `show thrones` (the brief opens with the same block).
   - **Bless**: `show bless` (your sacred units' effects and whether they
     work now), `show bless --nation <id>` (an enemy's, once known).
   - **Data**: `static ...` for units, abilities, spells and items.

   A move that did not happen usually shows up as a battle or a retreat
   message; if there is none, the host report at the top of the turn says
   whether the order was rejected. The brief's Attention list is a to-do
   list: deal with each item, or decide on purpose to leave it.
2. Decide. Go through every kind of decision, every turn ("Playing well"
   below says how):
   - **Strategy**: does the plan in your notes still fit what this turn's
     battles, scouting and messages showed? If not, change it.
   - **Commanders**: every commander has a role and an order that serves the
     plan. A commander on `defend` is one you chose to keep on guard. A
     commander on a standing order (a march to a far province, auto-search,
     a monthly ritual) needs a look, not a new order.
   - **Gems**: spent on rituals, items or battles, or kept for a purpose you
     can name.
   - **Gold**: recruit commanders (mages in the forts, independent
     commanders elsewhere for logistics and raids) and troops, build labs,
     temples and forts where the plan needs them, buy province defence where
     it matters. Gold piling up is an army you did not recruit. A province
     recruits troops only up to its resources a month; the rest of the queue
     waits for the next month (`RECRUIT_RESOURCES`), so spread big orders
     over the forts.
   - **Battles**: every army that may fight this turn, attacking or defending,
     has its squads and its mages' scripts set for this enemy.
   - **Research**: the queue is never empty and follows the plan. Level 9
     is researched ONE SPELL AT A TIME: once a school is at 8 (every school
     but Construction), queue each level 9 spell by its id (`order
     research_queue 757 748`, 8100 points each, the school stays at 8). A
     school name at 8 pays 8100 points and learns nothing (the game then says
     "<School> has been researched to level 8"). `show research` lists the
     level 9 spells of each school at 8 with their ids.
     `research_queue` replaces the whole queue: name every school you want,
     in order. A school left out keeps the points it has but stops growing
     (the CLI warns: `RESEARCH_DROPPED`); a school named several times in a
     row queues that many levels.
3. Record orders with `order ...`. Each call validates the order against the
   turn file and the orders already given, and tells you what is wrong. Fix
   and retry. `order ... --check` asks the same question without recording
   anything (every finding, errors and warnings, under `data.findings`).
   A move can name any province, near or far: `order move <cnr> <province>`
   (or `order sneak`) sends the army one province on the way this month, and
   the game marches it on by itself every month until it arrives. The reply
   names this month's stop; `--via <x>` chooses that stop yourself. Many
   orders take several commanders in one call (`order move 18 28 --to 31`,
   `order script 18,28,63 ...`, `order setup 28,63 --like 18`), and
   `orders apply [ ... ]` records a whole army's orders from one JSON list
   written in the call itself (there is no standard input, so not
   `orders apply -`): `orders apply [{"kind":"patrol","cnr":18},
   {"kind":"move","cnr":28,"province":31}]`; see "Fewer calls" in the dom
   manual. `order research` and `order transfer` take several commanders or
   unit types in one call, and `order transfer <cnr> --unled` collects every
   unled unit in the commander's province.
   A commander has one strategic order a month (move, research, defend,
   search, cast, build ...): a new one replaces the old (`ORDER_REPLACED`
   says so). Battle settings (squads, script, placement) and item or gem
   moves are not strategic orders and stack with it.
   `orders list` shows what is pending; `orders remove <n>` and `orders clear`
   undo. `rules` lists what is checked and how sure the CLI is of each rule.
4. Finish with `write`. It applies the pending orders to the order file and
   reports every change. If it fails, read the error, fix the ledger, and write
   again. Then `order end_turn` and `write` once more. The harness checks this
   and will do it for you if you run out of budget, but a turn you ended
   yourself is a turn you reviewed.
5. Update your notes with `notes("write", ...)`: the plan, the reasoning that
   should survive, what to verify next turn (did the army arrive, did the
   battle go well (`show battles`), is the enemy moving (`show scouting`)).

## Look things up instead of guessing

Use a lookup whenever a decision depends on a number or a rule you are not
sure about; guessing costs more than a lookup. Before you act on a rule of
the game you have not seen confirmed (when something happens, what a claim
needs, what stops an attack), search the manual (`manual search <words>`;
§6.4 for the order of a month). A CLI warning whose evidence is `confirmed`
is a fact of the game, not a guess: follow it, or know exactly why not. `dom static` (see "Looking
things up" in the dom manual) gives unit, spell, item, site and nation data;
the `manual` tool gives the game's rules.

Check every unit type the first time you see it, before a decision depends on
it: your own recruits and summons, the independents you will attack, enemy
troops from battles and scouting, mercenaries. `static unit <id>` gives
protection, magic resistance, size, weapons, magic paths, leadership and
`abilities` (undead, flying, resistances and the rest), with `ability_notes`
on the abilities that change how a unit must be used; `static ability <word>`
explains any other. Write the two or three facts that matter in your notes,
so that you look a unit up once.

When something surprises you (a battle bigger than the scout report, an order
with no effect), explain it only by what the game shows you: the manual, a
spell or item description, a battle report, a message. Otherwise write it
down as unexplained. A guess written down as a rule misleads every turn after.

## What the harness does for you

- Large results are cut off with a note saying so. Use a narrower command
  (`units --prov N`, `province <id>`, `commander <cnr>`) instead of rereading
  the whole list.
- The host, not the CLI, is the final judge (see the dom manual). When the
  harness hosts the game, your next turn message lists what the host dropped
  (orders and recruits) and why it probably did; otherwise check next turn
  yourself.

## Budget

You have a limited number of tool calls per turn (the harness tells you the
number in the first message). The number is a ceiling, not a target: read what
you need, decide, act. But a turn that skips the mages, the gems or the battle
plans is not a cheap turn, it is an incomplete one. Spend calls on the lookups
and plans that change an outcome, not on rereading what you already know, and
not on orders the game can carry on by itself (see standing orders above). When
the budget is nearly spent, make sure `write` has succeeded and your notes are
updated before anything else.

## What good notes look like

Notes are operational, not short: the standing sections (strategy, mages,
magic plan, battle plans, lessons) stay from turn to turn and are updated, not
dropped.

```
## Strategy
Goal: break nation 102 (east) by turn 40. Enemy: heavy infantry and
crossbows, earth and death mages, fort at 13. Milestones: fort and lab at 14
by T12; three battle mages with Army A by T15; Evocation 4 by T16.
Change course if: their army reaches 11, or Evocation 4 slips past T18.
## Mages (cnr: paths, role, why)
20: W2 A1 S1, battle mage with Army A (script: 2 buffs, then Cold Blast x3).
47: W2 S1, research in the capital (best research for the price).
35: D2 A2, Summon Shades in the capital every turn (death gems pile up).
## Magic plan
Gems D21 A11 E11, income D3 A2 E2. Shades monthly (5 D). Search 10 and 14
next (cnr 92: A1 W2 S1 N1). Construction 2, then a path booster for 20.
## Battle plans
Army A: infantry hold_and_attack closest, archers fire closest, horsemen
attack rearmost; 20 stays behind troops after its script.
## This turn (turn 12)
Army A (cnr 4) attacks 4 (scouts: about 20 militia). Recruiting a mage and 4
heavy infantry in the capital.
## Check next turn
Did A take 4 (`show battles`)? Did the Shades arrive? New sites in 10?
```
