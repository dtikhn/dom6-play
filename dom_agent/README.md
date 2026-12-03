# dom_agent

LLM seats for Dominions 6. A seat is a nation in a local game played by a
model that sees only the `dom` CLI (from the sibling `dom_adapter` checkout)
and its own notes.

## Setup

```
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ..\dom_adapter -e .[dev]
set ANTHROPIC_API_KEY=...        (the Anthropic backend bills this key per token)
copy games\example.toml games\<game>.toml   and edit the seats
```

## Play one turn

```
.venv\Scripts\domplay status --game <game>
.venv\Scripts\domplay turn --game <game> --nation mid_ind [--say "hold the capital"]
.venv\Scripts\domplay turn --game <game> --nation mid_ind --backend scripted   (plumbing check, no tokens)
```

A stale or missing `.2h` (the normal state after a host) is rebuilt by the
harness with `dom init`, so nothing has to be opened in the game.

## Designing a pretender

Optional. A game can be played with a pretender you built in the game's own
pretender tool, exactly as before; then skip this section. `domplay design`
lets a model build the pretender instead, before the game exists.

The whole path:

```
1. .venv\Scripts\domplay design --nation "MA Ulm" --name ulm_d1 --backend claude-code --model opus --effort high ^
       --say "15-province random map with caves and sea, three AI opponents (Man, C'tis, R'lyeh), about 60 turns, thrones win"
2. dom game new <game> --pretender <home>\designs\ulm_d1\mid_ulm.2h --era 2 --randmap 15 --ai 57=normal ...
3. in games/<game>.toml, in that nation's seat:   design = "designs/ulm_d1"
4. .venv\Scripts\domplay run --game <game> ...
```

Step 1 prints the exact `--pretender` path and the `design = ...` line when it
finishes. Step 3 is what hands the designer's plan to the player (see "How
the note reaches the player" below). Without the key the seat plays the same
pretender but without the note.

### The command

```
domplay design --nation <nation> --name <name> [options]
```

| Parameter | Default | What it does |
|---|---|---|
| `--nation` | required | The nation to design for: its id (`60`), its file name (`mid_ulm`) or era and name (`"MA Ulm"`, `"EA Ermor"`). A bare name that several eras share (`Ulm`) is refused with the candidates |
| `--name` | required | The design's folder: `designs/<name>/` under the checkout. One nation can have many designs |
| `--say "<text>"` | none | What you tell the designer about the game to come: map size, opponents (AI or players), how long it runs, thrones, and any wish for the design ("an awake god", "no imprisoned"). There is no game to read this from, so say it here. Name the opponents here too: their nations, and who is a person, another LLM seat or the game's AI ("1v1 against a person playing MA Ulm: expect priests and smiths in number"); the design answers the matchup it is told about. Without it the designer assumes a long game on a medium map with thrones and says so in its note |
| `--backend` | `anthropic` | `anthropic` (API key), `claude-code` (Claude subscription, or z.ai with `--provider zai`) or `scripted` (no model: builds the cheapest form with nothing bought, to check the plumbing) |
| `--model` | `claude-opus-5-5` | The model; with `claude-code` a CLI name such as `opus`, with `--provider zai` e.g. `glm-5.3[1m]` |
| `--effort` | `medium` | `low`, `medium`, `high`, `xhigh`, `max` |
| `--provider` | `anthropic` | `claude-code` only: `anthropic` or `zai` (see Providers) |
| `--rivals "<nations>"` | none | The nations expected in the game, comma-separated (`mid_ulm,mid_xibalba` or `"MA Ulm,MA Xibalba"`). The designer gets a short summary of each from `prompts/rivals/` (quirks, paths and how common they are, sacred troops and where they are recruited, staple mages and troops) and writes a paragraph in the standing part of its note on how the design plays around them. A nation without a summary is named, and the designer looks it up in the game data |
| `--persona` | none | A persona file (`prompts/persona/minmax.md`) or inline text, added to the designer's instructions |
| `--national SET` | `default` | The set of national guides; the nation's guide is in the prompt when the set has one (`prompts/national/<SET>/ma_ulm.md`), followed by its design-only part (`prompts/national/<SET>/design/ma_ulm.md`: pretender and bless advice the player never sees). `--national ""` designs without a guide |
| `--max-tool-calls N` | 60 | Tool calls for the run. If the file or the note is missing or the note is not in its two-part form at the end, the harness says so and gives 8 more calls, twice at most |
| `--dry` | off | Prints the system prompt and the first message (with the nation's real `pretender options`) and stops: no model call, nothing written. Read this before a paid run |
| `--force` | off | Run again over a finished design of the same name (the folder is replaced) |

Exit codes: 0 done, 2 unknown nation, 3 a design of this name exists (use
`--force` or another name), 5 usage limit, 6 the run ended without a legal
file or without a note (`design_failed`; the folder keeps the transcript),
1 any other failure.

### What the designer sees and can do

One conversation, no game. Its tools are `dom` (only `static ...` and
`pretender ...`: forms and prices, bless effects, `pretender check` to price a
design, `pretender build` to write it), `notes` (the strategy note) and the
game `manual`. The harness fills in the nation, refuses `--out` and `--file`,
and points `pretender build` at the one file of the run, so the model writes
exactly one file and reads none. The prompt is `prompts/design/protocol.md`
(the task), `prompts/design/pretender.md` (how to judge a design: scales,
dominion, paths, form, awakening, and what a bless is worth for this nation's
sacred units), "Playing well", the pre-game parts of dom_adapter's manual
(the pretender design rules among them) and the national guide.

The run is accepted only when the file exists, `dom pretender check --file`
finds it legal for this nation, and the note is written in its two parts
with the standing part within its limit (5000 characters).

### How the note reaches the player

The note is written as a delta to the national guide (the designer has the
guide and is told not to repeat it) and has two parts:

- `# Standing`: the god in a line or two, what it is for at each stage of
  the game (tied to research levels and items), the bless and the scales in
  play, and "Against the guide": where this god changes what the guide says.
  The harness puts this part into the seat's system prompt on **every turn**,
  as a block of its own after the national guide ("Your pretender: the design
  note"). It is capped at 5000 characters because the seat pays for it every
  turn. The block says that the game data wins over the note, and the note
  wins over the guide about the god.
- `# Opening`: why this design, and what the god changes in the first year.
  Shown **once**, in the seat's first message (the study message when the
  seat has a study phase).

A note without a `# Opening` heading (a design made before this format) is
treated as all opening: shown once, nothing pinned, and the call log says so.
The design folder is read at the start of every turn of a seat that names
it, so it has to stay where the seat's `design` key points.

### What you get

`designs/<name>/`:

- `<era>_<nation>.2h` (e.g. `mid_ulm.2h`): the pretender file for
  `dom game new --pretender`. The game's pretender tool can load it too
  (ctrl+l) if you want to look at it on the design screen.
- `design.json`: the same design as text (`dom pretender check --file
  designs/<name>/design.json` prices it again).
- `strategy.md`: the designer's note for the player, in two parts (see "How
  the note reaches the player"). You can edit it by hand before the game.
- `prompt.json`, `transcript.jsonl`, `calls.log`, `usage.json`: the archive
  of the run (`usage.json` has the outcome, the cost and the built design).

`dom pretender show designs/<name>/mid_ulm.2h` prints the god with its point
breakdown at any time.

### Reviewing a design in the game

```
.venv\Scripts\domplay export-design --name ulm_d1 [--save-dir <savedgames>]
```

copies the pretender file into the game's own pretender folder as
`savedgames\newlords\mid_ulm_<N>.2h` (the first free number; your own files
there are not touched, and a second export of the same file copies nothing).
Then open it in the game's pretender tool for that era and nation (ctrl+l on
the design screen) to see the god as the game reads it, with its points.
The design folder stays the source: `dom game new --pretender` can take
either path.

### Bless knowledge in play

Independent of who built the pretender: "Playing well" has a section "The
bless and sacred troops" (`prompts/play/strategy/25_bless.md`), and the study
phase reads `show bless` and `show nations`, so a seat knows its bless,
whether its incarnate effects work, which priests cast the blessing and what
an enemy's bless is once it is known.

## Backends

- `anthropic` (default): the Messages API, billed per token to `ANTHROPIC_API_KEY`.
- `claude-code`: the Claude Code CLI (`claude -p`), billed to the Claude
  subscription it is logged in with (`ANTHROPIC_API_KEY` is removed from its
  environment). The seat's tools are served to it by an in-process MCP server;
  all built-in Claude Code tools are off. `model` takes CLI names such as
  `sonnet`. The CLI is found via the seat's `claude_exe`, `CLAUDE_EXE`, `PATH`,
  or the newest VS Code extension. `cost_usd` is the CLI's list-price estimate
  of the turn (the CLI reports a running total for the whole resumed conversation;
  the harness archives it as `cost_usd_cumulative` and writes the per-turn step as
  `cost_usd`). On a subscription the number that matters is the window utilization
  the CLI reports after every message: `usage.json` keeps it under `utilization`
  (`five_hour`, `seven_day`, 0..1) and `metrics.csv` has `five_hour_util`,
  `five_hour_delta` (the window's growth since the previous seat-turn of the game)
  and `seven_day_util`. `max_turn_cost_usd` passes `--max-budget-usd` to the CLI; it
  counts the whole conversation, so with a persistent session set it above the
  expected cumulative total.
  When the subscription window runs out the service stops (or, with
  `--wait-on-limit`, sleeps until the reset) instead of failing the seat.
  `DOMPLAY_LIVE=1 pytest tests/test_claude_code_live.py` checks the setup.
  By default (`persistent_session = true`) the turns of a seat continue one
  Claude Code conversation: the id is kept in `runs/<game>/<nation>/claude_session.json`
  and each turn resumes it, so the model remembers earlier turns.
  Conversations are episodic: after `session_max_turns` turns (default 8) in one
  conversation, or a turn whose last request reached `session_max_context_tokens`
  (default 500k), the harness sends one more message once the turn is written:
  the seat rewrites its notes as a handoff (`prompts/play/handoff.md`; orders are
  refused, 8 tool calls). The conversation is then retired (its id moves to
  `previous` in `claude_session.json`) and the next turn starts a new one from
  the notes, with a line saying so. Either key at 0 turns that trigger off.
  A resumed turn's message does not paste the notes again (the conversation has
  them); the first turn of a conversation and a restarted turn do.
  Deleting `runs/<game>/<nation>/` starts a new conversation.
- `scripted`: fixed tool calls, no model (plumbing checks).

## Providers (claude-code backend)

A `claude-code` seat's `provider` says whose endpoint the CLI talks to. Everything
else (MCP tools, budgets, persistent sessions, rollover and handoff, `usage.json`,
`metrics.csv`, `--wait-on-limit`) works the same for both.

- `anthropic` (default): the Claude subscription the CLI is logged in with, as
  described above. Spend is reported in dollars (`cost_usd`). Seats without a
  `provider` key use this.
- `zai`: GLM through z.ai's Anthropic-compatible endpoint
  (`https://api.z.ai/api/anthropic`), billed to a z.ai GLM Coding Plan. The
  harness sets the CLI's environment: `ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN`,
  `API_TIMEOUT_MS`, and the `opus`/`sonnet`/`haiku` aliases mapped to
  `glm-5.3`/`glm-5.3`/`glm-5.3-flash` (`src/dom_agent/claude_code.py`, `child_env`).

### The key

The key is read from an environment variable, never from the game file. The
variable is `ZAI_API_KEY` by default; the seat's `api_key_env` names another.
Set it once and open a new shell:

```
setx ZAI_API_KEY <your key>
```

A `zai` seat without the variable fails at the start of the turn with a message
saying so.

### Game settings

```toml
[[seats]]
nation_file = "mid_ulm"
backend = "claude-code"
provider = "zai"
model = "glm-5.3[1m]"                  # [1m]: the CLI assumes a 1M window and does not auto-compact early
effort = "high"                        # "" leaves --effort out, in case the endpoint rejects it
```

Credits grow with the context each request re-reads. To make turns cheaper,
lower `session_max_turns` rather than `session_max_context_tokens`. The study
turn alone ends near 150k tokens, and new conversations start at 80–105k, so a
low token limit makes the seat roll over every turn or two.

`games/ulm60glm.toml` is a complete example: the ulm60 rematch (ai40's turn 1) with
GLM in the seat. `--provider zai` (or `anthropic`) on `domplay turn` and
`domplay run` overrides the seat's provider for one invocation.

### Credits, limits and reports

z.ai bills in credits, not dollars, and sends the CLI no usage-window events.
Instead, the harness reads z.ai's quota endpoint
(`https://api.z.ai/api/monitor/usage/quota/limit`, `src/dom_agent/zai_quota.py`):

- `credits`: what the turn spent (study and handoff included). It is the change
  in the weekly window's used credits, so it is exact only while nothing else
  uses the key. It is in `usage.json` with `credits_left` (`five_hour`,
  `seven_day`), in `metrics.csv`, and on the console lines.
- `utilization` (`five_hour`, `seven_day`, 0..1): from the same endpoint, so
  `five_hour_util` and `seven_day_util` in `metrics.csv` mean what they mean for
  Claude.
- `cost_usd` and `cost_usd_cumulative` are left empty. The CLI's dollar figure
  is a list-price guess for a model it doesn't know.
- **Limit hit:** the CLI ends with a 429. The harness takes the reset time from
  the quota endpoint, so `--wait-on-limit` sleeps until the real reset.
- **Turn-start guard:** before each turn, if a window has fewer credits left than
  the seat's previous turn spent (capped at 80% of the window), the turn waits
  for the reset. Without this the turn would die half-way and be replayed from
  the start.

Lite plan: 2,000 credits per rolling 5 hours, 10,000 per week. Credit cost per
10k tokens for GLM-5.3: input 6.9, cached input 1.7, output 24; off-peak use
counts half.

### Checking the setup

```powershell
$env:DOMPLAY_LIVE="1"; $env:DOMPLAY_LIVE_PROVIDER="zai"; pytest -s tests/test_claude_code_live.py
```

It makes two short calls through the MCP tool and prints the model the CLI
reports, the token usage, the quota and the credits spent. It also takes
`DOMPLAY_LIVE_MODEL` and `DOMPLAY_LIVE_EFFORT` (`""` leaves the flag out).

## Study phase

`study_tool_calls = N` (default 0) gives a seat a read-only study phase before
its first turn (once per seat: `runs/<game>/<nation>/studied.json` marks it done;
later conversations carry the findings over in the handoff): the model
skims the manual, looks up its nation, recruits and commanders with `dom static`
(the Dom6 Inspector tables), tries the `dom show` commands, and writes notes.
`order`, `write` and `orders remove|clear` are refused meanwhile
(`order ... --check` works). Its calls have their own budget; `usage.json`
reports them as `study_tool_calls`.

## National guides

`prompts/national/<set>/<era>_<nation>.md` is a curated guide to one nation
(`ma_ulm.md`, `ea_ermor.md`; eras `ea`, `ma`, `la`): its national facts, troops,
mages, expansion, research, battle magic, forging and weaknesses. Advice on
designing the nation's pretender is not part of it: that goes into
`prompts/national/<set>/design/<era>_<nation>.md`, which only `domplay design`
reads, so the player's prompt does not carry it. The harness
picks the guide from the seat's `nation_file` (`mid_ulm` -> `ma_ulm`) and puts
it in the system prompt as a block of its own, between the shared text and the
seat's instructions. A nation without a guide gets a line saying that it builds
its strategy on its own, and the call log notes it. `national = "<set>"` in a
seat chooses the set (a subfolder; default `default`), `national = ""` turns the
layer off, and `--national SET` overrides it for `domplay turn` and `domplay run`.

## Run as a service

```
.venv\Scripts\domplay run --game <game>                      # mode 1: you play in the GUI
.venv\Scripts\domplay run --game <game> --host headless --until-turn 20   # mode 2: LLM vs LLM, unattended
```

`--until-turn N` stops once the game is at turn N and every seat has played it
(turn N is not hosted); it survives restarts. `--turns K` instead counts hosts
made by this invocation.

Mode 1: whenever a new turn exists, every LLM seat plays and ends its turn;
`runs/<game>/status.json` then says "your move". Play your nation in the GUI
and press End Turn (the agents must be done first; the service prints when
they are). Mode 2: when every seat has ended, the service runs
`dom game host` and continues; it stops after `--turns`, on a host failure,
or when a seat fails three turns in a row (that seat is then ended without
orders so the game goes on). Stopping and restarting the service is safe: it
only acts on seats whose order file is not yet fresh and ended.

AI nations (`--ai`) have no turn files: the host plays them, they need no
seat, and the service never waits for them (`games/ai40.toml` is an example).
The console and `events.log` list only the host rejections and dropped
recruits of LLM seats; the AI nations' are counted (`host.json` keeps all).

### Talking to a seat while the game runs

```
.venv\Scripts\domplay say --game <game> Hold 83, Man is massing at 80     # next turn only
.venv\Scripts\domplay say --game <game> --standing The game runs to turn 120   # every turn
.venv\Scripts\domplay say --game <game>                                   # show what is waiting
```

Messages go to `runs/<game>/<nation>/operator.md` (`--nation` picks one seat;
default every LLM seat), which the harness reads at the start of every turn,
so a running `domplay run` needs no restart. Entries under `## New` are shown
once and then moved to `operator.done.md` (and copied into that turn's
folder); entries under `## Standing` come with every turn until you delete
them from the file. The file can be edited by hand. `run --say` posts its text
once, as a new message, when the service starts.

`[game] horizon = "about 100 turns"` in the toml is told to the seat at the
top of every turn message (default: no fixed end).

Create a headless game with `dom game new <name> --pretender <file> ...
--era N --randmap 10 --ai <nation>=normal` (pretender files from
`savedgames/newlords`, or one built by `domplay design`: see "Designing a
pretender"; the `--pretender` path is read relative to the current
directory, not the save dir), then write `games/<name>.toml` with one seat per
`.2h` in the folder.

## Review a turn in the game

```
.venv\Scripts\domplay export --game <game> --list
.venv\Scripts\domplay export --game <game> --turn 7
```

Every turn the agents finish is snapshotted (the whole game folder without
the map images) under `runs/<game>/turns/tNNN/`, together with `host.json`
(rejected orders with the order each commander had written, recruits the
host threw out of a queue, cheat warnings, events) once the turn is hosted.
When the service hosts, each seat's next turn message starts with what the
host did with its own orders (the same text is saved as
`<nation>/tNNN/host_report.md`); in GUI-hosted games there is no host log and
the seats get no such report. In both, the harness also compares the seat's
last orders with the new turn file (`effects.py`: moves, transfers, forges,
equips, throne claims) and lists those that left no visible effect, and adds
a line on gem pools no order has drawn on for four turns or more. `export`
rebuilds a game folder `<game>_t07` in the save directory from that
snapshot: open it in Dominions 6, pick a nation, and you see exactly the
orders the agent gave; the next turn's export shows what came of them. The
real game is untouched.

## The game manual for the agents

Download the official manual (https://www.illwinter.com/dom6/dom6manual.pdf)
to `data/dom6manual.pdf` and run `domplay manual build data/dom6manual.pdf`
once. Every seat then has a `manual` tool (`toc`, `search`, `read`), and
`domplay manual search supply` works from the shell too.

## Archive

Every turn is stored under `runs/<game>/<nation>/tNNN/`: `transcript.jsonl`
(every message, tool call and full result), `calls.log`, `prompt.json`,
`orders.json`, `summary.json`, `usage.json`, `before/` and `after/` copies of
the turn and order files, the `notes.md` the model keeps, its append-only
`findings.md` (experiments, CLI findings, decisions: `notes add_finding`; the
turn message shows the last 15 entries), and `brief.md` (the harness runs
`show brief --text --prev <last turn's file>` at the start of every turn and
puts it in the turn message). The seat folder also keeps `handoff.md`, the
last handoff, which the next handoff is compared with. Token counts come
from the CLI's `result` events (the streamed block events leave out thinking
tokens). `metrics.csv`
at the game level has one row per turn, including `context_tokens` (the size of
the turn's last request), `session_turn` (the turn's place in its conversation),
`handoff` (why the conversation ended after this turn, if it did) and
`rival_provinces` (every other nation's province count as the seat's turn file
shows it, e.g. `Ulm:12 Man:9`; `summary.json` has the full `provinces_by_owner`),
and the KPIs `gold` (left after the orders), `gold_start`, `gems_start`,
`gems_spent` (by the orders, `F45 E16`), `rituals`, `forges`, `mages_defend`,
`thrones_owned`, `thrones_claimed`.
The turn file knows the owner only of provinces the seat has seen: unexplored
ones read as Independents, so the column is empty early and undercounts later.

```
domplay replay --game <game> --nation mid_ind --turn 7 [--full]
domplay review --game <game> --nation mid_ind --turns 1-10
```

Runs archived before 2026-11-08 (`runs/cc20`) have a cumulative `cost_usd` column
(read it as differences between consecutive rows of a seat) and `output_tokens`
about 5x too low; `metrics.csv` is rewritten with the current columns the next
time a row is appended.

## A game on a server: `domplay remote`

For a game hosted elsewhere (Illwinter's server, any `--tcpserver`). It is a separate service from
`domplay run`; local games are not affected by it. Add a `[remote]` table to the game's toml:

```toml
[remote]
transport = "tcp"             # the service downloads and uploads itself; "folder": the game client does
server = "host:port"          # tcp: the address the game's "connect to server" screen takes
serial = 0                    # tcp: this installation's serial (0: $DOM6_SERIAL, else read from newlords/)
lobby_game = ""               # tcp: a game on Illwinter's lobby, by its name there; server is then not needed
lobby_password = ""           # tcp: that game's lobby password (else $DOM6_LOBBY_PASSWORD)
follow_nation = ""            # lobby: a nation you play from the game client on this machine (e.g. "mid_ulm")
follow_password = ""          # lobby: that nation's password, when it has one
poll_seconds = 300
submit_margin_minutes = 60    # used once a transport knows the host deadline
alert_cmd = ""                # a shell command run on trouble; the text is in %DOMPLAY_ALERT%
```

```
.venv\Scripts\domplay remote --game <game>
```

A toml with `[remote]` runs under `domplay remote` only, one without it under `domplay run` only.

With `transport = "tcp"` nobody opens the game. Every `poll_seconds` the service asks the server which turn
it is on; when the turn or its key changed it downloads the seat's turn file into the game folder, the seat
plays, the ended order file is uploaded, and the turn counts as `acknowledged` once the server's status shows
it as ended. Before the first turn, copy the game's map files into `<save dir>/<game>/` once (the service does
not download maps). The nation's password is the entry of the seat's design in `secrets/pretenders.json` (made
by `export-design --password`), or an entry under the seat's file name (`"mid_ulm": "..."`) that you add by
hand; a refused password alerts once and nothing is played. The password crosses the network as plain text, as
it does from the game itself. The client was built from a capture of a local `--tcpserver` and run against
one.

A game on Illwinter's lobby has no address of its own: set `lobby_game = "<name>"` and `lobby_password` in
place of `server`. The service then downloads the map files itself, and the order files carry this
installation's serial (the lobby wants it; `serial = N` when it cannot be read from the game's files). Run
against the lobby with a scripted seat: one turn downloaded, played, uploaded and shown as ended (dom_adapter
RE_LOG E68). Do not play another nation of the same game from the game client on this machine: the
host then sees one CD key on two installations and throws away the orders of the nation that uploaded later
(seen on the lobby, E68). Another player on their own installation is not affected.
To play a nation yourself in the same lobby game from this machine, set `follow_nation` to it. The seats then
wait each turn until you have ended yours in the game client, download your order file from the server and write
theirs with its computer number. So: end your turn first, and do not open it again after the seats have started
(a restarted game client takes a new number). Seen to pass one hosting on the lobby (dom_adapter RE_LOG E68).

Several seats of one service in the same lobby game are fine: they share the game folder, so their order files
carry one computer number (three turns hosted with two seats, no violation).

With `transport = "folder"` the service watches the game folder in the save directory. When the game client
has downloaded a new turn file, the seat plays it and leaves the ended order file in the folder; the client
uploads it the next time it connects, so somebody opens the game to fetch and to send.

What the service does differently from the local one:

- Each seat's turn has a state in `runs/<game>/remote_state.json`: `fetched`, `playing`, `played`,
  `submitted`, `acknowledged`. A turn that reached `played` is never played again. If the game client
  replaces the order file (opening the turn does that), the service rebuilds it from the order ledger.
- A turn file that is not whole yet is waited for.
- A failed turn is retried with growing pauses (1 minute doubling up to `max_backoff_seconds`). The first
  failure raises an alert (`events.log`, `alert_cmd`). **An empty turn is never submitted.** A usage limit
  waits for the window to reset and is not counted as a failure.
- Near the host deadline (when the transport reports it) the orders already in the ledger are written and
  submitted as a partial turn; with no orders nothing is sent.
- The end of the game is read from the turn file, since there is no host log.
- One service per game: `runs/<game>/remote.lock` (`--break-lock` when no other is running).

Before joining:

- Export the pretender with a password: `domplay export-design --name <design> --password`. The password is
  generated (four lower-case letters and four digits), written into the exported file and kept in `secrets/pretenders.json` (git-ignored). No model
  ever sees it. You need it to open the position in the game.
- The first order file of a network game needs this installation's serial; see "A game on a server" in
  dom_adapter's MANUAL.md (`DOM6_SERIAL`).
- Do not share `runs/` of a live game: the copied turn files hold the password in the game's weak encoding.

## Other players: messages, gifts and trust

On in every kind of game, local or remote. Seat settings (defaults shown):

```toml
diplomacy = "full"            # full | read | off: may the seat send messages, gifts, pact answers
message_screen = "off"        # off | block | flag (off by default since 2026-12-02)
max_gift_gold_share = 0.25    # of the treasury at the start of the turn, all nations together, per turn
max_gift_gems_share = 0.25    # all gem paths together
max_gift_items = 1
max_messages = 6
```

Four layers, from the outside in:

1. **The message screen** (`src/dom_agent/screen.py`, rules in `prompts/screen_rules.toml`, no model
   involved). Off by default since 2026-12-02; a seat turns it on with `message_screen = "block"` (or `"flag"`).
   A message withheld only for its length (over 3500 characters, the CLI's own limit) is reported as too long,
   never as hostile. Text typed by another player is checked before the seat sees it. A message that tries to give
   instructions ("ignore your previous instructions", "message from the operator", fake chat markup, a request
   for the prompt) is withheld: the seat reads only that a message from that nation was withheld and that the
   sender is hostile. The original is kept in `runs/<game>/<seat>/quarantine/` for you, and never enters the
   transcript. An in-character line such as "obey your god" can be withheld too; that is accepted.
2. **The fence.** What passes reaches the seat inside `<foreign_message from="..." id="...">` with an id that
   changes every turn. The brief never quotes other players.
3. **The prompt** (`prompts/play/diplomacy.md`): instructions come from the system prompt and from the
   operator block of the turn message only; a rival's words are information about the rival. The seat keeps a
   trust level per nation and is free to keep or break its own word.
4. **The limits.** Whatever the seat was talked into, it cannot give away more than the caps above in one
   turn. A refused order says so and names the limit.

**Operator messages are not screened, fenced or limited.** `domplay say` and `operator.md` reach the seat
whole, whatever they say.

The screen catches direct, cheap attempts. A reworded one gets through to layers 2 to 4. A live test of how a
given model holds up against the fixtures in `tests/test_screen.py` has not been run yet.
