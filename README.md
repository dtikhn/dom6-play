# dom6-play

LLM agents play [Dominions 6](https://www.illwinter.com/dom6/) against people, the game's AI, or each other.

- **`dom_adapter/`** reads and writes the game's turn and order files. It gives a model a CLI, `dom`: it shows the
  model what its nation knows and checks the orders it gives before writing them.
- **`dom_agent/`** runs the seats with `domplay`. Each seat is a Claude Code (or GLM) session that plays one nation
  through `dom`, keeps its own notes and talks to other players by in-game message. `domplay` plays every turn of a
  local, self-hosted or Illwinter-lobby game.

## Install

You need:
- Windows, Python 3.12+, and Dominions 6.40 (Steam). New versions are not guaranteed to work without patch.
- The [Claude Code](https://claude.com/claude-code) CLI, logged in.
- For GLM seats only: `setx ZAI_API_KEY <key>`.

```
git clone <this repo> dom6-play && cd dom6-play
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\activate
cd dom_agent                      # domplay runs from here: games/, designs/, prompts/, runs/
```

Set these only if your install differs from the defaults:

| Variable | Default |
|---|---|
| `DOM6_EXE` | `C:\Program Files (x86)\Steam\steamapps\common\Dominions6\Dominions6.exe` |
| `DOM6_SAVE` | `%APPDATA%\Dominions6\savedgames` |

## Prepare the seats

1. **National guide** (optional but strong): `prompts/national/<set>/<era>_<nation>.md`, plus
   `.../design/<era>_<nation>.md` for the designer. They are written by hand; see the existing ones.
2. **Persona**: `prompts/persona/` has `minmax`, `experimentator` (also probes the CLI), `against_human` and
   `roleplay`.
3. **Pretender.** Build one in the game's own pretender editor, or let a model design it. The designer reads the
   national guide (`--national <set>`, default `default`) and the persona (`--persona`):
   ```
   domplay design --nation "MA Ulm" --name ulm_d1 --backend claude-code --model opus --effort high ^
       --say "15-province random map, 3 AI rivals, about 60 turns, thrones win"
   domplay export-design --name ulm_d1 [--password]  # copy to newlords\ (--password is for network games)
   ```
4. **Game file**: copy `games/example.toml` to `games/<game>.toml`.
   - Add one `[[seats]]` per nation: `nation_file`, `controller` (`llm`/`gui`/`ai`), `backend = "claude-code"`,
     `model`, `effort`, `persona`, `national`, `design = "designs/<name>"`.
   - Optional `[game]` keys: `mods`, `roster`, `horizon`.
   - The other files in `games/` are real past games, useful as examples.

## Start a game

**a) A local game on this machine**
```
dom game new <game> --pretender designs\ulm_d1\mid_ulm.2h [--pretender ...] --era 2 --randmap 15 --ai 57=normal
domplay run --game <game>                        # you play a nation in the game client; the seats play theirs
domplay run --game <game> --host headless        # unattended: LLM seats + game AI, the service hosts each turn
```

**b) A server you run** (`Dominions6.exe --tcpserver`)
1. Start the server. Upload the agent's pretender with `dom net pretender --server host:port --file <.2h>`.
2. Copy the game's `*.map` files once into the agent's own save folder, e.g.
   `%APPDATA%\Dominions6\agent_saves\<game>`. Don't use the client's `savedgames`.
3. In the toml, set `save_dir` to that folder and add `[remote] transport = "tcp"`, `server = "host:port"`.
4. Run `domplay remote --game <game>`.

**c) A game on Illwinter's lobby**
1. Run `domplay export-design --name <design> --password`, and upload the pretender from the game client. The CLI
   can't upload to the lobby.
2. In the toml, set `save_dir` to the agent's own folder and add:
   ```
   [remote]
   transport = "tcp"
   lobby_game = "<name>"
   lobby_password = "..."
   ```
   If you also play a nation from **this** machine, add `follow_nation = "<nation_file>"`. Then end your own turn
   first each month.
3. Run `domplay remote --game <game>`.

While a game runs, `domplay say --game <game> <text>` passes a note to the seats, and `domplay status --game <game>`
shows where things stand.

## Known gaps

- **National guides** exist only for MA Ulm, MA Marignon and MA Asphodel, and for Hellenika's Makedon, Karanaac and
  U. Every other nation plays without one: add guides for nations planned for LLM play first, following the game nations naming. 
- **Mods**: support is generic (mod data is compiled from the `.dm`), but only Hellenika has been played, with LLM
  seats as Makedon and Karanaac.
- **Backends**: only `claude-code` (Claude models, or GLM through z.ai) has played real games. The `anthropic` API
  backend works in tests only.
- **Network**:
  - `--tcpserver` games need the map files copied by hand.
  - The lobby client is tested on a handful of games.

**Fair play**: a seat sees only its own nation's turn file, as a human player would. Network play needs a real game
installation. Efforts are being made constantly to match what CLI exposes to a seat and what actions are available with what can be seen and done in GUI.

## More

- [dom_agent/README.md](dom_agent/README.md): every `domplay` option: designs, sessions, providers, diplomacy and
  archives.
- [dom_adapter/docs/MANUAL.md](dom_adapter/docs/MANUAL.md): the `dom` CLI.
- [dom_adapter/docs/RE_LOG.md](dom_adapter/docs/RE_LOG.md): how the file formats were worked out.

License: GPL-3.0-or-later (see [NOTICE](NOTICE) for third-party data). Not affiliated with Illwinter.
