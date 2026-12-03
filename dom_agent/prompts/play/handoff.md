## Handoff: this conversation ends here

Your turn ${turn} is written and ended. This conversation now ends (${reason}). Your next turn
starts a new conversation that sees only the system prompt, your notes and the turn message
with the brief. Everything else you read, studied or worked out here is gone unless it is in
your notes.

Rewrite your notes now as the handoff to your next self. Keep what is already there that still
holds, and add what so far lives only in this conversation:

- **Nation and study findings:** your strengths and weaknesses, the recruit and commander ids you
  use, the key stats of your main units and of the enemies you have met, the spells and rituals
  in your magic plan.
- **Plan and commitments:** the strategy, the milestones, what each army and mage is doing and
  why, what you expect to happen next turn and what to check.
- **Map facts:** routes, cave links, borders and chokepoints, which provinces are dangerous and why.
- **Threats and the enemy model:** who is where, how strong, what beat you or nearly did. Give each enemy fact the
  turn you saw it and how (scout, battle report, guess); a province you no longer see is unknown, not empty.
- **Findings:** experiments, CLI findings and decisions live in your findings file, not in the notes. Add with
  `notes add_finding` what this conversation found and the file does not have yet; do not copy entries into the
  notes.
- **The story so far:** 3 to 5 lines on how the game went.

Before you write a fact (who holds a throne, what you claimed, where an army is), check it against this turn's
brief or your findings, not your memory of the conversation: a handoff that says "never claimed" about a throne
the brief shows as claimed sends your next self the wrong way (foxgame Ulm T100).

Write only what the game, the brief or the turn message showed you. Do not state a deadline or a scoring rule
they do not state (the turn message says how long the game runs; the brief's Thrones block says how it is won),
and keep a guess marked as a guess. The operator's standing instructions come with every turn message: you need
not copy them.

Rules for this message:

- No orders: the turn is already written. `order`, `orders` and `write` are refused; `show`,
  `static`, `manual` and `notes` work.
- You have ${max_tool_calls} tool calls. Read anything you need to check, then finish with one
  `notes write` of the whole handoff, at most ${max_chars} characters.
