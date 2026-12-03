# Reverse-engineering log

Every confirmed field in the format tables must point at an experiment here.
Experiment ids: E<number>. Status words: confirmed / hypothesis / refuted.

## E1 Trailing 16-bit checksum (confirmed, 2026-11-05)

- Candidate from dom6-ai-assistant (`pretender.py`): sum over a 256-entry glibc `random()` table.
- Tested on 27 local files: all 22 pretender files, LADEr trn + 2h, ttt1 2h, test1 trn, dom6ea_ trn (3.4 MB): all match. `ftherlnd` stores 0.
- Cross-checked against the game: `--verify` log line `checkcrc done. len 24668 crc 58186 readcrc 58186` for test_god/modnat_202.2h; our `checksum()` returns 58186.
- Implementation: `src/dom_adapter/binio/checksum.py`; test `tests/test_checksum.py` covers every fixture.

## E2 File header (confirmed)

- Layout in `src/dom_adapter/fileformat/header.py`. All 46 fixture files parse and the header sentinel 0x3102 is found in every one.
- Secret-string rule (passwords): key starts 0x78, `key = (key + plaintext) & 0xFF`. The alternative ("+ ciphertext") produced garbage and a wrong sentinel. Decided by `decode_secret` on LADEr files without printing the password.
- Names from the game's own `.chk` output: `serial` = first header int (100000 = 0x186a0), `gamenbr` = game id (21768 for test_god), `compnbr` = last header int (18203 for test_god 2h), `turnnbr` = turn.
- A game folder's `<nation>.2h` at turn 0 is the pretender file copied in at game creation (file_type 0, turn 0).

## E3 `--verify` oracle and checksum enforcement (confirmed)

- `DOM6_SAVE=<dir> Dominions6.exe --nosteam -T -ddd --verify <game>` runs without a window, exits 0, writes `<game>/<nation>.chk` and `<game>/ftherlnd.chk`, and `log.txt` in the install dir.
- OK output:
  ```
  2h file is OK!
    gamenbr 21768
    turnnbr 5
    serial 100000
    stardate 5940
    compnbr 18203
  Fatherland file
    gamenbr 21768
    turnnbr 6
    stardate 11587
  ```
- One flipped byte at offset 2000 of the 2h: `.chk` says `Error: corrupted file`, log says `crc 16458 readcrc 58186`. The checksum is enforced.
- Wrapper: `src/dom_adapter/oracle/game_exe.py`.
- Other env vars in the exe: DOM6_CONF, DOM6_DATA, DOM6_LOCALMAPS, DOM6_MODS, DOM6_SAVE. Log file is always `<install>/log.txt` on Windows.

## E4 Settings / calendar / password list / planes (confirmed on 621-638)

- Dom5 `GameSettings609` layout holds for Dom6 with one addition at version 638: an xstr `version_string` ("version 6.37") after the 3 trailing bytes and before the i16 sentinel 0x1501.
- Mod list count is `u16`: 0xffff = no mods, otherwise entries = count + 1.
- Calendar: (i32 key, i32, i32) until -1, then i32 0x205b. Meaning unknown.
- Password list: i32 count then that many secret strings. 500 (all empty) in ftherlnd. A trn has no password list (corrected in E26: its "count 0" was plane 0's key).
- Planes: i32 key, name, map file, image file, i8, i32 first province, i32 last province, i32, i16 0x159a; until key -1. Then two u16 (1 and 2; LADEr trn has 0xffff, 2).
- Implementation: `fileformat/settings.py`.

## E5 Province records, Dom6 layout (structurally confirmed on all 638 files)

- Oracle: record boundary = i16 0x21a followed by next province id or u32 0xffffffff (`tools/land_bounds.py`, `tools/fit_land.py`). All 1 400+ records of the eight 638 turn files fit.
- Differences from Dom5: 12 site slots (24 bytes) instead of 8; six i8 scales, a u16 and a u8 (dominion?) and a constant u16 0x163 after province defence; the nation list after that is TerminatedVec<i16 key, (u8, u8)>; population at list end + 12 (six unknown i16 before it); terrain masks are u64 (current and base); map x/y i16 after them; the per-province list before the event log uses the packed-int codec (one byte below 128, 0x81 + i16 otherwise, 0xff ends); the tail is a recruitment queue (u16 commander count, u16 unit count, ids, 12 bytes, gold costs) with no trailing 4 x i16; one extra i16 before the sentinel.
- Owner offset check: counting records whose u16 at (name end + 34) equals the player's nation gives 17 hits (all owned provinces) in test_la_tienchi; +36 (fort owner) and +38 also match, +44 is province defence (10/20/25 values).
- Implementation: `fileformat/land.py`.

## E6 Nation records (structurally confirmed)

- TerminatedVec<i32 key, Kingdom, -1>; record starts with i16 0x3102 and ends with i16 0x2286; end found structurally (`tools/kingdom_bounds.py`). Keys 0..4 are placeholder nations, then the game's nations.
- Head per Dom5: sentinel, i32 (1235 for own nation, gold?), 6 x i16 (contains nation id twice), i16 controller (1 human), i16, i32 count (252) + that many i16 lab item slots (-1 empty).
- Implementation: `fileformat/kingdom.py` (remainder kept as blob).

## E7 Unit records (structurally confirmed)

- Fixed 173-byte records: i32 unit number + 169-byte payload; keys strictly increasing; list ends with -1. Type id at +32, owner nation at +64 (hypotheses from reading values). Corrected later (see `fileformat/unit.py`): hp +34, location +36, age +62.

## E8 Commander records (structurally confirmed)

- i32 cnr, xstr name, fixed 205-byte block; list ends with -1. Block offsets match the dom6-ai-assistant order block: unit link +0, 10 squad slots +4, parameter +116, spell queue +136, order +164, gems +165, placement +176/+181, formations +200. Own commanders in test_la_tienchi show order 4 (research) for mages and parameter = destination for order 0 scouts.
- After the commanders: 500 per-nation-slot records (sentinel 0x3102, six scale bytes, strings, end 0x0bac), then a u16 list and mercenary records. Not parsed yet.

## E9 Pretender design record (confirmed structurally on all pretender files and 500-slot lists)

- i16 0x3102, six i8 scales (order, productivity, heat, growth, luck, magic), xstr title (epithets in trn, empty in pretender files), i32 awake (0/1/2), i32, i32 "chassis_ext" (non-zero only for the mod nation, then three more i32), i32 count, i32 0, count x i32, xstr god name, two xstr, i16 0x0bac.
- In a pretender file the body is: unit record (173 bytes, key = unit number), commander record (cnr, name, 205-byte block), design record, 18 trailing bytes, checksum.
- In a trn: after the commanders, TerminatedVec<i32 slot, design, -1> with 500 entries (one per nation slot).

## E10 Order file (.2h) layout and the nation-level region (partial)

- .2h body: TerminatedVec of the player's own provinces (same land layout), then the player's own nation record (0x3102 ... 0x2286, not terminated), then the same nation-level region as the trn, then own units (173-byte records) and own commanders (205-byte blocks) near the end.
- trn after the designs: i32 own nation id, u16 list until 0xffff (40 entries at turn 7, 306 at turn 24: known spells?), research levels block (7 x i16 + progress, "research points"), mercenary records (marker 0x68bc = 26812, name, numbers), a 0x3102-keyed record, then messages as rolling-XOR secret strings prefixed by (i16 nation, i16 -1), then battle data.

## E11 First written order executed by the game (confirmed, 2026-11-05)

- `tools/exp_move.py` on a scratch copy of test_la_tienchi (trn and 2h both turn 24): commander 65 "Erectus" (order 0 defend, province 19) patched in the .2h to order byte 1 and parameter 15 (adjacent owned province), checksum recomputed.
- `--verify`: "2h file is OK!", crc 50051 = readcrc. Headless `-g` hosted turn 25; the new trn shows Erectus in province 15 with order 0 and parameter 15.
- Confirms: trailing checksum algorithm, commander block = cnr + name + 205 bytes with order at +164 and parameter at +116, and move = order 1 + destination.

## E12 Controlled GUI diffs, vanilla 6.37 (2026-11-06/07, corpus/snaps/van3 turns 7 and 21)

One-action .2h snapshots made by the user in the GUI (notes in `corpus/snaps/van3/t07_notes.txt`, `t21_notes.txt`); diffs annotated with `tools/diffmap.py`. Every action isolates to a few bytes. Findings, all now in the field tables:

- Commander block (offsets from the name end): +4 five i32 squad ids; item slots i16 at +24/+26 (hands), +40 (missile), +48 (head), +54 (body), +56 (feet), +58/+60/+62 (misc); +116 i32 parameter (destination, spell, item, fort type); +120 ritual gem cost or 2nd waypoint; +124 ritual target province or 1 when a 2nd waypoint is set; +128/+132 -1 while a ritual is set; +136 five i16 script slots (spell id, -3 hold, -5 attack, -6 fly and attack, -1 empty); +150 i16 nonce rewritten by the GUI on any change (the host does not need it, E11/E13); +164 order; +165 nine u8 carried gems F A W E S D N G B; +176/+181 five i8 squad x/y; +186 five u8 squad battle order (1 attack, 2 fire, 6 hold and attack); +191 five u8 squad target (0 none, 2 archers, 5 closest, 8 large monsters, 9 rearmost); +196/+197 own x/y; +198 own battle order (1 attack, 5 cast spells, 7 retreat, 10 stay behind troops); +199 own target; +200 five u8 formation (0 box, 1 line, 2 sparse, 3 skirmish, 4 double line).
- Order codes seen written by the GUI: 0 defend (only the order byte changes, parameters stay), 1 move, 2 sneak, 3 patrol, 4 research, 6 preach, 7 search sites, 9 ritual, 11 forge, 18 lab, 19 temple, 20 fort (parameter 1 = palisades), 30 pillage, 60 monthly ritual. Simple orders zero the parameter.
- Unit record: +23 bit 0x80 conservative gem usage; +28 i32 squad id (-1 = not in a squad, "to garrison" sets -1). Squad ids are random 0x13xxxx values; a unit transfer creates a new squad on the receiving commander.
- Nation record (serde_dom5 layout, confirmed): +2 gold; +14 capital; +22 lab items (i32 count 252, i16 slots, 0 = emptied, -1 = never used); mercenary area 20 i16 after the first arrays (bid[10], province[10], hypothesis); pretender name xstr; i32 500 + three 500-entry i16 arrays; i32 unfinished flag (1 while the turn is open); 10 i8; 10 i32 (gems F A W E S D N G B + one more); three (u8 size, i8 len, data) lists; 0x2286. All 638 kingdom records (181 files) parse with this layout.
- Nation block (after the kingdom in the .2h, after the designs with a leading i32 nation id in the .trn): known spell i16 list (-1 terminated), 7 i16 research levels, 18 bytes, i16 research points (hypothesis), 14 bytes, 20 i16 research queue (-1 terminated, memmove on removal, second half semantics unclear), 8 trailer bytes.
- Province record: `buildings` u32 bit 16 temple (E13), byte 3 fort type. Recruitment queue = the front lists (`comrec_count`, `unitrec_count`, ids, gold costs); the trailing `recruit_queue` structure is the repeat-recruitment list. Gold costs written by the GUI: militia 7, archer priest 13, soldier priest 15, baculite 19 (basecost 10000+x in the CSV is not x; the writer leaves 0 and the host charges the real cost).
- Diplomacy: after the commanders, TerminatedVec<i32 index, (i16 nation, u8 kind, i32 value, secret text), -1>; kinds 0 message, 1 gold, 2 item, 4 NAP proposal, 10+path gems. Then 5 constant bytes and the checksum.
- End Turn: header status (+30) 1 -> 0 and the nation unfinished flag 1 -> 0.
- GUI mirrors every cost immediately (gold for temples, lab, PD, recruits, gifts, bids; gems for rituals, forging, carried gems, gifts). The writer mirrors gems and the costs it knows.
- `tools/replay_snaps.py` replays 47 snapshot pairs through the writer: byte-identical except the nonce, random squad ids, unknown recruit costs and stale parameters the GUI cleared as a side effect. `tests/test_orders.py` keeps 33 of them as regression tests.

## E13 Batch of written orders hosted headlessly (2026-11-07)

`tools/exp_e13.py`: turn 21 of van3 (scratch copy), 25 orders written with the tree-based writer into Ind's .2h (patrol, forge, sneak, two rituals, temple, squad split, attack move, move, preach, unit transfer, site search, squad settings, script, placement, equip, carried gems, conservative gems, research queue, recruit, PD, message, gold gift, NAP, end turn), Pythium's .2h end-turned, both `--verify` OK, `-g van3` hosted turn 22.

- Executed: patrol and preach persist; sneak moved the scout; Summon Ogres produced 5 Ogres and cost 7 earth; Astral Projection cost 5 astral; the Enchanted Pike appeared in the lab; the temple flag of province 53 is set; the attack move produced a battle in 24 (Saisonie lost); the transferred squad of 12 is with its new commander; script, placement, item, carried gems and the conservative flag survive into the new turn; the research queue persists; 2 militia were recruited in 47 with cost 0 written; PD 47 went 1 -> 3.
- Rejected by the host: `move` of a commander inside a besieged fort, logged as "has an invalid host_order 1 (lnr 40, myland 1, myfort 1, lab 0, sneaking 0)". The host validates orders itself; the log line is the hook for reporting rejected orders.
- Not verified yet: receipt of the message, gift and NAP on Pythium's side (messages are not parsed), fort completion, exact gold accounting.

## E14 A .2h synthesized from the .trn is accepted and hosted (2026-11-07)

Motivation: after a host the GUI's `.2h` keeps the old turn number (t20_hosted:
turn-19 .2h beside a turn-20 .trn; Pythium's .2h stayed at turn 10 while turns
11-21 were hosted); only opening the nation in the GUI writes a fresh one.
Unattended play needs that file without the GUI.

Projection rule (`fileformat/twoh.py`, verified byte-for-byte on the two clean
same-turn pairs t21_00_opened and t07_24_end_ind; t07_00_opened is still the
turn-0 pretender file and is not a pair): header copied with file_type 0,
status 1 (0 after End Turn) and compnbr; lands with owner == nation in trn
order; the nation's kingdom record with `unfinished` 1 (0 after End Turn);
the nation block without its leading nation id; units with nation == nation
with bit 0x08 of byte +24 cleared (always a commander's own unit that arrived
or was hired that turn: hypothesis "new this turn", cleared by the GUI);
commanders whose unit is among those; empty diplomacy; tail 00 02 31 00 00.
compnbr is a 15-bit number constant within one GUI process and different per
launch (8851, 10263, 18070 across the t21 snapshots; the exe has a
`getcompnbr` routine); the trn carries 0. `dom init` writes a random one.

Run: `tools/exp_e13.py --synth --pythium-stale` (same 25 orders as E13 on a
synthesized base with compnbr 16856, Pythium's turn-10 .2h untouched).
`--verify` OK for both nations; `-g van3` hosted turn 22. Outcomes match
E13: patrol and preach persist, the scout sneaked, the rituals were paid
(earth 26 -> 19, astral 49 -> 43), the Enchanted Pike is in the lab, the
squad transfer, script, placement, item, carried gems and conservative flag
survive, the research queue persists, 2 militia were recruited in 47 and its
PD went 1 -> 3. Conclusions: the synthesized file is indistinguishable from
the GUI's for the host; a random compnbr is fine; hosting with `-g` does not
wait for a human whose .2h is stale (that nation simply gives no orders).

## E16 Creating a game headlessly with --newgame (2026-11-07)

`Dominions6.exe --help` (saved in full by this session) lists `--newgame
Create a new game and exit (for scripted game creation)` with the new-game
options (`--era --randmap --mapfile --research --indepstr --magicsites
--eventrarity --richness --hofsize --thrones --renaming --nocheatdet ...`),
the AI flags (`--easyai/--normai/--diffai/--mightyai/--masterai/--impai N`,
`--closed N`) and the network flags (`--tcpserver --tcpclient --tcpquery
--ipadr --port --preexec --postexec --statusdump --statuspage`).

Recipe (works): create `<save>/<game>/`, copy each human nation's pretender
file in as `<era>_<nation>.2h` (`newlords/mid_ind_0.2h` -> `mid_ind.2h`),
then run from the install folder with `DOM6_SAVE=<save>`:

    Dominions6.exe --nosteam -T -dd --era 2 --randmap 10 --normai 60 --renaming --nocheatdet --newgame <game>

The log shows `cng: Setup nation 56/60/67`, `Load user created god` for the
two pretenders, the AI nation set up without one, and `createfileheader ...
turn 1` for ftherlnd and both humans. Result: `ftherlnd`, `mid_ind.trn`,
`mid_pythium.trn` at turn 1, the two `.2h` still the turn-0 pretender files
(so `dom init` is needed before the first orders), random-map files. About
3 minutes, mostly map generation. `dom game new` wraps this.

Failure mode seen first: the late-era pretenders in `newlords` (`late_ctis_0`,
`late_tienchi_0`, made in October with the mod installed) abort creation
with `bc: king has bad mnr (p109 c94 u2380 m8390)` ("Något gick fel!",
exit 1): monster 8390 is a mod chassis. Pretenders for a vanilla game must be
designed with no mod enabled; the May 2024 `mid_ind_0` / `mid_pythium_0`
files are vanilla.

Also seen in the E14 host log: `Ind had an unexplainable increase of wealth
(gold 300, gems 0, items 0) this turn. This could be caused by cheating.`
The writer does not mirror the temple cost (and recruit costs it cannot
derive) in the kingdom's gold, so the host's cheat detection notices. Local
games are created with `--nocheatdet` until the writer mirrors every cost.

## E17 Gold costs the GUI mirrors in the .2h (2026-11-07)

From consecutive controlled snapshots (`dom re diff`, corpus/snaps/van3):
- Temple (t21_33 -> t21_40, Ind): kingdom gold 676 -> 376 when the order is
  given. Lab (t21_40 -> t21_41): 376 -> 76, but that step also replaced
  commander 106's temple order by the lab order (order 19 -> 18): +300
  refund, -600 lab. So MA Ind: temple 300, lab 600 (the default). This is the "unexplainable increase of wealth
  (gold 300)" the host logged in E14: the writer did not deduct the temple.
  The writer now deducts temple and lab gold (refunded when the order is
  replaced) with a per-nation table (`staticdata/costs.py`, Ind's temple confirmed,
  everything else default with a COST_DEFAULT warning). `temple` is a golden
  case in test_orders.
- Fort (t21_41 -> t21_42): not a clean pair (the capital's commander queue
  was emptied and several orders changed in the same step); the fort cost is
  not mirrored yet (COST_UNKNOWN warning). Needs one clean snapshot.
- Recruitment (t07_06 -> t07_07, t21_43 -> t21_44) [the treasury part is wrong,
  superseded by E18]: the treasury does not
  change when units are queued; the queue entry carries the price per unit
  (militia 7, Soldier Priest 15, Baculite 19, Abbot Sage 150, Bishop Vicomte
  160, Abbot Magus Supreme 470). The ported dom6inspector formula
  (`costs.unit_gold_cost`) reproduces the troop prices exactly; commander
  prices come out 3-4 gold high unless rounded down to a multiple of 5
  (hypothesis, fits 150 and 160). Abbot Magus Supreme (random pick, slow to
  recruit, research bonus 4) is still off: open. The host computes recruit
  prices itself (E13/E14 wrote 0 and no gold discrepancy was flagged), so
  these prices are cosmetic for the host but matter for exact mirroring.
- Corrections from the user (2026-11-07): the Dominions 6 defaults are
  temple 600 and lab 600 (many nations differ, temples especially; Ind's
  temple at 300 is a nation price, its lab is the default). Forts: the first fort in a province is almost
  always Palisades at 1000 gold, upgradable to Fort and then sometimes
  Citadel (about 600 each), with nation variants. The writer mirrors a first
  fort at 1000 (COST_DEFAULT warning) and leaves upgrades unmirrored
  (COST_UNKNOWN). The GUI's treasury display subtracts queued recruits as a
  preview and refuses to queue beyond the gold available; the file keeps the
  full treasury (the host charges at hosting). The queue persists across turns and
  is paid at hosting (t21_00_opened: 1277 gold queued against a 676
  treasury), so the writer only warns (LOW_GOLD) when this turn's additions
  exceed the gold left after buildings.

## E12 addendum: alchemy (2026-11-07)
t21_32 -> t21_33: only the kingdom gem pools change (air 27 -> 21, astral
44 -> 47). The user confirms alchemy is not an order in the GUI: pools are
edited on the spot and the only undo is redoing the turn. Rate 2 gems -> 1
astral pearl. Writer: `alchemy` (test case `alchemy`, byte-identical).

## E18: constraints module, nation attributes and the dry-run oracle (2026-11-08)
- Rules moved out of `orders/validate.py` into `dom_adapter.constraints`
  (registry of small rules per order kind, a `Context` derived once, findings
  with `evidence`); behaviour-preserving for every golden case in
  `tests/test_orders.py`. Policy: a rule blocks only when confirmed,
  hypothesis rules warn, `--strict` promotes. `dom rules`, `docs/RULES.md`,
  `dom order ... --check`, `dom orders apply --check`.
- Prices in one place (`constraints/knowledge/prices.py`): measured value
  (`constraints/data/measured/prices.json`: MA Ind temple 300, lab 600 from
  E17) > decoded nation attribute > data column > manual default, every
  answer with evidence. The writer deducts from the same quotes.
- Nation attributes decoded from `attributes_by_nation.csv` (the inspector
  labels them unknown): 133 = `#templecost` (Ind, Man, Marverni, Eriu, Yomi,
  Rus, Oceania, Nidavangr, LA Pangaea, Feminie, Piconye 300; Uruk 900; Ragha
  and Gath 1200; manual 3.4.4 names Man, Marverni half and Gath double),
  134 = `#labcost` (all three Arcoscephales and EA Pyrene 300; manual 3.4.5
  names Arcoscephale), 136 = `#castleprod` (Ulm 25), 138 = `#templepic` (not
  a fort), 351 = `#fortera` override (hypothesis), 353 = `#homefort` (equals
  the capital fort byte in every fixture: Ind and Pythium 13 Fortified City),
  354 = `#buildfort`, the first fort instead of Palisades (Pythium 1, Rus 27
  Fortified village; Ind absent -> 1, consistent with E13's fort type 1).
  Hypothesis until X1a measures a second nation.
- Fort types 1-30 and the modding manual's fort commands (p48-49:
  `#fortera 0-4`, `#fortcost <extra %>`, `#homefort`, `#buildfort`,
  `#builduwfort`, `#buildcoastfort`) plus the game manual's tier table
  (3.4.3.1 and the table under 3.4.3.4: Palisades 1000/5 months/admin 15/com
  +0, Fortress 600/3/30/+1, Castle 600/3/45/+1, Citadel 600/3/60/+2, Grand
  Citadel 1000/5/70/+2) are `constraints/data/forts.json`; the writer now
  deducts the tier price for upgrades too (COST_DEFAULT, hypothesis).
- Rules stated by the user: every ritual of every nation needs a lab, every
  forge needs a lab, and a spell's listed gem cost is the minimum: a family
  of rituals (Astral Projection among them) takes extra gems to extend the
  duration, one gem per extra turn (manual 8.5.2 adds that some give three
  months per gem). That explains t21_11: Astral Projection gemcost 2, the GUI
  wrote 5. `gemcost` was not wrong.
- Correction to E17: the GUI does mirror a recruit's price in the file. The
  golden case `garrison_unrecruit` (t21_44 -> t21_46) is byte-identical only
  because the writer refunds 7 gold on unrecruit, and `apply.recruit` deducts
  on queueing. "The treasury does not change when units are queued" above is
  wrong; the GUI deducts when queueing and refuses recruits beyond the
  treasury. The validator therefore blocks (`NOT_ENOUGH_GOLD`) a recruit that
  exceeds the gold left after this turn's earlier orders, instead of the old
  double-counting `LOW_GOLD` warning.
- Format fixes: the underworld map (`__under_*.map`, numbered 1..41) was
  merged onto surface ids; planes are now shifted by `first_prov - 1`
  (65..105 in van3), so capital 35's neighbours are [20, 24, 33, 45, 46]
  again. Spell `path1 = -1` no longer decodes as blood; item paths (letters)
  decode; a spell is a ritual when `effects_spells.ritual` says so, not when
  it costs gems; forge gems follow the inspector's formula
  (`forgeCost[level] x (1 + itemcost/100)`, both paths).
- Oracle: `dom game dryrun` (oracle/dryrun.py) hosts a copy outside the save
  directory and reports rejections, cheat deltas, dropped recruits and
  building changes; `oracle/experiment.py` is the harness (orders through or
  past the validator, gold/gem overrides for the under-deduct price probe,
  one host, `record()` to `tests/fixtures/oracle/<topic>.jsonl`,
  `tools/oracle/promote.py` into the measured data). `tools/oracle/exp_e13.py`
  reran E13 on it: hosted 21 -> 22, both files verified, exactly the one
  known rejection (Peitevins, order 1, lnr 40, myfort 1), no cheat warning,
  Ind gold 676 -> 395. The newtest scratch game dry-ran 3 -> 4 in the scratch
  copy with the real folder left at turn 3. New host-log regexes for
  `Move order ... is illegal`, `failed reading 2h file` and `Hosting turn`.

## E19: host experiments for the order constraints (2026-11-08)
Harness `oracle/experiment.py`, hosts in `tools/oracle/exp_phase1.py`, raw results in
`tests/fixtures/oracle/raw/`, promoted values in `src/dom_adapter/constraints/data/measured/`.
Base: van3 turn 21 (snapshot t21_00_opened) on a scratch copy; about 7 s per host.
- Price probe: write the order but keep the treasury as it was; the cheat line
  then reports what the host charged. Ind: temple 300, lab 600, Palisades 1000
  (also from the GUI's own t21_41 -> t21_42: 76 + 600 lab refund + 617 queue
  refund - 1000 = 293). Ritual gems: the host charges exactly the gems written
  (Astral Projection with 3: 'gems 3'). Forge gems are per item, not the
  inspector formula: Enchanted Pike 5, Blacksteel Sword 2 (formula 5), Smasher 5
  and Star of Heroes 5 (formula 10), the same for any smith. The exe carries
  per-item cost modifiers the inspector CSV lacks (a 4b data-table task).
  The cheat check is computed from the orders as written, before the host
  validates them: a rejected forge still counted. Its line reports every
  component, negatives too (clearing a carried-over queue with the treasury
  kept showed 'gold -1277').
- Host-order rejections ('invalid host_order N (lnr, myland, myfort, lab,
  sneaking)'): research without a lab and research by a non-mage (order 4);
  rituals without a lab and by a caster without the path (9); forging without
  a lab (11); become_prophet while a prophet exists and by the pretender (10).
  The 'lab' flag matched the decoded bit (buildings & 0x100) in every province;
  a lab built in 32 set it. 'myfort' is 1 in provinces without a fort too: the
  flags are context, not the condition. Accepted silently: a temple where one
  exists (the gold spent), Palisades in a Fortified City (left under
  construction), gems taken in a province without a lab, gems and items passed
  across provinces (GUI rules the host does not police).
- become_prophet (code 10) confirmed: 'appointing 199 as prophet', the unit's
  +15 bit 0x02 appeared, its holy path went 0 -> 3 at commander +163; of two
  commanders ordered, one became prophet.
- Recruitment: capital-only, fort-only and no-fort units queued in the wrong
  place were dropped; a foreign nation's unit was dropped; Mirror Guard (max 3
  a month) bought 3 of 5. A province without a fort gives 1 commander point a
  month (one of two Rec-1 commanders bought, a Rec-2 commander bought in the
  second month: points accumulate); a Palisades province bought a Rec-2 and the
  capital a Rec-4 commander. Open: a Rec-2 commander queued in 47 or 53 (no
  fort, no temple) was dropped while one in 33 (temple, lab) waited.
  Removing a recruit queued on an earlier turn and refunding its price raises
  no cheat line: the host credits removed queue entries, as the GUI does.
- A fort order needs the province's `under_construction` set to the fort type,
  as the GUI does (t21_41 -> t21_42); without it the host aborts the turn for
  everyone ('Något gick fel! kdv: bad f'). The writer now sets it and restores
  it when the order is replaced (test_fort_order_matches_gui).
- CD key: two fresh order files with the same header serial (every file of one
  installation) make the host drop one nation's orders ('reg nbr violation 67
  (100036) 56 (100036)', 'CD key violation ... Your orders have not been
  executed'; the logged number is serial ^ 0x64). Pythium's file with serial+1:
  both nations' orders ran. `dom write` / `dom init` now write a per-nation
  serial; `dom game host` reports `cd_key_violations`.
- Headless runs of one install share `log.txt` in the install folder; probes
  ran on a private copy of the install (DOM6_EXE) next to the player's own
  dom_agent game. A host that aborts showed a crash dialog and hung until
  `--nocrashbox` was added to every headless run.

## E20: border flags and temperature, from the cc20 run (2026-11-08)
cc20 (dom_agent, Late Age T'ien Ch'i vs Agartha, 20 turns, Opus 5.5 seats):
the host rejected 33 orders, 32 of them moves or sneaks across special borders
(`#neighbourspec`: 1 mountain pass, 2 river, 4 impassable, 8 road; the random
map writes 36 = 4 + 32 on impassable borders). Replaying every move of the run
against each turn's turn file:
- The province scale stored third (shown before as `heat`) holds Cold as
  positive: the 10-4 river between two +2 provinces of T'ien Ch'i (designed with
  +2 there) was crossed nine times; every river with a side at 0 or below was
  rejected, except the scout on turn 1 at (+2, 0). Manual 6.1: a river is frozen
  at Cold +1 on both sides; 9.4.1.2: winter adds a step of cold, summer one of
  heat, caves have no seasons. Fits: threshold +1 (not 0: 14-11 at (+2, 0) was
  rejected on turn 16, 18-22 at (+2, 0) on turn 3) and turn 1 in winter. The
  season of a turn is not decoded yet.
- Impassable 13-7: five rejections. Sneaking does not cross rivers either.
- The new rule (constraints/rules/movement.py, knowledge/borders.py) agrees
  with the host on 157 of 166 moves: 132 clean and accepted, 25 errors and
  rejected; 9 seasonal warnings split by season; 1 error accepted (a scout that
  then vanished). Exemptions (whole army flying, floating, swimming,
  amphibious or water-breathing for rivers; flying, floating or mountain
  survival for passes) are from the manual, not observed.
- `--via` was read backwards by both agents: the GUI writes the first hop as the
  parameter and the end as the waypoint (t07_03), and the CLI took
  `move C 4 --via 10` as 4 then 10. Now `--via` names the province passed first.
- Each nation sees other nations' provinces with scales 0, so the rule leans to
  warnings there (a 0 side can freeze in winter), not to false errors.
  (Corrected by E29: other nations' provinces show their real scales; ai40 has
  87/87 foreign province-turns with non-zero scales. Many independents read all
  zero, which is what a province without dominion has. The season is now
  decoded and the verdict is open or blocked.)

## E21: the host's verdicts made actionable (2026-11-08)
Rereading the cc20 host logs after E20:
- `illegal com: <name> in que <province> (liberal L, p <nation>)` and the same
  with `unit` is the host throwing a queued recruit out (cc20 host_t12: Agartha's
  Servant of the Oracles and Ktonian Reanimator in province 13, no fort; the E19
  recruit probes show the same lines for Abbot Sage in 32, Bishop Vicomte in 35,
  Baculite in 33/34, Cannibal Shaman Chief in 53). `parse_host_log` now returns
  them as `illegal_recruits`; `dom game host` names the nation file and the
  ledger `recruit` that queued it.
- The rejection line's lnr can be negative: Agartha's imprisoned pretender
  (Freak Lord, location -7 in the turn file) carried a research order that the
  host rejected on 11 consecutive turns; the CLI had accepted it. New confirmed
  rule `COMMANDER_NOT_ON_MAP`: any commander order for a commander whose
  location is negative is an error.
- Commander names are now indexed before hosting (`oracle/verdict.py`): a scout
  that dies in the turn (Ernst, host_t2) was unmatched before. Each rejection
  carries the order `kind`, the `candidates` with the ledger order each had
  `written`, and `why` (likely reasons from kind and flags, worded as guesses).
  Replayed over the cc20 archive: every rejection of turns 2, 3, 8, 15, 16 names
  its commander and the order as written (two commanders named Tulka in 13 are
  told apart by the kind they wrote).
- dom_agent puts this per seat into the next turn message (`host_report`).
- "Necromancer (1438) never recruits" (Agartha's notes): the archive shows it queued at the
  capital on turns 5 and 17 (415 gold, Rec 4), still queued in the next turn file both
  times with the Servant of the Oracles (Rec 2) waiting behind it, and removed by the
  agent (`order recruit 20 1438 --remove`) the next turn, both times. No host line. The
  capital is a Citadel (com +2); the manual says a province recruits only as many
  commanders a turn as it has commander points and that commanders can cost more than
  one. Reading: 1 + 2 = 3 points a month, a 4-point commander waits a second month and
  blocks the queue (hypothesis). `RECRUIT_COMMANDER_POINTS` now warns in fort provinces
  too (hypothesis evidence; no-fort provinces stay confirmed at 1 a month).
- "Cave Knights sometimes fail": 6 queued in 13 on turn 17, 5 arrived, 1 stayed queued
  (resources), as the manual says. Not a drop.

## E22: facts checked against the domsave review (2026-11-08)
A review of another author's parser (domsave, `others/dom6-save-parser/ANALYSIS.md` §10, §13)
listed facts we lacked; each was re-measured on our vanilla files before use.
- PD price: each new level costs its own number (old -> new = (old+1) + ... + new). GUI
  snapshot t07_06 -> t07_10 (capital 25 -> 30) debits 140, t21_42 -> t21_43 (47: 1 -> 2) debits
  2; both are now golden cases (`pd_capital`, `pd_other`). domsave's modded host runs agree
  (25 -> 12 refunded 247, 12 -> 30 flagged 387). The old "above 20 costs double" formula was
  wrong. `pd.gold` blocks a raise the treasury cannot pay. Lowering is not an order the CLI
  writes (`pd` adds levels only), so domsave's lowering probe was not repeated.
- Sacred recruits: domsave's writer refuses them without a temple ("the GUI refuses, the host
  does not"). The Dom6 manual says otherwise: 5.1.1.1 "Sacred units can only be recruited up to
  the home province's Holy limit, which is the same as the current maximum dominion. Units can
  be added to the queue beyond the Holy limit"; 17.53 Ind: "Every temple adds one to the sacred
  recruit limit" (the same sentence in 17.97 Piconye). No temple rule; `RECRUIT_HOLY_LIMIT` warns
  (hypothesis) when the nation's queued sacred units exceed the limit.
- Message text is latin-1 both ways; a character outside it (an em dash, Cyrillic) crashed
  `dom write`. `TEXT_ENCODING` now blocks at order time and `dom write` reports any
  serialization ValueError as an error envelope.
- Headers: all 142 local ftherlnd files (corpus, fixtures, cc20 turns, all headless-hosted)
  parse; each has a game password and an empty master password. domsave's "binary master
  password" decodes with our secret codec. A header that fails now gives `BAD_FILE`, not a
  traceback.
- Host probes (`tools/oracle/exp_e22.py`, van3 turn 21 on a private install copy, raw results in
  `tests/fixtures/oracle/raw/e22_*.json`). Two control hosts gave Ind 1581 and 1555 gold: the
  host is not deterministic, so gold differences of a few dozen are noise.
  - PD unpaid (`pd47` 1 -> 35, `pd35` 25 -> 40, treasury kept): both raises executed (capital PD
    40 in turn 22), **no cheat line**, gold within the noise. The host neither charges nor
    checks the PD price on vanilla 6.37: the GUI's debit in the order file is the only payment,
    and the cheat-line price probe cannot measure it. The writer keeps debiting at the GUI's
    price; levels above 30 stay hypothesis (a GUI snapshot would settle them). domsave's modded
    "12 -> 30 unpaid flagged 387" is not reproduced here.
  - Alchemy: hosting the GUI's own t21_32 (before) and t21_33 (6 air -> 3 astral) files gave
    astral 48 and 51; our written alchemy on t21_32 gave 51 too. The conversion takes effect:
    the pool is a host input on vanilla (domsave's modded control said the opposite).
  - Two-hop move (213: 32 -> 47 -> 53, 106: 53 -> 47 -> 33): after one host both stood in 47
    with order 1 (move) and parameter = the end province, param2/3 cleared; a second host with
    a fresh `dom init` file and nothing written brought both to the end. No order 78 (domsave saw
    78 once, modded): on vanilla the continuation is an ordinary move order, kept by `dom init`.
  - Missives to Pythium (message, 50 gold, 1 fire gem, item 143, NAP): all five arrived in
    Pythium's turn-22 file as messages from Ind ("A messenger has arrived", "We have received
    50 gold", "... 1 Fire gems", "... a magic Just Man's Cross", "A herald has arrived ...
    proposes peace"); the item is in Pythium's lab. The relation matrix did not change with a
    proposal alone.
  - Holy limit: 20 sacred Archer Priests queued in the capital (resources 118, 4 each, not the
    limit): 10 arrived, 10 stayed queued, none dropped. Capital dominion 7 + Ind's 3 temples =
    10, as the manual's two sentences read together. That is Ind's own rule: in general every
    five temples add one (player knowledge, not in the manual). Nation attribute 427 is set on
    exactly Ind and Piconye, the two nations whose manual entries say "every temple adds one".
    `RECRUIT_HOLY_LIMIT` uses dominion + temples // 5, or + temples for attribute 427
    (hypothesis: one measurement, Ind only).
  - Diplomacy kinds from prior art (`diplo`, `diplo_decline`, two hosts each): Pythium's NAP
    proposal reached Ind ("A herald has arrived from Pythium"). Ind's kind 5 (accept) the next
    turn: Pythium read "The proposed peace and non-aggression pact between Pythium and Ind has
    been accepted. ##EFF Non-aggression pact with Ind" and both relation entries became -13.
    Kind 6 (decline): Pythium got "the head of our herald has been returned", the text the AI
    nations' declines carry (van3 t18). Kind 3 (war on Ulm, an AI): a turn later Ulm sent "Let
    the war begin!" and an Ind-Ulm relation entry 12 appeared; the GUI's war encoding is not
    captured, so `declare_war` stays hypothesis. `nap --accept|--decline` are confirmed;
    `show diplomacy` reads negative relation codes as pacts.
- Not applicable to a structural parser: domsave's two gem-treasury prefixes, settings-layout
  variants, "lone 173-byte windows" and the unit "+141 instance id" (those are the next record's
  first bytes).


## E23: the turn file's news, parsed to the end (2026-11-08)
The `.trn` after the research block was one `unparsed` blob. It is now eight structural stages
(`fileformat/turnlog.py`); all 270 vanilla 6.37 turn files in corpus, fixtures and the cc20
archive parse to the end of the file with a byte-exact round trip. Layouts from domsave
(`others/dom6-save-parser`, scanner-based) were taken as hypotheses and re-derived in order:
- Mercenaries: `i32 index` (not the position), xstr name, 50-byte body ending in u16 0x68bc;
  -1 ends the list. Body: u32 leader cnr (hypothesis), u16 employer (0xffff none), u16 price
  (t21 Elephant Corps 146 = the GUI's "minimal bid 146"), 30 unknown bytes, u16 months,
  minmen, unit, count, recrate (all equal to Mercenary.csv), marker.
- Enchantments: `i32 index` + 42-byte record (u16 0x3102, 2 unknown, argument, spell, nation,
  province, months, 26 bytes); -1 ends. Empty in t21; after E13 (t22) it holds Astral
  Projection (643), Ind, province 7, 4 months. No global enchantment is in any 6.37 file.
- 10 x i32 (hall of fame by domsave; values look like commander numbers; hypothesis).
- Messages: i32 id, 8 x i32 selectors, i16 recipient (-2 everyone, nation + 1000 seen), i16
  source (-1 the world, else the sending nation), u8 type, text in the rolling-XOR `secret`
  codec (the password codec); i32 -1 ends. Types: 0 proclamation/world (also the host's
  cheat line and the CD-key notice), 1 event (selector 0 = province), 2 commander (cnr,
  province), 4 battle (seed, province), 5 scouting (province, uncertainty %, "about N",
  main unit A, flag, ?, ?, main unit B), 7 research, 10 retreat (province). Messages from
  another nation have source >= 5 (t18: the NAP declines from Ermor and Ulm, type 0).
  **Confirmed against the host**: `tools/check_messages.py` on cc20 turns 2-20: every one of
  2495 `msg to <nation>` paragraphs in `host_tN.log` occurs in that seat's turn N+1 file, and
  every one of the 467 messages' first paragraphs is in the log, scout reports excepted (the
  host does not log them).
- Item states: 2000 x i8 (-99 never made; the Enchanted Pike count went 29 -> 30 after E13's
  forge; hypothesis).
- Relations: u32 0x1e1f, (i16, i16, i8) until i16 -1, u32 0x1e47, then a second list of the
  same shape until i16 -1 (entries only in test_la_tienchi). Diagonal -99 marks the nations in
  the game; independents rows carry 9..21; after E13's attack Ind <-> Ermor became 5. No NAP is
  in force in any 6.37 file, so the codes stay raw.
- Statistics: u16 0x1e51, 8 bytes, i32 turn, i32 500, i32 count, 22-byte rows (u16 turn, u16
  nation, 9 x u16 not decoded: the score graphs), i16 -1, u16, u32 0x3102.
- Battles: `_vcr_VCR`, i32 version 4, province (0 = the arena), defender (nation A, 0
  independents), attacker (nation B), sides, seed, 2 unknown; the replay data (a blob up to
  the summary); summary magic `1e e3 01 00 42 43 44 17 19 64`, rows (u8 group: 0/1 attacker
  start/end, 2/3 defender start/end, 4/5 the province defence; pint unit type; u8 troops; u8
  commanders; lost mounts and kills, E28), 0xff, i32 0x22c. The battle's seed equals selector 0 of its battle message
  (all 34 battles checked). **Confirmed**: cc20 turns 2-20, the 29 battles in the seats' files
  are exactly the provinces of the host's `initbattle` lines; player-versus-player battles
  (t18 Omur, t19 Jankeep, t20 Sleepy Wolds) are in both seats' files with the same counts.
- CLI: `dom show messages|scouting|battles|battle <n>|mercs|enchantments`, `show diplomacy`
  now lists messages received from nations and the relation entries, `show summary` counts
  the news. Read only from the player's own `.trn`.


## E24: the score-graph statistics, income and upkeep (2026-11-08)
The statistics rows (E23: u16 turn, u16 nation, 9 x u16) carry the score graphs. A file of turn
T+1 holds one row per nation for every hosted turn up to T; every nation's rows are present in
the cc20 and van3 files (the GUI shows other nations' graphs only when score graphs are on or a
spy or ritual reveals them, so the CLI reads only the player's own row). Checked with
`tools/check_stats.py` on runs/cc20 turns 1-19, both seats (38 seat-turns):
- v0 = provinces owned after the hosting: equals the next file's owned count 38/38.
- v1 = forts: spot checks only (Agartha t20: 3 = its Citadel, Palisades and the besieged
  Palisades in province 6, counted by the province's `fort_owner`).
- v3 = gems gained in the hosting: equals gems(next .trn) - gems(.2h after orders) 38/38,
  including events (Tien Ch'i t16: 30) and turns where the sites give less than v3.
- v2 = gross gold income: gold(next .trn) - gold(.2h after orders) = v2 - upkeep + the `Gold +N`
  effects of event messages within 50 gold on 32/38 seat-turns (mean -7). Upkeep that fits best
  is the manual's (3.4.2: gold cost / 15, sacred and slaves / 30) over the units after this
  turn's orders plus the queued recruits, so it is charged after recruitment; mounts are their
  own unit records (`mountmnr`) and their cost is part of the rider's price (Barbarian Horseman
  10 + Armored Steppe Horse 15 = 25, the recruit price), so they count. Outliers: Tien Ch'i t6
  -164 ("Bad harvest", Tax -100%), t16 -141; Agartha t12 +455 (no event; plunder?), t8 -53,
  t17 +66; Tien Ch'i t1 +56.
- v4..v8 not decoded: v7 tracks army size, v8 = 1 once (van3, Ulm), v4 always 0.
Status: v0 (`provinces`) and v3 (`gem_income`) confirmed by these checks; v1, v2 and the
upkeep rule hypothesis until a GUI national summary ("Income X (upkeep Y)") is compared. The
brief's income is last turn's.
- CLI: `dom show brief` (`report/brief.py`, `report/economy.py`) digests the turn: economy from
  the own row, nations, provinces, commanders, research, frontier with scout reports and border
  verdicts, news and an attention list. It reads besieged forts from the province's `fort_owner`
  (hypothesis field).


## E25: site-search levels in the province record (2026-11-08)
The province list parsed as `nation_list` (TerminatedVec<i16, (u8, u8)> after the scales) is the
site-search record: `(nation, path, level)` with path 0 fire .. 8 blood, 9 holy, one entry per path
a nation has searched, holding the highest level searched so far. Checked on every 6.37 turn file
in corpus, fixtures and the cc20/other dom_agent runs (371 files): each of the 12 "X has searched
<province> for magic sites" messages left the searcher's own paths in that province's entries for
the player's nation, level for level, holy included (van3 t18 Greendale: Peitevins D1B1 ->
death 1, blood 1; t21 Agenor: Sevree F1W2E1S3H2). Latien (t18) holds F1W1E2S3D1B1H2, the per-path
maximum of an Abbot Magus Supreme and Peitevins. The player's file also carries other nations'
entries (Ind's t18 file: 298 entries of Ulm); the GUI does not show those, so the CLI reads only
the own nation's (`province.searched`, all ten paths, 0 = never). Manual 3.4.6: a search finds
every site of a path up to the searcher's level; it also says no search needs more than 4, but
MagicSites.csv has 7 sites at levels 5-6, so the rule does not cap the searcher. Holy sites exist
at levels 1-4 (MagicSites.csv), so priests' searches count. Site-revealing spells (user,
2026-11-08) raise the path(s) they reveal to 9, the maximum (usually one path, some spells more):
the corpus holds 547 entries at 9; levels 5-8 (287 entries) are other nations' (AI Ulm nature 7,
dom6ea_ nations), presumably high-path pretenders searching. Path boosters from items raise the search level as they do for rituals (user,
2026-11-08); `SEARCH_NOTHING_NEW` counts them.
- The list after the recruit queue, parsed as `site_search` (i16, i8, i8), is renamed
  `site_knowledge`: (nation, site slot, 1) for the slots whose site a nation knows (t21 Agenor
  site 465 in slot 7 -> (67, 7, 1); Latien 610 in slot 8 -> (60, 8, 1), (67, 8, 1)). Nation 0
  entries also name slots that are empty in the player's file (Ind's capital slot 9): hidden
  sites, so the CLI does not expose this list. Hypothesis.
- CLI: `show province`/`provinces` carry `searched` (the table as `F1E2S3`), the brief lists it
  per own province, and the rule `sites.nothing_new` warns `SEARCH_NOTHING_NEW` on a search order
  that cannot find a new site (and on a commander with no path and no priest level).


## E26: the province's neighbour list, links between planes, the planes table (2026-11-09)
- The province record's 44 i16 after the recruit-cost lists (parsed before as `unk_block44`) is
  the province's neighbour list, non-zero ids first (at most 11 used, slots 22-43 always 0). On
  238 turn files of the fixtures and corpus (26,171 provinces) it equals the map files'
  `#neighbour` adjacency within each plane without exception; the only extra entries are links
  between planes, always listed on both ends. Now `land.neighbours`.
- LADEr (a hand-made map with `#gate <prov> <n>` lines in both plane files): the 14 gate pairs
  are exactly its 14 links (26 <-> 154 ...), and the i16 before the recruit queue (`unk_h1`) holds
  the gate number on both ends (14/14; 0 on random maps). Now `land.gate`, hypothesis.
- Random maps write no `#gate`: the turn file is the only source of the cave entrances. cc20:
  4 Nenhaboa <-> 34 Gold Crags, 15 Godcoast <-> 39 Shem; van3: 35 Ind (Ind's capital) <-> 93
  Crystal Fields; other fixtures 3-6 each. Both seats' files list the same links from turn 1:
  not hidden by fog of war.
- cc20's cave plane (`--randmap 10`, default `--cavepart 20`) had 16 provinces, 14 of them
  unnamed cave wall (terrain bit 36) and all 38 borders `#neighbourspec 4` (impassable): both
  caves were dead ends behind their entrance, and no cc20 move used a link.
- Host probe (`tools/oracle/exp_e26.py`, van3 t21 on a private install copy, raw result
  `tests/fixtures/oracle/raw/e26_cave.json`): Abbot Magus Supreme 101 `move 93` and 117
  `move 83 --via 93` both entered 93 through the entrance and fought there (Ind 2 commanders vs
  287 independents, both killed; "There was a battle in Crystal Fields"); the control, 72
  `move 94` (not a neighbour of 35), was rejected (`invalid host_order 1 (lnr 35 ...)`). A cave
  entrance is an ordinary neighbour for a move, one hop. Ritual range through an entrance is
  assumed to count it as one province (hypothesis).
- Planes table fix: a `.trn` has no password block. The 4 zero bytes read as "password count 0"
  are plane 0's key, and the first plane's name lost 4 characters to the key field: it is
  "Pantokrator's Realm", not "okrator's Realm" (key 992030239 was the XOR-encoded "Pant").
  ftherlnd keeps the block (500 passwords). 257 files re-parse byte-exact with every plane 0
  named "Pantokrator's Realm" and key 0.
- CLI: `load_game` adds the links to the map adjacency (`MapData.links`, border flags 0), and
  builds the adjacency from the turn file when the map files are missing (border types unknown).
  `dom show connections`, `province.plane`/`province.connections`, a **Cave entrances** section
  and "(cave entrance)" frontier marks in the brief. `NOT_ADJACENT` stays a warning (sailing).
- A turn-1 file has no relation records (cc20 t001, van3 turn 1, cc35); from turn 2 every nation
  in the game has its (n, n, -99) entry. The brief therefore reads an empty participant list as
  unknown, not as "defeated". Cave walls (terrain bit 36) are no longer called plains: their terrain
  kind is "cave wall" (`staticdata/terrain.py`), and the brief's frontier says so.


## E27: afflictions, commander points, research progress, poptype; the cc35 host probe (2026-11-10)
Plan `plans/9. 2026-11-10. cc35 CLI fixes.md`, from the cc35 run (T'ien Ch'i vs Agartha, 28-29 turns,
`C:\Dima\Pets\dom_agent\runs\cc35`; analysis in dom_agent's `plans/5. 2026-11-09. cc35 game analysis.md`).
- **Afflictions.** The unit record's first 8 bytes after the key (`unk_4` bytes 0-7) are a u64 mask with
  the bits of dom6inspector's `afflictions.csv`; bytes 8-10 are always 0 (`unk_12`). T'ien Ch'i's
  Celestial Master Shui-guan (#181) gets 0x2000000 "feeble minded" on turn 24, the turn of the message
  "A hostile mage discovered Shui-guan's astral cord and severed it. Shui-guan became feeble minded", and
  0 before. 2,273 cc35 units: chest wound 28, never-healing wound 26, limp 26, disease 22, weakness 19,
  battle fright 18, curse 15, crippled 15, mute 6, dementia 2. His stored path levels stay A1 W2 S2 G1 H1;
  the host rejected his research the next turn (`invalid host_order 4`). Now `unit.afflictions` and the
  confirmed rule `RESEARCH_FEEBLEMINDED`.
- **Commander points.** Land `unk_a2` is the commander points a province has stored: what is left after
  the month's commanders, carried over while a commander waits, 0 when the commander queue is empty
  (Agartha's Citadel capital: Alchemist 2 + Necromancer 4 queued, the Alchemist bought and a2 = 1, the
  Necromancer the next month; Necromancer + Servant with a2 = 3, both bought the next month; T'ien
  Ch'i's capital: a Celestial Master (4) with a2 = 3, bought the next month; Palisades 61: an Alchemist
  (2) with a2 = 1, bought in month 2). So a province gives 1 a month plus its fort's bonus (the manual's
  table: Palisades +0, Citadel +2), and a waiting commander stays in the queue. `unk_a4` is 1 while a
  commander waits (hypothesis); `unk_a0` is unknown (5 at T'ien Ch'i's capital, 1 elsewhere, 8 and 18 in
  van3). Now `land.com_points_stored` (confirmed) and `land.com_waiting`. The GUI zeroes a0, a2, a4, d1, d2
  when it empties a province's queue (t21_41 -> t21_42); the writer now does the same.
- **Dropped commanders.** Every `illegal com` line of cc35 (Spirit Master in 42 on turn 16, Ktonian
  Alchemist in 12 on turn 25, Attendant of the Dead in 12 and 8 on turn 28) and of van3 (Cannibal Shaman
  Chief in 53) is a mage costing more than the month's points in a province without a laboratory; the
  same mages waited in provinces with one (Palisades 61 and 40, the capitals, van3 33). Resources do not
  explain it (the Spirit Master needed 11 of 135 with nothing else queued).
- **Host probe** (`tools/oracle/exp_e27.py`, cc35 turn 28 on a private install copy, queues cleared first;
  raw result `tests/fixtures/oracle/raw/e27_commanders.json`):
  - Attendant of the Dead (mage, Rec 2) in Palisades 8 (no lab): dropped, `illegal com ... (liberal 0, p 102)`;
  - the same in Palisades 61 (lab): waited, 1 point stored;
  - Gate Lord (no magic, Rec 2) in Palisades 12 (no lab): waited, 1 point stored;
  - Spirit Master (mage, Rec 2) in Palisades 42 (no lab): dropped; in Palisades 40 (lab, 2 points
    stored because the queue cleared by the writer kept them) bought at once.
  So: **a mage that the province's points cannot pay this month is dropped where there is no laboratory
  and waits where there is one; a commander without magic waits either way.** A mage paid in full is
  bought without a lab (van3 Abbot Sage in 40, 1 stored + 1). The CLI refuses a mage without a lab anyway
  (`RECRUIT_MAGE_NEEDS_LAB`, policy, user decision) and a sacred unit without a temple
  (`RECRUIT_SACRED_NEEDS_TEMPLE`, policy).
  - `build_fort` on Agartha's Palisades 61: the Fortress went under construction (under_construction 2),
    600 deducted and no cheat line: the upgrade works and costs 600 (`measured/prices.json fort:102:1->2`).
  - `claim_throne` by an Alchemist in Agartha's capital (no throne, not a claimant): `invalid host_order 69`.
  - A two-hop sneak (Agartha's scout 45 -> 35 -> 21, written like a two-hop move): the scout moved to 35
    and its order stayed sneak toward 21 (parameter 24, param2 21): `sneak --via` works.
  - The order codes `claim_throne` 69, `call_god` 14 and `reanimate_warriors` 23 were executed by the
    cc35 host (proclamations, the Dragon's return on turn 10, longdead appearing) and are now confirmed.
- **Research.** The research block is 8 x i16 levels (the eighth always 0) and 8 x i32 progress, one
  per school in the same order, then the queue. The old `points` field was the low half of
  enchantment's progress (why `show research` always said 0). A level costs 50 x 2^level: 18 level-ups
  in cc35 and van3 fit for levels 1-4 (50, 100, 200, 400); higher levels are a hypothesis (6,400 at 8).
  The overflow goes to the next queued school; the game start puts 50 points into random schools.
  Research per mage = 5 + 2 x non-holy levels + research bonus + the magic scale of its province (user):
  `tools/check_research.py` over cc35 gives 24 of 50 seat-turns exact and 48 within +0..+3 (experience
  adds 1 per level, manual XP table).
- **Scales.** The province's sixth scale byte stores Drain as positive: the capitals' -2 matched +2 per
  researcher. Exposed as `scales.drain`, like `cold` (E20). The other four are likely the same
  convention (turmoil, sloth, death, misfortune), not verified.
- **Poptype.** Land `unk_51` is the population type, the modding manual's numbers (ver 6.36 p62, now
  `staticdata/vanilla/poptypes.csv`): 26 Horse Tribe in 20 (its defenders were Horse Tribe Cavalry), 94
  Lava-born in 53, 88 Ko-Oni in 57, 84 Cavemen in 59, the independents each cc35 seat fought there; 0 in
  provinces the nation has not seen. Now `land.poptype`, shown as `population_type`. The independents a
  poptype lets a province recruit are not in the turn file (province 20's record holds no Horse Tribe id)
  nor in the inspector data: still to find (DIFF_TODO).
- **Leadership** (manual 5.0.1, 5.2.2, the Freak Lord example in 8.5.1.2, the chapter-17 entries,
  dom6inspector MUnit.js): a commander with leadership gets +10 magic leadership per level of F A W E N G B,
  +20 per S, +50 undead leadership per D and +10 per B, +10 leadership per F; items add `ldr-n/u/m`. Magic
  beings need magic leadership, undead and demons undead leadership (undead magic beings too). cc35: the
  Celestial Hounds given to a General (magic leadership 0) were left unled by the host. New rules
  `NO_MAGIC_LEADERSHIP` (error), `NO_UNDEAD_LEADERSHIP`, `OVER_LEADERSHIP`.
- **Smaller facts.** An off-map commander with hp <= 0 is dead (69 fixture cases), with hp > 0 a pretender
  not yet arrived (78). Land `unk_b0` = throne level and `unk_38` = the nation whose dominion covers the
  province (both cc35 seats); the scouting selector 6 is the exact unit count (both seats; corrected by E29: it is
  the exact count of the first main unit type, and selector 7 that of the second). The game wrote
  "Van D\xc3\xbck" in UTF-8 where other names are latin-1: names are shown UTF-8-decoded when that works,
  the bytes are unchanged. Construction tiers in Dom6 are 1, 3, 5, 7, 9 (user; Dom5 had 0, 2, 4 ...): an
  item's `constlevel` is the level itself (Skull Staff 5, Fire in a Jar 3, as the manual's tables say),
  the old `constlevel - 1` was wrong.

## E28: the battle summary's kills and province defence; the armies in the replay data (2026-11-10)

Plan `plans/10. 2026-11-10. Extended battle report.md`. Checked by `tools/check_vcr.py` over every turn file at
hand (corpus, fixtures, dom_agent's cc20 and cc35 runs): 99 distinct battles, 66 of them with a host log.

- **Summary rows** (E23 had "4 unknown bytes"): `u16 lost_mounts, u8 kills_troops, u8 kills_commanders`, filled
  on the end rows.
  - `kills_commanders`, the kills made by the commanders of that type: equal to the host log's
    `battlecount <name>, kills N` summed per type in 66/66 battles. **Confirmed.**
  - `kills_troops`, the kills made by the troops of that type: hypothesis. A side's kills are at most the other
    side's losses in 157 of 198 sides and equal to them in 72; they exceed them where units die more than once
    or are created in the battle (the Ko-Oni of province 57, raised dead). cc35 t28 province 44: the Ichtyids'
    5 + 6 = 11 kills are the 11 Footmen lost.
  - `lost_mounts`, units that lost the mount while the rider lived: the user's reading of the GUI's battle
    summary. 11 battles have some; one row is on a type without a mount in the vanilla data (a modded game).
  - No count reached 255 in the corpus, so whether a `u8` overflows with 256+ units of one type is open.
    (Closed by E29: troops, commanders and kills are packed ints; 170 Clockwork Soldiers read `81 aa 00`.)
- **Groups 4 and 5** are the defender's province defence at the start and at the end (18 battles), not "others":
  cc35 t28 province 20 lists a Horse Tribe Chief, 31 Horse Tribe Cavalry, 2 Footmen, 2 Archers, a Barbarian
  Horseman and a General, 8 left; province 44 (PD alone against independents) has groups 0/1 and 4/5 only. No
  group above 5 appears.
- **The replay data is the state before the battle**, in the game's own record formats (plan 7). Its end, read
  by `fileformat/vcr.py` as a view (the blob stays a blob in the document, so the round trip is untouched):
  - the unit list of `fileformat/unit.py`: every unit and commander of both armies, and each mount as a record
    of its own (775 mount records in the corpus);
  - the commander list of `fileformat/commander.py` directly after it: name, squads, items, script, magic
    paths, carried gems, placement and battle orders, for the enemy's commanders as for one's own;
  - the enchantment list of `fileformat/turnlog.py` (empty but for cc35 t24's Astral Projection: the game's
    active enchantments, not the battle's);
  - `i32 -1`, `i32 0|1`, then `(i32 commander number, bytes, 0xff)` until `i32 -1`: empty in 6.37 vanilla
    games, one entry per commander in some other games (LADEr, test_de). Meaning unknown;
  - two `i32` that are the same in every battle (225546, 88288);
  - `u16 N` and `N x i32` checksums: the setup's, then one per 1000 ticks. Equal to the host log's
    `Saving checksum` lines in 66/66 battles.
  The list is found by scanning for the first offset where units, commanders (each one's unit in the unit
  list) and this tail fit to the last byte: 99/99 battles decode, arena battles included. The commander
  counts per type equal the summary's start rows in 99/99, the troop counts in 95/99; the four that differ are
  modded games whose mounts the vanilla data does not know.
- **Not in the replay data:** the province defence (the host creates it when the battle starts; the summary
  has it), and any record of what happened: a script is the order given, not what was cast.
- **Script against casts** (cc35 t27 province 20, host log `castspell` lines): the own side's scripts, gems and
  items in the setup equal the seats' written `.2h` of that turn (8/8 commanders). The Dragon cast its three
  scripted spells in order. The six Agarthan mages, all scripted Magma Bolts x3, opened with Temper Armors,
  Soldiers of Steel, Blessing or Ignite Arrows and cast Magma Bolts only from the second or third round: the
  game replaces a scripted spell it cannot use yet (no target in range). So a script of attack spells tells the
  intent and the paths, not the opening rounds.
- **Battle length:** the host log's `batround` advances every 7000-8000 ticks (cc35 t27: 257,000 ticks, round
  34), so rounds are about ticks / 7500.
- **Shown** by `dom show battle <n> [--text]`, as a line per battle in `show battles`, and in the brief's news.
  The enemy's side is shown in full (user decision): a player who watches the replay sees the same, except
  script slots never reached.
- **Closed:** parsing the host's debug log for the casts made, the rout and the hits (plan 7 tiers B and C).
  It adds little over the above and exists only in games this tool hosts (user decision).

## E29: the ai40 run (Ulm vs three AIs, 41 turns, 2026-11-11)
Source: dom_agent `runs/ai40` (turn files, ledgers, host logs, the seat's notes) and its analysis plan 7.
- **The month of a turn.** The game starts in Spring of year 0 (the middle month; the user). Turn N is
  carried out in month `N mod 12` of year `N // 12`, counting from Early Spring = 0. The turn-N file's event
  texts are dated with turn N-1's month: "Spring in the year 0" first appears in the turn-2 file, "Winter" in
  turn 11, "Early Spring in the year 1" in turn 13, every one of the 12 labels on schedule over 40 files
  (`model/season.py`; `game_info()["date"]`).
- **Temperature.** The third province scale (`scales.cold`) is the game's own value for that province, so
  dominion that lingers or shifts and temperature enchantments are already in it (49, 42, 43 and 52 read +2 on
  T34-35 only). It leaves out the season: capital 49 reads +1 in every summer and winter from T1 to T33, and the
  42-41 river at stored cold [1, 0] was crossed on T10 (Winter). No other field of the province record tracks a
  seasonal temperature (every undecoded integer scanned over 3,936 province-turns). So the temperature this
  turn = stored scale + 1 cold in winter, + 1 heat in summer, nothing in caves or other planes (manual,
  Heat/Cold scale variability), and the border rule's verdict is definite.
- **Border replay** (`tools/check_borders.py`, each move whose first hop crosses a special border against
  where the commander stands next turn): ai40 river open → crossed 14/14; cc20 river blocked → stayed 25/25
  (2 more unknown), open → crossed 10/11 (the 11th fought at the destination and fell back), impassable →
  stayed 5/5; cc35 river open → crossed 2/2. One miss: cc20 turn 1, a scout crossed 18-22 at [2, 0] in Spring
  (22 independent, all scales 0).
- **Scout reports** (type-5 messages) against the next turn's battles, 97 battles in ai40, cc20 and cc35:
  selector 5 is the exact number of the first main unit type (73/76 battles against independents) and selector 6
  that of the second (53/54): not the total (E27 said so; the totals matched in 3/97). `about` (selector 2) is an
  estimate: at 50% uncertainty the true size was 0.49-2.1 times it (63/71 within half to twice); with a spy near,
  20-30% and within 20%. Independents do not move; a nation's armies do, before battles: 16 on T22 read about 1
  and held 148, 87 on T39 read about 40 and held 246, 13 read about 30 and held 122. So a report is the start of
  the turn, not a lower bound in enemy land (`show scouting` note, brief `next door`).
- **The statistics stage** (the score rows before the battles) starts `u16 marker 0x1e51, u16 0`, then a list
  of `(i16 nation, i16 nation, i8 months)` ending at `i16 -1`, then `i32 1`. ai40 T24-T31 held (57 Man, 60 Ulm,
  8 -> 1), from Man's declaration of war on T24; every other file has it empty. Reading 8 fixed bytes there
  shifted the rows, so the battles of T24-T31 were lost (`no battle list marker`) and the CLI said nothing. Now
  parsed (`statistics.timers`, hypothesis: a countdown between two nations); 137 run files parse and
  round-trip. A stage that fails still leaves the rest as a blob, and now adds a `TURN_FILE_PARTLY_READ`
  warning naming what is unavailable.
- **Battle summary counts** are packed ints, like the unit type (`81 aa 00` = 170 Clockwork Soldiers): read
  as `u8`, the T40 Nashen battle showed the attacker at 524 with rows of unit 0. Attacker 235 now, troops equal
  the replay setup in 84/84 ai40 battles; 393 turn files round-trip.
- **Battle kind** (header `sides`, against the battle messages of 162 battles): 2 field battle (147), 1 a storm
  of our fortress, 0 a battle at a besieged fort (relief or sortie), 3 the Arena (province 0), 4 a sneaking unit
  found; `unk_24` = 1 with province 0 marks nightmares and special battles. A defender with no units and only
  its province defence at a fort province it holds: the armies stayed inside the walls (T33, T38, T40, T41 at
  16: the same generated defence lineup each time). Hypothesis.
- **Walls.** `wall_integrity` is full (palisades 200 ... citadel 1500) in every unbesieged fort; 11's castle
  went 1000, 939, 883, 831, 738, 551, 274, 9, 0 under siege, and was 1000 again the turn C'tis broke the siege;
  40's palisades 200, 103, 0, 83, 200.
- **Negative item ids.** A commander's item slot read -290 (Boots of Giant Strength) on a mounted Black Lord
  from T26 to T39, and 290 on T40 when his unit record changed (he lost the mount); Earth Boots on a Master
  Smith stayed positive. Read as item `abs(id)`, equipped but not working (hypothesis). The brief crashed on
  the nameless item for 14 turns; it now builds each section on its own.
- **Recruiting.** The capital-only commanders the manual lists (Lord Guardian 113, Master Mason 748) went to
  the troop queue, and the host dropped them (seat E4): the writer now asks the manual. Independent recruits:
  poptype 50 ("Militia, Lt Inf, Hvy Inf") gave Heavy Infantry 40 eighteen times
  (`measured/poptypes.json`, `tools/measure_poptypes.py`).
- **Pretender design records** chain their 3-int extensions while the last int is 1000 or more: R'lyeh's
  Father of Monsters reads 1000, (1, 0, 1005), (2, 0, 0); reading one group put 24 bytes into its name.
- **Refuted:** `attack_province` (order 47) given to 16 besiegers of the breached castle in 11 (T38) and to 8
  besieged commanders in 40 (T39): no storm, no sortie, every one read back as defend. The CLI refuses it.
- **Seat-confirmed, host side:** `pd` adds levels; a cast without `--monthly` reverts to defend after the cast,
  `--monthly` (code 60) persists; Palisades take 5 months and upgrades 3 months at 600; forge (order 11) puts
  the item in the lab next turn; loot found in battle is equipped by its finder; Arcane Probing sets the
  province's astral `searched` to 9; a two-hop move continues; a new squad keeps its slot's battle orders;
  the squad and own battle-order codes of E12 (attack 1, fire 2, hold and attack 6; cast spells 5, stay behind
  troops 10; target closest 5).
- **Spells:** a count or damage of N + 1000k is N plus k per caster path level (Flame Bolt 2011 = 11 +2 a
  level: 15 at F2 and range 35 + 5 a level = 45, as the manual's table; Magma Bolts 2023 at E1F1 = 25); 500 + N
  is N and more with levels (Clockwork Soldiers 510: 10 a cast); effect 1 summons the unit in the damage field,
  effect 164 makes that much gold (Distill Gold 250).

## E30: mercenary bids, the GUI's encoding and the host's rules (2026-11-11)
Plan `plans/12. 2026-11-11. Mercenary bids.md`. GUI snapshots `corpus/snaps/ea_diff_game/t10_*` (early-era
Arcoscephale and Muspelheim, notes `t10_notes.txt`) and van3 t15/t21_70.
- **Encoding.** The kingdom record's `mercenaries` area is `bids[10]` then `provinces[10]` (i16); the slot is the
  company's index (key) in the turn file's mercenary list, not the first free slot: Elephant Corps (index 0) in
  slot 0 (van3 t21_70), Lost Legion (index 3) in slot 3 (van3 t15), Dante's Stingers (index 1) in slot 1
  (ea t10_02_2). Bid 0 = no bid. A cancel sets the bid to 0 and leaves the province (ea t10_03_1; van3 slot 1
  has held 35 with bid 0 since t07). The GUI debits the bid from the `.2h` gold at once and refunds it on
  cancel; nothing else changes (the three ea pairs differ in gold, bid, province and the checksum only). Now
  `dom order merc`, byte-identical to the GUI in all three cases (`tests/test_orders.py` merc_*).
- **Asking price.** The turn file's `price` is the same in every nation's file (Guifre 99, Dante 250); the GUI
  asked Muspelheim 123 and 312 = floor(price x 1.25). Nation attribute 271 (`<Unknown Attribute>` in the
  inspector) is `#merccost`: 25 on 18 nations, 50 on EA Pangaea and Asphodel, 100 on Ashen Ermor and Lemuria
  (the manual: Ermor pays more for most bands). Arcoscephale and Ind have none and were asked the plain price.
  Unhired prices fall 10% a month, rounded up (200, 180, 162; 99, 90, 81; 250, 225, 203). The turn file's
  `boss` is the leader's commander number (139 "The Lost One", van3 t16) and `months` the contract months
  left (3 the turn after the hire, then 2); the price of a hired company stays at its pre-bid value (45 after
  a winning bid of 50).
- **Host probe** (`tools/oracle/exp_e30.py`, ea t10_02_2 on a private install copy, five variants each hosted
  t10 -> t11 -> t12; raw `tests/fixtures/oracle/raw/e30_mercs.json`, host logs in
  `corpus/scratch_save/_e30_*`). Gold change minus the host log's `Income for <nation>` line, against a
  control with every bid cancelled (whose Muspelheim got a random "Gold +238" event, taken out):
  - GUI bids (Arcoscephale 110 and Muspelheim 123 on Guifre, Muspelheim 320 on Dante): Arcoscephale won Guifre
    (-107), Muspelheim won Dante (-322) and got its 123 back;
  - Muspelheim 140 on Guifre instead: Muspelheim won both (-462), Arcoscephale's 110 came back (+7);
  - Arcoscephale 50 on Dante (ask 250), uncontested: not hired, the 50 came back (+2);
  - Muspelheim's Dante bid naming an Arcoscephale province: not hired, the gold came back (0).
  So **bids compete after each nation's surcharge** (123 counts as 98 < 110; 140 as 112 > 110), the winner
  pays its bid once (the second month costs the same as the control's: no wage), and the company's leader
  stands in the bid province on the next turn with `months` 3 and the message "... have been bought and will
  fight for our cause this and two more months". No cheat line in any run: the GUI's debit (and the
  writer's) is what the host expects. `BID_BELOW_ASK` and `MERC_PROVINCE_NOT_OWNED` block (confirmed);
  `COMPANY_HIRED` stays a hypothesis.
- **Renewal** (user: in the last month of a contract the employer may bid half the price, the company stays where it
  is, and the GUI asks for no province). GUI snapshot `t13_00_base -> t13_01_renew` (the `gui` game hosted on to
  t13, Arcoscephale's Guifre's Swordsmen with `months` 1): `bids[0] = 50`, `provinces[0] = -2`, gold -50; nothing
  else of the order changes. Host, t13 -> t14 from that snapshot: the GUI's file, our writer's 50/-2, 49/-2 and
  50 naming province 24 all renewed the company (Arcoscephale's, `months` 3) and it stayed in 27; withdrawn, it
  left ("Guifre's Swordsmen have left us"). So `order merc` without `--province` renews; the lowest bid is not
  measured (half the ask rounded down assumed, hypothesis). The renewal shows in `show mercs` (`renewal`, `ask`)
  and the brief's Attention.
- **CD key check** (found here: a first round of renewal runs on `dom init`-style files had every order dropped).
  The host drops all of a nation's orders ("Your CD key ... has been used on multiple installations (X and Y).
  Your orders have not been executed") when
  (a) the nation's serial changes from the one it has been using: the GUI's files carry the install serial
  100000 for both nations; our per-nation serial (E19: 100005 for Arcoscephale) gave "(Arcoscephale and
  Arcoscephale)" every turn it was used; back on 100000 the orders ran;
  (b) two nations' files of one turn share a serial but not the `compnbr`: both on 100000 with compnbrs 1002 and
  5059 gave "(Muspelheim and Arcoscephale)"; with equal compnbrs (1002/1002, or a fresh 4242/4242) both ran.
  E19's clash was (b). `dom init`, `dom write` and the probe harness now keep the serial the nation's order files
  carry, give a nation's first file the per-nation serial, and copy the compnbr of another nation's file of this
  turn with the same serial (`header.serial_in_use`, `header.shared_compnbr`). The first E30 probe's second month
  ran on per-nation serials, so its t12 orders were dropped; they were empty, so its results stand.
- Side finding: the GUI's saved t13 file lacks a dead hero that `dom init` keeps (DIFF_TODO).

## E31: storm castle, break siege, demolish, empower, seduce, blood hunt (2026-11-12)

Plan `plans/13. 2026-11-12. Siege and special orders.md`. GUI evidence from the user's `ea_diff_game` (EA
Arcoscephale 5 + Muspelheim 34): `t15_blood_hunt`, `t18_seduce` and `t23_08_live_all`.

- **The t23 evidence is one cumulative snapshot.** The folders `t23_00_base` .. `t23_07_empower` are eight
  identical copies of the old t13 probe state (`snap.ps1` ran with a wrong `-SaveRoot`); the live game folder,
  copied as `t23_08_live_all`, holds every order of the session, each on a different commander. `t15_base` and
  `t18_base` hold the previous turn's order file. So each comparison is the GUI's `.2h` against the fresh file
  `synthesize_2h(trn)` builds. `snap.ps1` now prints its source folder and the turn, and warns when nothing changed.
- **Encodings** (order byte, `parameter`; nothing else in the file changes unless noted):

  | GUI action | commander | order | parameters |
  |---|---|---|---|
  | Storm castle | Thymbraios, province 12 (ours, fort held by Muspelheim, walls 0) | **31** | 0 |
  | Break siege | Muspelheim's Sulubu inside that fort | **32** | 0 |
  | Demolish fort | Elohar, own fort province 38 | 44 | 0 |
  | Demolish lab | Rhesos, 38 | 45 | 0 |
  | Move 38 -> 42, then cancelled | Kaspar | 0 | parameter stays 42 (the writer's `defend`) |
  | Empower astral 1 -> 2 | Hermos the Mystic, capital | 5 | parameter 4 = path index (fire 0 ... blood 8); astral pool 48 -> 18; no cost stored |
  | Seduce | Mantineia the Oreiad (unit `seduce` 9), independent 25, arrived by sneak | 72 | 0; no target |
  | Blood hunt | the pretender (Blood 4), own 27 | 8 | 0 (the GUI reset a stale 27) |

  The writer reproduces every commander record and the gem pool byte for byte (`tests/test_special_orders.py`).
  31 and 32 are new; 5, 8, 44, 45, 72 confirm the published table.
- **Host probe** (`tools/oracle/exp_e31.py`, private install copy, 13 runs, no CD key line in any;
  raw `tests/fixtures/oracle/raw/e31_special.json`):
  - *Storm* (the GUI's file, and our writer with all five commanders in 12): a `storm` battle at 12, "We captured
    the fortress!", `fort_owner` 34 -> 5, walls back to 200. The orders read back as defend.
  - *Break siege* (the GUI's, and ours with the three Muspelheim commanders inside): a `siege` battle with
    Muspelheim attacking. With both given in one turn (the GUI's files) the sortie is fought first, then the storm.
  - *Demolish* (the GUI's and ours): next turn 38 has `fort_type` 3 -> 0 and no lab. The buildings go before
    research and recruitment: the mages researching in 38 got `invalid host_order 4 (... lab 0 ...)` and a
    queued Mystic was dropped (`illegal com: Mystic in que 38`). Nothing is refunded.
  - *Empower* (the GUI's and ours): "Hermos successfully empowered himself in Astral.", astral 2, pool 18 + 3
    income. The host does not look at the pool: with the 48 pearls left in place (and with 0 fire gems for a fire
    empowerment) it empowers anyway and reports "unexplainable increase of wealth (gems 30)", then takes about
    that many gems away across the pools. So the debit in the file is the payment, as for province defence. The
    cheat line gave 30 for 1 -> 2 and 45 for 2 -> 3 (15 x the new level), but **25 for a first level** (Hermos
    air 0 -> 1) where the manual and the user say 50, and 38 in the run with two more undebited orders; the
    writer keeps 50 (too high a debit raises nothing). Open in DIFF_TODO.
  - *Blood hunt*: the pretender caught 12 slaves in 27 (population 2260, unrest 0 -> 4; 12 is above the manual's
    d6 + level); a Blood 0 scout caught 3 in 31; four other Blood 0 hunters found none ("did not find any
    suitable blood slaves"). The hunter carries the slaves (`gems.blood`), and the order stays 8: it repeats.
  - *Seduce* (the GUI's file): "Mantineia failed to seduce Ualgo the Mounted Commander and a battle ensued." (a
    `special` battle with province 0); she survived and was back on sneak. The game picked the victim, an
    independent commander.
  - *Rejected by the host* (`invalid host_order N`): storm by a commander in an own fort province and by one
    inside his own besieged fort (31); empower in a province without a laboratory (5, `lab 0`); blood hunt in a
    province that is not ours (8, `myland 0`); seduce in an own province, by an Oreiad and by a plain commander
    (72, `myland 1`; a rejected seduce becomes sneak, 2).
  - *Accepted without effect* (no log line, the order reads back as defend): break siege where there is no
    siege; demolish fort / lab where there is none; demolish fort by a commander inside a besieged fort (the
    fort stood). `rule_evidence` now counts such a `reverted` entry of `host_matrix.json` as confirmation.
  - Not probed: storm with the walls still up (no such state in the snapshots; `STORM_WALLS_UP` stays a
    hypothesis from the manual), seduce by a unit without the ability inside foreign land.
- **Writer bug found by the probe.** Replacing a build order that the turn file already carries (Castor's fort,
  begun in an earlier month) refunded the fort's 1000 gold, and the host reported it as unexplained wealth.
  `Editor._release` now refunds a building only when the order was given this turn, giving the same build again
  is free, and the `NOT_ENOUGH_GOLD` rule follows.
- **CLI.** `dom order storm_castle|break_siege|blood_hunt|... <cnr> [cnr ...]` (every parameterless commander
  order takes several commanders, recorded all or none), `dom order empower <cnr> <path>`, `seduce`,
  `demolish_fort`, `demolish_lab`. Rules: `rules/siege.py`, `rules/special.py`, the demolish rules in
  `rules/buildings.py`. `show commander` lists `special_orders` (what applies where the commander stands), and
  the brief's siege lines name the commands.
- **Order 73 is Defend Castle** (user, same day): in a castle the Defend order reads "Defend Castle", and the
  commander with the units under its command adds its siege defence to the repair of the walls. The manual agrees
  on both halves: a force ordered into a friendly fort province "will automatically enter the fortress and behave
  as though it has the order Defend Castle", and Sieges gives the defenders' repair strength (unit strength
  squared / 2; flyers doubled, mindless 1/8, animals and undisciplined halved; a damaged fort that is not besieged
  repairs itself in full). The manual does not say that only commanders on this order repair; that is the user's
  statement (the mirror of Maintain Siege, where the manual does say it). In the turn files 23 of 24 commanders
  with 73 stand in own forts (one in the besieged fort of 12) and it survives hosting until the commander gets
  an order; 12 commanders in own forts carry 0, and the GUI's cancel of a move in fort province 38 wrote 0. So
  the CLI shows 73 as `defend_castle`, offers it as a hypothesis order (`--allow-unconfirmed`), and warns
  (`DEFEND_LEAVES_CASTLE`) when plain `defend` would replace 73 inside a besieged fort. What the GUI writes for
  a hand-picked Defend Castle, and whether order 0 repairs, are open (DIFF_TODO).
- **Order 74 is probably Hide**: one stealthy scout of each nation standing in a foreign province carries it
  (manual: "Stealthy units who are not moving will get the default order of Hide"). Display only.
- **Side findings** (DIFF_TODO): order code 85 (parameter = own province, on the pretender and four Muspelheim
  mages); the GUI writes 8 into the land field the turn file calls `throne_level`; research appears on fresh mages.

## E32: assassinate, auto search, hide, sneaking with troops: host probes without GUI diffs (2026-11-12)

The user named two of the codes the host leaves in turn files (74 = Hide, 85 = Auto Search: a mage on it wanders
and searches the provinces not yet searched by a mage of its power in its paths; the host renews it, and with
nothing left the mage goes back to defend) and asked whether assassinate could be found without a GUI diff (the
rules of seduce, the perk Assassin). `tools/oracle/exp_e32.py`, private install copy, two months per run, raw
`tests/fixtures/oracle/raw/e32_assassin_search_hide.json`.

- **Assassinate = 48, host-confirmed.** The corpus has one assassin: MA Ind's event hero The Lost One (Star
  Child, `assassin` 1, stealth 55) at van3 turn 16 (`corpus/snaps/van3/t16_end`, own province 47). Month 1: sneak
  into independent 56 (and, in a second run, 46). Month 2: order 48, parameters 0. Both runs: "The Lost One tried
  to assassinate Urigallu the Kulullu Commander / Eilophys the Sage. The attempt occured while ... was outside,
  far away from prying ears.", a `special` battle with province 0; the assassin died in one run and survived in
  the other, back on sneak. The game picks the victim. In own province 47 the same order, from the assassin and
  from a plain commander, was `invalid host_order 48 (lnr 47, myland 1 ...)`, followed by a rejected 2: the
  seduce pattern (a rejected 72 also falls back to sneak). Not probed: 48 from a unit without the perk hidden in
  foreign land (`ASSASSIN_NO_ABILITY` stays a hypothesis).
- **Sneaking needs a stealthy commander with only stealthy units.** The first assassin run failed in month 1:
  the Star Child leads 30 Lobo Guards and its sneak was `invalid host_order 2 (... sneaking 1)`; with the guards
  put in the garrison the sneak went through. A plain commander's sneak is rejected too. New rule on `sneak`
  and `hide`: `NOT_STEALTHY`, `SNEAK_WITH_TROOPS` (both enforced). The CLI had no stealth check before.
- **Hide = 74** (user; manual: "Stealthy units who are not moving will get the default order of Hide"). 16 in the
  corpus, all stealthy scouts, 13 in foreign land. Written to a scout in own province 31 it stayed 74 for two
  months; on a plain commander it was `invalid host_order 74`.
- **Auto Search = 85** (user). 43 in the corpus, all mages in own provinces, parameter = the province they
  stand in (42 of 43). Written to Kleophon (Mystic, 31) with parameter 31: "Kleophon the Mystic has searched
  Hubbarton for magic sites, but none were found", the province's `searched` rose to his levels, and next month he
  stood in 24 with order [85, 24]. Written to Plakos (39) with parameter 0: "found 2 magic sites in Kishia", then
  he walked to 44 and arrived on defend (0, parameter 44); the pretender, on 85 from the host, likewise walked
  16 -> 12 and arrived on defend. So the mage searches, then walks on; why two of three arrived on defend in a
  province not yet searched is open. On a commander without magic the order read back as defend with no
  rejection line. The writer puts the commander's province in the parameter, as the host's files do.
- **CLI.** `dom order assassinate|hide|auto_search <cnr> [cnr ...]`, all three confirmed kinds. `show commanders`
  names 74 `hide` and 85 `auto_search`. `show commander` lists `assassinate` under `special_orders` when an
  assassin stands outside own land. Defend Castle (73) stays a hypothesis order (E31).

## E33: independent and site recruits: the population-type table and a host sweep (2026-11-12)

Question from the user: how good is `show recruitable` for recruits that are not national (independents, site
recruits)? It was poor: a province without a fort listed nothing, one unit of one population type had ever been
measured (E29), and the name guess ("Hvy Inf" -> a "Heavy Infantry") was wrong, because look-alike population
types use different unit ids for units of the same name (type 48: Militia 30, Light Infantry 28, Heavy Infantry
38; type 50: 31, 29, 40; ai40's failed recruit was 39).

- **The table.** The recruit list of a population type is in neither the turn file nor the data tables nor the
  manuals. The user found Dom6Browser (torybash/Dom6Browser, GPLv3): its `src/data/poptypes/vanilla.dm` is
  generated from `Dominions6.exe` (recruit table at 0x3093850) and gives, for each of the 82 types 25-106, the
  troop and commander unit ids and the province defence. Transcribed to `tools/poptype_table_source.txt` (the
  download was not possible in the session; a page fetch was) and shipped as
  `constraints/data/poptype_recruits.json`. All ids exist in the unit data and all names match `poptypes.csv`.
- **The host sweep** (`tools/oracle/exp_e33.py`, private install, ea_diff_game t23, both nations, 35 provinces;
  raw `corpus/oracle/e33_recruits.json`). The host throws a queued unit a province cannot recruit out
  with `illegal unit|com: <name> in que <province>`. So every unit id was queued in every own province except the
  capital (troop queue in blocks of 200, commander queue in blocks of 10) and what arrived or stayed queued was
  read back. `tools/build_poptype_recruits.py` attributes the survivors and writes `measured/poptypes.json` and
  `measured/site_recruits.json`.
  - 24 population types swept (two or three provinces for ten of them, always with identical lists). **Every unit
    the host accepted is in the executable's table**; nothing else was accepted apart from the nations' own
    recruits and site recruits. The table entries the host did not deliver are all mages and priests in provinces
    without a laboratory or temple (shamans, the Woodhenge Druid, Jade Priestess and Sorceress, the Bone Reader):
    the known drop (E27), not a refusal.
  - The user's GUI agrees on every point asked: Turtle Warrior and Turtle Chief in Troll Woods (Turtle Village),
    a Woodhenge Druid in Resting Heights (needs laboratory and temple), Mounted Commander 46 in Palame, Commander
    34 in Kishia, Sottera and Gold Mountains, the bronze Commander 3186 in Estanophia. (The GUI never shows the
    population type; the turn file's land record does.)
  - Site recruits: Shambler and Shambler Chief (Shambler Reef), Horse Brother troop and commander (Horses Vale),
    Sage (Sages Guild) accepted as the site data says. **Merman Village: the data lists 1065 and 1067, the host
    takes 1066 and 1068** (same names); recorded in `measured/site_recruits.json`.
- **Host mechanics found on the way.**
  - A province's **commander queue holds 10 entries**: the host reads the eleventh and later as "unknown monster"
    and throws them out. A troop queue of 200 is processed; 300 abort the hosting with "bad unitque". The same id
    in both queues at once loses the legal troop. New rule `RECRUIT_QUEUE_FULL` (10 commanders, 200 troops).
  - **Independent commanders are not marked in the unit data**: Commander 34 and 3186 count as troops there, so the
    writer queued them as troops and the host called them illegal. The queue now comes from the table
    (`recruitment.measured_kinds`, `is_commander`), and their price uses the commander formula.
  - A recruit can die the month it arrives (independents attacked Troll Woods in some runs): absence in one run
    proves nothing, so the troop pass was repeated.
  - With the treasury left undebited, a recruit raises no "unexplainable wealth" line (17 single-unit runs,
    `tools/oracle/exp_e33_prices.py`): the cheat line cannot measure recruit prices, and independent commanders'
    prices stay the formula's hypothesis (55 for the Commanders, 85 Priest, 35 Scout).
- **CLI.** `show recruitable <province>` lists the population's independents with id, troop/commander, price and
  resources, and says `independents: complete` (the capital: none). A non-national unit that the population does
  not offer is `RECRUIT_NOT_HERE`, naming what it does offer: an error for the 24 host-checked types, a warning
  (error with `--strict`) for the other 58, whose lists rest on the executable's table alone. The old name guess
  and the `NOT_NATIONAL` warning remain only for a population type outside the table.
- Open: the table was transcribed through a page fetch; dropping the original `vanilla.dm` into `corpus/dl/` and
  diffing would rule out a slip for the 58 types the host has not checked. Recruit prices of commanders. Site
  recruit ids for sites not met in a swept province (169 sites offer recruits; five were checked, one was wrong).

## E34: scale signs and unit ability names (2026-11-12)

- **Scale signs.** All six scale bytes store their second pole as positive: turmoil, sloth, cold, death,
  misfortune, drain. Cold and drain were host-confirmed (E20, E27). For the other four the evidence is data:
  `MagicSites.csv` names the columns that way (Throne of Law `turmoil -1` next to "Order"), and the ai40
  designs read as legal builds only so (Ulm -2 -3 1 -2 2 2 = Order 2, Productivity 3, Cold 1, Growth 2,
  Misfortune 2, Drain 2; C'tis third byte -3 = Heat 3). The ai40 agent read the old output `"prod": -3` as
  Sloth 3 in every turn's notes. Output now goes through `model/scales.py` and never shows a sign; the numeric
  dict stays internal.
- **Ability names.** The stat screen's labels and tooltips are plain ASCII in `Dominions6.exe` (6.37) around
  0x32C0000-0x3300000, labels and tooltips interleaved, not paired
  (`tools/build_ability_glossary.py --dump-exe` writes them to `corpus/exe_ability_strings.txt`).
  `Exhaustion (%d, max to 150)`: "The unit gains fatigue each turn, but max up to 150" (BaseU column
  `exhaustion`, only Clockwork Soldier 2321 and Clockwork Horror 982, both 10). The per-round reading of the
  value is a hypothesis from the label, not host-tested. The glossary `staticdata/abilities.tsv` has a label for
  each of the 407 ability columns in use (from dom6inspector's MUnit.js) and a one-line note in our words for
  299 of them, written from those tooltips (29 columns are hidden: sprites, name lists, AI hints).

## E35: spell lists with filters (2026-11-12)

- `show spells` was 277 rows of id and name for MA Ulm at ai40 turn 40 (10.9 KB, no path, school or cost), so
  every spell needed its own `static spell`. It now prints counts without a filter and compact rows with one
  (`report/spells.py`): school and level, paths, battle or ritual, fatigue, gems, a short effect.
- `--next` (spells research would add) is computed from the data: school and research level, minus spells that
  attribute 278 restricts to other nations. Hypothesis. Check on ai40 t040: the same rule over Ulm's current
  levels gives 273 of its 277 known spells. Misses: three known spells without a school (105 Entrancement, 123
  Stun Magic Being, 127 Vine Fatigue; hidden from the lists unless `--all`), and 955 Sloth of Bears, known although
  the table restricts it to nation 12, while 956 Pride of Lions (no restriction) and 697 Cave Collapse (level 0)
  are not known. Divine spells (school 7) are not predicted: Ulm knows 10 of 27.
- Count, damage, range and area scaling, checked against the manual's spell tables (pages 120-150): a field
  N + 1000k is N + k x the caster's level in the spell's first path, so the manual's "+" value is the one at the
  spell's own level. Sloth of Bears 1013 at N2 = x15+, Summon Animals 2026 at N2 = x30+, Fire Ants 1008 at F2 =
  x10+, Flame Bolt 2011 at F2 = 15+, Arcane Bolt damage 1008 at S2 = 10+ and range 30 + 5 x 2 = 40+, Fire Darts
  count 1003 at F1 = 4+; 500 + N is the manual's "N+" (Summon Ogres 505 = x5+). Lists and `static spell`
  (`at_minimum_level`) show the value at the spell's own level.
- Effect 68 (Summon Animals 921, Animal Horde 1055): the data's unit is Horned Serpent 403 for both, the manual's
  example line is Wolf, and in play the spell gives mixed animals (user). Shown as "mixed animals"; what decides
  the kinds is not known.
## E36: path-boosting battle spells, buff names (2026-11-12)

- Buff and affliction spells: the damage field is a bit mask. Effect 10 uses `buffs_1_types.csv`, effect 23
  `buffs_2_types.csv`, effect 11 `special_damage_types.csv` (dom6inspector tables, vendored). Check: Personal
  Barkskin = Barkskin, Stoneskin = Stoneskin, Earth Grip = Earth Grip, Burn = Immolate. A few masks have no named
  bit (Cat Eyes, Protection from Fire, Battle Fury) and still read "bless/buff". `enchantments.csv` is not used
  for effect 81: Mist 790 came out as "Mists of Deception", so the numbering is not trusted.
- Path boosts (`report/spells.py PATH_BOOSTS`): buffs_2 bits Fire Power 262144 (Phoenix Power), Earth Power 4096
  (Summon Earthpower), Storm Power 8192, Water Power 524288, Nature Power 1048576 (Strength of Gaia), Magic Power
  128 (Power of the Spheres), Hell Power 131072; enchantment 40 Light of the Northern Star; Communion Master and
  Slave. The data has the flag, not the amount. Sources: the game's spell descriptions
  (`corpus/dl/dom6inspector/gamedata/spelldescr/`): "more powerful Fire spells", "only works during a storm",
  "can only be cast underwater", "elemental and sorcery paths", communion "two slaves ... one extra level ...
  four ... two ... eight ... three"; the +1 is the user's (2026-11-12). Summon Earthpower gives +1 earth as well (user, 2026-11-12,
  correcting an earlier "no level" read from its description, which speaks only of less fatigue and reinvigoration),
  and Reinvigoration 4 (user, 2026-11-12). Hell Power's amount is not known.
- `show spells --caster`: the second group adds 1 to every path the caster has at 1 or more (manual,
  Empowerment: items and "battlefield spells which confer a path bonus" need skill 1 in the path).

## E37: battlefield positions by name (2026-11-12)

- The squad and commander placement bytes (+176/+181, +196) are signed offsets from the centre of the Army Setup
  position box. x is depth, positive towards the enemy: GUI snapshot van3 t07_15 "moved closer to enemy (e.g. to
  the right)" stored x 8; t21_55 "moved to the very rear of the battlefield (still on centre on Y axis)" stored
  x -12, y 0. Manual p43: "The left side is the back of your formation, and the right side is the front". Over the
  fixture turn files the values run -13..12 on both axes, 358 of 539 squads are at (0, 0) (the default), and
  mages' own x has mean -6.8 (other commanders -3.9).
- Named levels (`orders/types.py`): depth front 10, front-middle 5, middle 0, back-middle -5, back -10; flank
  left -9, middle 0, right 9. The levels are our choice, kept off the edges because a squad has a width.
- Squads on the same spot are fine: the game interweaves them and spreads them to the sides when needed; the
  only wrong position is one outside the box (user, 2026-11-12). The CLI refuses raw offsets outside -13..12.
- Open: which y sign is the army's left (taken as negative = top of the setup box; no snapshot moved a squad
  sideways). Not host-tested; the bytes themselves are written as before (snapshot-confirmed).

## E38: squad morale from base leadership (2026-11-12)

- Manual p59 "Squad limits related to leadership values": base leadership 10 gives -1 morale and one squad, 50
  gives 0 and two, 100 +1 and three, 150 +2 and four, 200 +3 and five; each squad beyond that costs all squads 1.
  The commander type's base value counts (BaseU `leader`), not experience, paths or items.
  `model/commander_info.py squad_morale`. Base values between the rows exist (75: 84 unit types; 20, 25, 35, 40,
  60, 90, 125: a few each) and take the row below: unconfirmed (user).
- Squad size is not judged: a `fragile` mark and a `SMALL_SQUAD` warning for squads of four or fewer (manual p69)
  were added and removed the same day: four regenerating giants are a good squad, fifteen militia rout quickly
  (user).
- Warnings, never errors: `SQUAD_MORALE_PENALTY` on `split` and on `transfer` without
  `--squad`; `FORMATION_NEEDS_GOOD_LEADER` on line, double line and sparse for a commander below base leadership
  100 ("only available to good commanders", manual p59; the cutoff is the user's guess, unconfirmed).
- ai40 t026 example: Master Smith #106 (base 50) led squads of 9, 3 and 1: -1 morale to all three.
- Not done: the -1 for mixing undisciplined, undead or demons with other units in one squad (manual p59), and
  the per-turn brief line.

## E39: "Advance and cast spells" (2026-11-12)

- The manual (p46) lists five general commander orders: Stay behind troops (10), Attack (1), Cast spells (5),
  Advance and cast spells, Retreat (7). Own-order codes in the fixture turn files besides those and 0: 13 on 52
  commanders, nearly all mages of AI nations (Great Sage, Illithid Lord, Consort, Crone ...); 2 on 31, non-mages
  with a target set (Captain, Villain, Khan: "Fire", it seems); 3 on 14; 9 on 3.
- Confirmed the same day: GUI snapshot `corpus/snaps/ea_diff_game/t24_advance_cast` against `t24_base`, Arcoscephale
  Mystic #52 Schoinos given "Advance and cast spells": `own_stance` 0 -> 13 (and the record's nonce). The
  `BATTLE_ORDER_UNCONFIRMED` warning added with the inference is removed. What the order does in battle is the
  manual's description; no battle with it was examined.

## E40: multi-turn moves: the host routes (2026-11-12)

- GUI capture (user): `corpus/snaps/ea_diff_game/t24_musp_multi` (two multi-turn moves for Muspelheim, "Multi-turn
  path" on) and `t25_open` (the turn the host made of it). The file stores a move with a destination that is not
  this month's stop as order 1, parameter = this month's stop, param2 = the destination:
  - #39 Chtogul, 64 troops, in 5, sent to 23 (four provinces): the GUI wrote (2, 23, 0). After hosting he stands in
    2 and the turn file says (7, 23, 0). 7 is in no order file: of 2's neighbours it is the nearest to 23. The host
    chose it.
  - #93 Brynhild, alone, in 3, sent to 4: the GUI wrote (8, 4, 0). 8 is two provinces from 3 (by 9); she stood in 8
    after one month with (4, 0, 0), and in 4 after the second.
- Host probe `tools/oracle/exp_e40.py` (fresh files on that turn, three months, later months untouched `dom init`
  files; no CD key violation; raw in `tests/fixtures/oracle/raw/e40_multi_turn_move.json`). Written as
  (order, parameter, param2, param3):
  - (1, 2, 23, 0) on the army: 2, 7, 11 in three months, order (23, 0, 0) for the fourth. The same on a lone
    Gygja: 2, then 11 (two provinces), then 23. With the first stop two provinces off, (1, 7, 23, 0): 7, then 23.
    The host uses the whole map move each month; a first stop next door costs a fast commander a month.
  - (1, 3, 12, 0), parameter = the province she stands in: she stayed a month, the host wrote (8, 12, 0), and she
    was in 12 two months later. The host plans the whole way when asked; it costs the first month.
  - (1, 7, 12, 0), a first stop leading away from 12: she went to 7, then the host sent her 5, then 12.
  - (1, 12, 12, 0) and (1, 12, 0, 0), three provinces off: `invalid host_order 1`, both. (1, 8, 0, 0), two provinces
    off: executed in one month. A plain move, or a stop, that is not next door is legal within the map move.
  - (1, 9, 8, 1), the van3 t07_03 form: 9 the first month, 8 the second. One province a month, where the plain
    move 3 -> 8 took one month.
  - Sneak: (2, 30, 37, 1) and (2, 30, 31, 0) arrived in two months; (2, 31, 37, 0), parameter = own province: the
    host wrote (2, 30, 37, 1) and the scout arrived in three. (2, 36, 43, 0), where the way on from 36 leads only
    through a sea province or over rivers: the scout went to 36 and stayed there with (2, 0, 43, 0) for two more
    months. No way: parameter 0, the order kept.
- param3: 1 exactly when the way is stop then destination, province by province (t07_03; the host's own
  (30, 37, 1)); 0 on every longer way and on a stop that is not next door. The host takes either. The writer
  follows the pattern (`routes.waypoint_flag`).
- Map move: Muspeldottir and Gygja have 16 in the unit data. Manual 6.1 half-steps (plains 3, highlands 6) give
  3 -> 9 -> 8 (plains, plains, mountains) 3+3+3+6 = 15 and three plains provinces 18: the first was done in a
  month, the second never. The manual's cost table fits these; it is not built into the CLI.
- CLI: `order move|sneak <cnr> <province>` takes any province. Not next door: `orders/select.py resolve_move`
  fills `via` with the neighbour on the shortest way over borders open this month (`knowledge/routes.py`: sea
  provinces left out for an army that cannot enter water, an own province first) and the writer stores
  (via, province, flag). `--via X` names the stop, `--direct` writes a plain move. `MOVE_MULTI_TURN` tells the rest
  of the way, `NO_ROUTE` that none is open; `NOT_ADJACENT` now warns about a stop that is not next door. Several
  commanders: `move <cnr> <cnr> ... --to <province>`; `recruit <prov> <unit> --also <prov> ...`. Readers show
  `move>7>>23` and "move -> 7, on to 23". Byte check: `move 39 23` and `move 93 4 --via 8` on the t24 turn give
  the GUI's commander records (`tests/test_multi_turn_move.py`).
- Found on the way (ai40 review, plan 15):
  - Battle summary rows: `lost_mounts` was one u16; it is two counts, troops then commanders (26 rows in ai40 and
    cc35: the low byte only on rows with troops, the high byte only on rows with commanders; 5 Black Lords read
    256). Now `lost_mounts` and `lost_mounts_commanders`, both packed ints like their neighbours (hypothesis for
    the second).
  - Affliction bit 2048 has no name in the table; on ai40 t040 121 of 123 diseased units carry it and no healthy
    one. It is no longer shown as "unknown".
  - "Gold +-62" is the game's own event text.
  - `show recruitable` is `columns` + `rows` (12.7 KB -> 3.5 KB for ai40's capital); the brief lists other forts'
    commanders as the difference from the capital, afflictions one line each, and same-named recruits with their
    gear (24.2 KB -> 21.5 KB at ai40 turn 40).

## E41: forge prices, forge bonus, and what the host's cheat line measures (2026-11-13)

Prompted by ulm60: the CLI charged Ulm's smiths list price all game and the run's analysis concluded "no smith or
hammer discount". The user's game screen says otherwise. `tools/oracle/exp_e41.py` on ulm60 turn 23 (about 60
hosted runs), raw results in `tests/fixtures/oracle/raw/e41_forge.json`.

- **The host does not price a forge.** A forge order carries its main-path cost in `param2` (as a ritual does). The
  host compares the gem pool with that written number and nothing else: Odin (no bonus) with `param2` = 1 and one
  pearl taken forged a 5-pearl Enchanted Pike without a line; a Master Smith with 3 or with 1 fire gem written and
  taken forged a Fire Sword without a line. So the price rule lives in the game screen only, and the CLI mirrors it.
- **The cheat line is not a price oracle.** "unexplainable increase of wealth (gems N)":
  - N is counted in pearl value: every gem type but astral counts half (10 free fire, air, earth, nature or death
    gems read 5; 10 free pearls read 10; 1 free earth gem reads nothing). Halves round up or down from run to run of
    the same kind in a way not worked out.
  - For forging (and so probably for rituals) it compares the pool with the cost the order file states. With the
    pool left undebited it reads back the writer's own number, halved.
  - **The host confiscates N gems** (any types) when it prints the line: over all runs the turn's gem gain was
    20 - N.
  - Consequences for earlier entries: the E19 forge "measurements" (Blacksteel Sword 2, Smasher 5, Star of Heroes
    5) were the writer's formula prices 5, 10, 10 read back at half; they are removed from `measured/prices.json`.
    The E31 reading "25 for a first empower level" was an air path: 50 read at half, so the manual's 50 stands.
    Astral readings (Enchanted Pike 5, empower 30 and 45) were at full value.
- **The rule, from the user's game screen** (2026-11-13): list price by path level (manual table 5, 10, 15, ...),
  minus the forger's Forge Bonus (BaseU `fixforgebonus`: Master Smith 2, Priest Smith 1) and that of carried items
  (BaseI `fixforge`: Dwarven Hammer 2); they add up: a 5-gem fire item costs a Master Smith 3 and 1 with a hammer.
  On a two-path item the discount spreads: Fire Brand (5 F + 5 N) costs a Master Smith with a hammer 3 F + 3 N.
  A national rebate (BaseI `nationrebate1/2`, e.g. Blacksteel items for MA Ulm 60) is always 20% of the cost.
  `knowledge/prices.forge_discount` and `forge_gems(item, discount, nation)`; the writer puts the discounted cost in
  `param2` and takes both paths from the pool. Host run with the writer's own debit (Master Smith, Smasher, 8 earth):
  no line.
- Open: how an odd discount splits over two paths (the main path gets the larger half here); whether the rebate
  comes before the bonus and how it rounds; the floor (1 gem seen for 5 - 4); the percent bonus (`forgebonus`,
  Titan of the Forge), site bonuses and Forge of the Ancients are not applied; `FORGE_COST` above level 3 differs
  from the manual's table (code 25/40/60/80, manual 20/30/40/55/70): a game-screen reading would settle each.
- Probe lesson: a host line is evidence about what the host checks, not about the game's rule. Before reading a
  number off the cheat line, find which field of the order file it compares against.

## E42: thrones, the points to win, our claims, and the "seen" bit (2026-11-14)

Source: ulm60 turns 1-76 (`../dom_agent/runs/ulm60/turns`), diffs of the land, kingdom and settings records
around known events; settings compared over 15 fixture games. No host run.

- **Throne level** is the low 3 bits of land `throne_level`. The field also holds 8, 128 and 256 in provinces
  with and without a throne (ulm60 56: 256 at T40; 35 and 49, the capital: 128 at T76; van3 t21: 129). Those
  bits are not decoded; the model masks them off. This closes the "8 in `throne_level` after `dom init`" line of
  DIFF_TODO as far as the throne list goes: 8 is one of the other flags.
- **Every throne is in the file from turn 1**, with its site id, also in provinces never seen (ulm60 T1: all 8).
- **Seen**: land `terrain_cur` bit 32 is set on provinces the player has not seen and cleared afterwards. T13 to
  T14 it cleared on exactly 27, 57, 7 and 83, the turn of the message "sensed the location of 4 previously
  undiscovered thrones". `show thrones` and the brief list only thrones with the bit clear and count the rest.
  Once cleared, `terrain_cur` also carries the real terrain (27: map 0x8, then 0x28 with bits 61/62 on some
  provinces: not decoded).
- **Points to win**: settings `unk4`. 7 where the map has 9 points (ulm60, ai40, cc20, cc35, van3), 13 of 18
  (LADEr), 11 of 25 (dom6ea), 6 of 6 (test1, ttt1, godw), 7 of 7 (ea). Never above the map's total.
- **Who claimed a throne**: land `unk_f0` holds the claiming nation, 0 = nobody, for every nation (the GUI's throne
  screen; the user pointed out it must be in the file). ulm60: 33 = 60 from T56, 19 from T60, 83 from T62, each
  the turn after Ulm's `claim_throne` order (T55, T59, T61); the T58 order at 83, lost to Man that turn, set
  nothing. R'lyeh (89) on 2 and 7 from T45 at the latest, on 7 while the file still gave its owner as 0. Only
  throne provinces carry a value. The claim at 83 stayed 0 while Man held it T59-T60, so Man did not claim it.
- **Our claimed points** are also in kingdom `unk_a8` (0, 1, 2, 3 on the same turns), own nation only.

Confirmed by the user from the GUI (2026-11-14): ulm60 needs 7 throne points; at T75 Ulm had claimed three level 1
thrones (War 33, Night 19, the Fool 83) and R'lyeh two (Pride 7, Ice 2): what `unk_f0` and `unk4` say.

Built: `report/thrones.py`, `dom show thrones`, the Thrones block at the top of the brief, two Attention lines,
`game_info` `throne_points_to_win` and `turn_limit`.

## E43: answers from the game screen, and a ranged ritual (2026-11-14)

The user checked these in the GUI; no host run.

- **A new squad** shows `<set order>`, whatever a squad in that slot had before. The CLI now gives a new squad
  attack, no target, box, position (0, 0) (the user's choice of default); `SQUAD_SLOT_SETTINGS` is gone.
- **Forge**: Fire Brand (5 F + 5 E) costs a Priest Smith (bonus 1) 4 F + 5 E, and 3 F + 4 E with a Dwarven Hammer
  (bonus 3). An odd bonus leaves the extra gem with one path; the user reads it as the first path of the gem panel
  (F A W E S D N G B). Fire is also the item's main path, so the two readings are not told apart: an odd bonus on an
  item whose main path comes later stays a hypothesis. The floor is 1 gem a path. List prices: Robe of the Magi 40 A
  + 40 B, level 6 is 60, level 7 is 80. Kithaironic Lion Pelt 3 N + 2 E, which is what the item's row gives (level 1
  on both paths, `itemcost1` -40, `itemcost2` -60). Ten items have such a modifier; the five others with -40/-60 or
  -60/-60 are not multiples of 5 and stay hypotheses. With that, a forge quote is `confirmed` for levels 1-7, and a
  forge order the pool cannot pay is an error.
- **Empower**: a first level costs 50 (the cheat line's 25 was wrong, as E41 expected).
- **Storm Castle** is not in the order list while the walls are above 0: `STORM_WALLS_UP` confirmed.
- **Gems without a lab**: the screen gives none from the pool; commanders in one province still pass gems. The host
  accepts the order all the same (E19), so `GEMS_NEED_LAB` stays a note.
- **A capital's recruit screen** has national units only, none of the map's population type.
- **Throne points** (kingdom `unk_a8`): not verified, only level 1 claims seen. Stays a hypothesis.
- **Ranged ritual**: snapshot `corpus/snaps/ea_diff_game/t25_cloud_trapeze` against `t25_base`. Muspeldottir #62 in 3,
  Cloud Trapeze (1152) at province 8 (two provinces away, range 5): order 1 -> 9, parameter 1152, param2 3 (gems),
  param3 8 (the target), param4 and param5 -1, air gems 109 -> 106. `dom order cast 62 1152 --province 8` and
  `dom write` on the base give the same bytes (test in `tests/test_ulm60.py`). The format was known (E12); this is
  its first GUI capture with a target. It says nothing on range limits: the target was well inside.
- **Scout report text** (user's screenshots, ea_diff_game t25, provinces 1, 15, 16; the same text is in the turn
  file's type-5 message). After "about N enemy units" it names up to five main types (the first two are the counted
  ones), then "A huge X was seen towering over the army" (or "N huge Xs were seen"), "The army appears to be
  commanded by NAME the TYPE [who radiates power]", "A X was also seen in the army, it radiated power", or "a single
  X". No counts for any of these. `model/turnlog.scout_seen` parses them into `seen`; the brief's scout lines and
  `show scouting` show them. Checked against Arcoscephale's own file for 16: 57 Myrmidons and 40 Cardaces exact, 23
  Charioteers named third, the Mother of Monsters (the pretender) huge and leading; the report said about 180 for 129
  units (chariots are not counted apart). Its 2 Mage Engineers and Melissa were not named: no "radiating power" line
  does not mean no mages.

## E44: host probes: Defend Castle, stealth in scout reports, map move, long routes (2026-11-14)

Private install copy, ea_diff_game (both seats ours), fresh files, no CD key line in any run. Scripts
`tools/oracle/exp_e44.py`, `exp_e44_grid.py`, `exp_e44_castle.py`; raw results `tests/fixtures/oracle/raw/e44_*.json`.

- **Defend Castle (73) is plain defend (0).** Turn 23, the besieged fort of 12 (Muspelheim inside: three lone
  commanders and 10 Jotun Hirdmen; walls 0 of 200). The host logs `fortsiege: lnr 12, ss 61, ds 54 (fds 28),
  fortdef 0, maxfortdef 200`. The three commanders on 73: ds 54. On 0: ds 54. Two of them on research: ds 52 (the
  third's research was `invalid host_order 4 ... myland 0`). With Arcoscephale's two armies left in place ss is 244.
  So a commander inside adds to the siege defence unless it does something else, and 73 or 0 makes no difference.
  The host keeps 73 on a commander in a province without a fort (8) and 0 on one inside an own fort (3), no log
  line. The user: the order menu says "Defend Castle" inside a fort, the order then reads "defend". `defend_castle`
  is now a confirmed kind, `DEFEND_LEAVES_CASTLE` is removed, `NO_FORT` on it is a note.
- **Stealthy units standing openly are in the enemy's scout report; sneaking ones are not.** Turn 25, Muspelheim has
  reports on Arcoscephale's 27 ("a single Ettin") and 24 ("free from enemy military units"). An Oreiad moved 36 ->
  27 and a Scout 31 -> 24 by a plain move: 27 reads "about 2 ... commanded by Philia the Oreiad", 24 "a single
  Scout". The same two sneaking: 24 stays free. 27 reads "about 2 ... mainly Cloud Mages. A huge Ettin": the
  sneaking Oreiad was seen there, under another unit's name (Muspelheim's own scout hides in 27; whether that
  matters was not separated). Reports count commanders (5: "about 8" for 6 Gygjas, a Herse and a Commander) and
  not the province defence.
- **Map move.** A plain move (order 1, parameter = a province that is not next door, no stop) is carried out or
  logged `invalid host_order 1`. Sweeps on turns 18 and 25 (about 170 moves), then a grid on turn 25: every pair of
  provinces two borders apart, tried with each map move standing in the start (14, 16, 18).
  - Muspelheim, 75 grid moves, all fitted by: half-step 3 for plains and for Mountains, +1 in a province with
    Cold 1 or more, enemy or independent land +5 or more. The manual (6.1): plains 3, Highlands 6 (no Mountains in
    its table), snow +1, enemy +4. Map move 14 goes two provinces only over land without cold (5 > 6 > 12, 12 > 18 >
    26); 16 and 18 go two provinces in own land and never three. Two tests against "+1 under the own dominion",
    which fitted as well at first: 23 > 29 > 32 (29 cold 1, nobody's dominion) refused; 6 > 5 > 2 and back (5 cold
    1, Arcoscephale's dominion) refused. Both as the cold rule says.
  - Arcoscephale: all 22 grid moves refused, every one in its own land at Cold 0, where the table gives 12 points
    for map move 14. The same unit type (Commander, 34) makes 12 > 6 > 5 for Muspelheim. No province field
    (terrain bits, scales, dominion, unrest, the two undecoded high bits of `terrain_cur`) and no unit field
    separates them. Open.
  - Also not explained: two Sages (map move 14 in the data, one healthy) refused where a Commander would pass;
    border kind 16 (five borders of this map, not in the map manual's list); 3 > 9 > 15 by map move 18, refused
    at a table cost of exactly 18 with +4 (hence "+5 or more").
  - The table is in `constraints/knowledge/mapmove.py` with a test against the grid. It is not used for orders:
    with the Arcoscephale result a stop two provinces off could be dropped by the host, and a stop next door never is.
- **Long routes.** Turn 25, Arcoscephale's commanders in 31, first stop 30, destinations 3 to 9 provinces away,
  written (1, 30, dest, 0). The host moved all to 30 and wrote the next stop for the ways of 4 to 8 provinces
  (parameter 19, flag 1). Two came back as order 0 with the destination kept in param2: 39, three provinces off
  by independent 37 (border 30-37 is kind 16), and 12, nine off. Two Scouts sneaking 7 and 10 provinces off were
  routed. Muspelheim's 3 -> 38, 33, 35 (6 and 7 off, into enemy land) were routed. ulm60 T57: a sneak whose way from
  its first stop was 8 provinces came back with parameter 0, one of 6 was routed.
- **The ulm60 sneak the host refused** (T65, Scout 276 from 20 to 23): 23 is a sea. `MOVE_INTO_SEA` (plan 16)
  now refuses it; no probe needed.
- **Map move, second pass (the user's readings and a third nation).** The unit screen's Map Move is the data value
  +2 for a commander, minus the encumbrance of armor and shield (Mystic 14 in the data, 16 shown; Commander of Ulm
  14 + 2 - 6 = 10), and 2 less, or more, with old age (user, 2026-11-14). `mapmove.unit_points` does that; old or
  afflicted commanders are marked unsure. About 770 unit types carry 1 to 3 in the data column (an older scale).
  With real points Muspelheim's 43 sure grid moves fit plains 3, Mountains 3, +1 at Cold 1 or more, enemy +4 (the
  manual's number), and the two Sages that did not fit are simply old. Arcoscephale still does not fit: Melissae
  (26, 31 years) and a Mystic (37) with 16 points and a Commander with 14 were refused moves priced at 12.
  ulm60 turn 60 (`tools/oracle/exp_e44_ulm.py`, 78 moves over own land, raw `e44_ulm_t060.json`): Master Mason,
  Black Acolyte and Cloud Mage (16 points) made two provinces at a table cost of 13 to 16, the Commander of Ulm (10)
  none: Ulm sides with Muspelheim. At a cost of 15 or 16 the 16-point commanders made 3 of 9: every refusal but one
  starts in or passes 22 (Mountains, Cold 4), so cold may cost more than +1 when deep. Black Lord (mounted; 10 by the
  formula) made costs 13 and 14: a rider's armor seems not to count. Master Smith and Priest Smith (2 in the data)
  were refused everything from 13 up. Mounted Commander (15 by the formula, marked unsure) was refused 13 and 14.

## E45: bless effects: the table in the executable, picks and god state in the turn file (2026-11-14)

Source: `Dominions6.exe` 6.37 read as a file (`tools/build_bless_table.py`), fixtures ulm60 t13-t68, ai40 t10-t41,
`tests/fixtures/newlords`. No host run. Plan `plans/17. 2026-11-14. Pretenders and blesses.md`.

- **The bless table is in the executable**: 93 records of 0xC0 bytes at file offset 0x3be2f0, ended by a record
  named `end`. Record 0 is "Increased Morale" (the +1 morale of any blessing), 1-92 the effects a design can buy.
  Layout: name (32 bytes); i16 path0, level0, path1 (-1 none), level1 (paths 0-8 = F A W E S D N G B); u64 buff bits
  of `buffs_1_types.csv` (Barkskin 16, Flight, Quickness, Etherealness, Enlargement for Larger; Fortitude = the three
  physical resistances); u64 of `buffs_2_types.csv` (Blur bit 42, Displacement bit 43, unnamed there); up to seven
  (i64 attribute, i64 value) pairs; at +176 scale requirements as (u8 scale, u8 level) pairs ended by 0xff, scale
  codes 0-5 = turmoil, sloth, cold, death, misfortune, drain and 6-11 = order, productivity, heat, growth, luck,
  magic. Seen. Codes 0 (Fear) and the 6-9 range are read off the ordering, the others match the manual's table:
  hypothesis for those.
- **Attribute 550 = passive, 551 = stackable.** 550 sits on exactly the effects whose text says "All sacred units
  ..." (always on); 551 on the small ones (Resilient, Magic Resistance, the +5 resistances, Attack Skill ...). Every
  repeated pick in every fixture is a 551 effect (`tests/test_bless.py`). Hypothesis.
- **Cost = level0 + level1; incarnate = cost 5 or more.** The manual (4.1.4) states the cost rule; its bold
  "incarnate only" marks cover every effect of five points or more and none below (Larger, E4 N3, is bold), and the
  table has no field for it. Hypothesis. The executable's levels differ from the 6.36 manual for a few effects
  (Inspirational Presence F3, Resilience of the Earth E6, Fear D9 with Turmoil 1, Dread G8 with Magic 1): the
  executable is what the game uses.
- **The game's texts** are in a pointer list of key and text strings (`:bless <name>` then the text, next to the
  `:ab <ability>` tooltips): 99 keys, 92 used, 7 left over from older versions (Major Fire Resistance ...).
- **Design record `values` = the chosen effect ids**, one entry per pick, for every nation in a `.trn` and in a
  pretender file. Ulm's Odin (designed S3 D4 N4 G1 = 8 bless points): Magic Resistance (2), Poison Resistance (2),
  4x Resilient (4). mid_pythium_0: 2x Reinvigoration, Arcane Finesse. Strong hypothesis (ids, names and the point
  sum all fit; the user's bless screen reading would confirm).
- **Kingdom `unk_e` -> `god_paths`**: ten bytes, the own pretender's path levels F A W E S D N G B H as designed;
  zeros for other nations. Hypothesis (3 games).
- **Design record `awake` follows the game**: 1 while dormant and 0 once the god has arrived (Odin ai40 t10 -> t26,
  Cognat ulm60 t13 -> t23), 2 imprisoned, -1 dead (Belia from t56 with C'tis defeated; Cognat -1 at t66 and 0 at
  t68, called back). Hypothesis.
- **No "bless known" flag found.** The user: the game shows another nation's bless after a battle the player saw in
  which its sacreds fought blessed. Looked at over the ulm60 and ai40 series: every kingdom field of the own and the
  other nations, the design records, the relations block. Nothing changes per enemy nation except the relation
  entries. `show bless --nation` therefore shows a bless from first contact (a relation entry), as the user allowed.
  Still to look at: land and unit fields, with a GUI reading of which nations' blesses the screen shows on one turn.
- **Built**: `staticdata/vanilla/bless.tsv`, `dom static bless`, `dom show bless [--nation N] [--all]`, `bless`
  column and god `state` in `show nations`, two brief lines (incarnate effects off; bless known per nation).
- Not found in the data: bless effects that thrones give (the modding manual's `#blesshp` ... site commands have no
  column in `MagicSites.csv`), nation bless bonuses (`#blessbonus`).

## E46: the pretender file read as a design; design-point rules against existing files (2026-11-14)

Source: the 14 vanilla pretender files of the user's `newlords` (five more copied to `tests/fixtures/newlords`),
game manual 4.1 and nation chapter. No host run, no GUI reading yet.

- **Pretender file fields.** The unit record's `location` slot holds the form's monster id and `home` its hit
  points (`type` is 0xffff; the record is laid out as in a turn file, the game just uses the slots differently
  before a game exists). The commander record's `path_F..B` hold the designed path levels (the same ten bytes
  repeat in the 18-byte tail after an i32 123, followed by a constant `89 5a 00 00`). The high byte of the
  commander's +152 word (`unk_152`) is the dominion strength: 4 to 9 over the files, never below the form's
  `startdom`. Design record: six scales, `awake` 0/1/2 = awake, dormant, imprisoned, bless ids, god name.
  Hypotheses, all consistent over 14 files.
- **Unit record +66..+69**: the high word is the nation number in every file; the low word differs per file and is
  not understood (1870 and 2126 for two Pyrene designs of one form). Mounted forms (Allfather, Freak Lord) carry
  an extra id in `unk_40` and `squad` = 32768. These block writing a file.
- **Design-point rules** (manual): budget 450; dormant +150, imprisoned +350 in all (Pythium's imprisoned Monument
  only fits with 350, not 150 + 350); path level n above the form's own costs 8n, a new path the form's `pathcost`
  then 16, 24 ...; dominion candle n above `startdom` costs 7n; a scale step 40. The one form with a price in the
  data, Azure Dragon of the East (200, `#cheapgod20` for T'ien Ch'i), leaves exactly 9 points on the user's
  finished design: the rules fit there. Hypothesis until more readings.
- **Form prices are not in the data.** `basecost` is 10000 plus or minus a little for nearly every form
  ("auto-calculated"; Allfather 10040, Demilich 10020, Fountain of Blood 9990) and the inspector's formula does not
  cover pretenders. What the other parts leave on the user's designs bounds the price from above: Monument 162,
  Fountain of Blood 176, Monolith 211, Mother of Monsters 259, Allfather 329. Needed: the design screen's price list
  per nation (a screenshot of the form list is enough), then either a table or the formula.
- **Bless points** = levels above 1 over the nine paths, plus the nation's bonus: exact on all six 6.37 files
  (Ind +2 from the manual). The 6.2x files of Pyrene and the LA C'tis file spend 1-2 more than that: older effect
  levels or bonuses the manual does not list; not chased.
- **Nation rules** from the manual's "Scales & Blesses" lines and "prefers Heat scale +N":
  `constraints/data/pretender_nations.json` (`tools/build_pretender_rules.py`), 102 nations.
- **Built**: `src/dom_adapter/pretender/` (`form_ids`, `form`, `read_design`, `breakdown`), `dom pretender
  options|bless|show`. Not built: `check` of a full design and `build` (file writer).

### E45 addendum: the user's bless screen readings (2026-11-14)

- **Effect ids confirmed.** The user's Blessing screen for Ulm in ai40 reads "Morale +1, Poison resistance +5, Magic
  Resistance +1, HP +4": the decoded picks (Poison Resistance, Magic Resistance, 4x Resilient) plus the standard
  morale. A stacked pick shows as one summed line.
- **Known = a relation entry between the two nations**, on both readings: ai40 t41 shows every bless but R'lyeh's
  (relation entries 60-57 and 60-75, none for 89); ulm60 t75 shows all (entries for 57, 75, 89). So the "contact"
  rule already built is what the screen showed. Kingdom `unk_b6` of the other nation (non-zero for Man and C'tis,
  0 for R'lyeh in ai40; non-zero for all three in ulm60) fits these two readings as well, and the two disagree on
  earlier turns (ai40 t26: relation entries for Man and C'tis, `unk_b6` 0 for both; t33: C'tis has an entry and
  `unk_b6` 0). One reading of ai40 t33 (is C'tis' bless shown?) would settle it. Hypothesis: the relation entry.
- **Thrones add bless effects when claimed** (user). The site table carries them on thrones only (24 thrones:
  `mor`, `att`, `def`, `str`, `mr`, the resistances, `undying`, `reinvigoration`, `darkvision`, `aawe`):
  `static site` shows `bless_when_claimed`, `show bless` lists `from_thrones` for the nation that claimed them
  (land `unk_f0`, E42). Not checked against a screen with a claimed throne (ai40's Ulm has none).
- **Settled by the user's third reading (2026-11-14):** ai40 t33 shows C'tis' bless. The relation entry predicts that,
  kingdom `unk_b6` (0 for C'tis there) does not: known = a relation entry between the two nations, three readings,
  confirmed. ulm60 t75: the own bless list includes dark vision (Throne of Night, claimed), so throne effects are
  in the list; Attack +1 from the Throne of War was not mentioned either way.
- **Throne effects confirmed** (user, ulm60 t75): the own list also shows Attack +1 (Throne of War). Site columns
  as bless effects of the claiming nation: confirmed for `darkvision`, `att`, `mor`; the other columns by the same
  rule.

## E47: pretender body prices from the game's log; design-point rules confirmed (2026-11-14)

Source: private install copy, throwaway games of AI nations (`tools/oracle/exp_e47_godcost.py`, raw results in
gitignored `corpus/oracle/e47_godcost.json`), the user's three "Shriek" files with the design screen's points left.

- **The game logs the price of a body** when an AI nation designs its god at game creation (debug level 2):
  `pac: Eldest Dwarf -21,0,0,72,-23,-50,0 = 84`, then `godchassiscost mnr 2206, type 0, mc 10000, cost 80` and the
  running totals (`shape`, `dom`, `mag`, `fin gdp`, `randgod design points: 586/600`). `mc` is the unit table's
  `basecost`; `cost` is the price on the design screen. One game of 16 AI nations prices 10 to 20 bodies in about
  40 seconds (the AI weighs several bodies per nation). A god loaded from a pretender file gets no such line.
- **Prices are in `constraints/data/measured/pretender_forms.json`** (`exp_e47_godcost.py promote`). No body has
  been logged with two different prices over the runs, whatever the nation: the price does not depend on the nation.
- **Design-point rules confirmed on the screen.** The user's Hinnom Demilich "Shriek" (S3 D3 N3 G2 B3 on a D3 body,
  dominion 5 from 3, Order 2, Productivity 1, Heat 3, Death 1, Misfortune 2, Magic 2): 3 points left awake, 153
  dormant, 353 imprisoned. Computed: 450 - 216 (four new paths at 20 + 16 + 24, G at 20 + 16) - 21 (7 + 14) - 40
  (scales) - 170 (Demilich, from the log) = 3; +150 dormant; +350 imprisoned in all. Confirmed. Hinnom prefers
  Heat 2, so Heat 3 gave 40, not 120: temperature points count from the preferred value (the first build missed
  "Prefers" with a capital and was 80 off).
- **The user's other finished 6.37 designs** come out legal with 1 to 19 points left (Allfather 320, Monolith 210,
  Mother of Monsters 240, Freak Lord 100, Azure Dragon 200 minus 20 for T'ien Ch'i). The 6.2x files of Pyrene fail
  only on Fear (D8 then, D9 with Turmoil 1 now); `late_ctis_0` is 8 points and 2 bless points over (probably made
  with the mod on, like `late_tienchi_0`).
- **Scale limits**: 2 each way plus the manual's per-nation "limit +1" and the form's `more*` columns. Six cases on
  the user's files fit (Hinnom Heat 3, Muspelheim Cold 3, Ind Heat 3 and Turmoil 3, Pythium Order 3, Ulm
  Productivity 3); a form's negative value (Master Lich growth -1) is read as lowering Growth and raising Death:
  hypothesis.
- **Built**: `dom pretender check` (flags, a JSON design or a pretender file), prices in `pretender options`.
- Open: bodies the AI never picked (fit the `pac` parts), the file writer, the host's own legality check.

## E48: writing a pretender file (2026-11-14)

Source: the user's one-change saves (Shriek / Shriek2, Testodin / Testodin2, Nightworm, Fomoric) and all 6.37 files
in `tests/fixtures/newlords`.

- **A pretender file's unit record is the turn-file unit record moved four bytes down**: what the turn-file layout
  calls `location` is the type (the form), `home` the hit points, and the word called `unk_66` is age (low half)
  and nation (high half). Same form saved twice in one session (Shriek, Shriek2; Testodin, Testodin2): the only
  differences are the two name strings, the commander's `unit_id` (a counter: 0, 1, 2, 3, 5 over the files) and
  the changed path byte (commander record and the tail copy). So the age is picked per form and session
  (Demilich 1979, Allfather 615 and 629, Great Sage 236, Master Lich 2112), not derived from the design.
- **Form-specific bytes.** An unmounted, one-shape form differs from another only in the form id (twice), the hit
  points and the age. Mounted forms have bit 0x80 at record +27, `fe ff ff ff` in the tail and their own list
  there (Allfather also an extra id 802 before the constant 636); the Azure Dragon (`shapechange`) has an affliction
  bit and tail bytes of its own. 40 of the 298 forms have a mount or shape column.
- **Writer**: `pretender.build_file` patches a template file through the tree writer (`templates/plain.2h` for
  plain forms, `templates/form_<id>.2h` for the others: 501 Allfather, 246 Freak Lord) and recomputes the checksum.
  Thirteen 6.37 files rebuild byte for byte from their decoded design (`tests/test_pretender.py`).
- **Confirmed by readings**: Fomoric (MA Marignon, Great Sage, bless points 18 + 3 for the nation, all 21 spent):
  4 points left on the screen and computed. Nightworm (Master Lich, Death 3): the form's growth -1 allows Death 3.
- **Built**: `dom pretender build`.
- **Mounts and second shapes follow rules** (user's files of Devi of Strength, Dragon, Linnormr 2801, Great
  Sorcerer, with Freak Lord and Azure Dragon): a mounted form has 32768 in the slot the turn-file layout calls
  `squad` and -2 instead of -1 at tail +15; the id at tail +19 is the form's `shapechange` target when it has one,
  else the form itself; `secondshape` changes nothing. All 18 current-version files rebuild byte for byte, the
  special ones from the plain template. Forms with `startitem` (Azure Dragon: the item in the commander record and
  a unit bit), `startingaff` or `batstartsum*` (Allfather: an extra id 802 and a longer tail), `twiceborn`: 24
  forms, own template required (501 and 3929 present). Whether the game needs these bytes at all is not tested.
- **Host proof** (`tools/oracle/exp_e48_pretender.py`, private install copy). A new design built by the tool (MA Ulm,
  Great Sage "Probus", F2 E4 S5, dominion 6, Order 2 Productivity 3 Cold 1 Misfortune 1 Drain 2, three bless
  effects): `--newgame` logs "Load user created god" and turn 1 shows the god with those paths, the three effects,
  the scales in the capital, awake. Confirmed (dominion strength itself is not read back).
- **The game rebuilds the form from its id.** Built from the plain template with nothing but the id, hit points
  and the two rules above: an Allfather still has its Divine Stallion on turn 1 (the same as the one built from the
  game's own file), a Linnormr (2803) has its Ring of Dwarven Gold, Titan of the Forge and Idol of Beasts load. So
  no form needs a template of its own: `NO_TEMPLATE` is gone, every form can be built. The file's age is not kept
  as written (500 written, about 300 on turn 1; Allfather's 629 was kept): not understood, harmless.
- **Body prices after 76 games**: 258 of 298 (`measured/pretender_forms.json`). The 40 without a price are bodies
  the AI did not pick in these runs (second-shape entries such as Morrigna 3077/3078, Titan of Crossroads 3206/3207,
  and bodies of a single nation such as Nazca's five).
- **Sacreds a nation's dominion raises are not in the tables** (user: MA Asphodel's Sagittarian Carcass, a sacred
  free arrival). No unit, site or nation column names unit 1093; its own text says the Carrion Lords' rites raise
  it, and the manual's nation entry says "Dominion: Reanimates the unburied dead as manikins. Carrion beasts
  everywhere ... Magic scale increases the chance of better reanimations". `tools/build_pretender_rules.py` now
  keeps each nation's "Dominion:" (22 nations) and "Priests:" lines; `pretender options` (nation_rules) and
  `pretender sacred` (nation_dominion, nation_priests) print them. Which units the reanimation gives is hard-coded
  in the game and not decoded.

## E49: Asphodel's reanimation, probed; "Awaken Manikins" not identified (2026-11-14)

Source: `tools/oracle/exp_e49_manikins.py`, private install copy, a fresh MA Asphodel game made from a tool-built
pretender (`corpus/scratch_save/_e49/e49a`, turn 1; the nation starts with a Carrion Centaur, H1, in the capital).
Raw results `tests/fixtures/oracle/raw/e49_manikins.json`. One hosting per code written raw into the priest's record.

- **Asphodel's dominion raises units in the capital every month without any order**: a priest on defend (0) got,
  over three runs, nothing; one Carrion Boar; and a Carrion Commander, a Carrion Horse, two manikins and three
  Sagittarian Carcasses. So the sacred Sagittarian Carcass is a free arrival of the dominion (the user's point),
  and the yield of any order is hidden in this noise.
- **21 = reanimate ghouls works**: 5 Ghouls both times. 23 gave one Longdead. 20 came back as 0 (not an order).
- **22, 24 to 30 are all kept by the host with no `invalid host_order` line**, and none gave a result that stands out
  from the free arrivals (27 gave 7, 10 and 9 units, the others 0 to 5; a do-nothing run once gave 9). Units raised
  by an order are not put under the priest (the ghouls were not), so that test does not separate them either.
  Not identified. A GUI save with the order set on a carrion priest gives the code at once (DIFF_TODO).
- **Settled by the user's GUI save (2026-11-15, `test_asph` turn 1, snapshot `corpus/snaps/test_asph/t01_awaken_manikins`):
  Awaken Manikins = order 27**, parameters 0, on the starting Carrion Centaur. `dom order awaken_manikins <cnr>`
  written on a fresh file gives the same body bytes as the game's file. The probe's richest code was 27 as well.
  `reanimate_ghouls` (21) is now a confirmed kind (host-executed above).

## E50: corpses in the province record: two candidate fields (2026-11-15)

Source: fixtures ulm60 t13-t68, ai40 t10-t41, the Asphodel probe game e49a turns 1-2. No GUI reading yet.

- **Land `unk_b1` and `unk_b2` (the two i16 after `throne_level`) behave like corpse counts.** Both are 0 in most
  provinces and both shrink by about a fifth a month when nothing happens (ai40 t40 -> t41: `unk_b2` 72 -> 59,
  97 -> 77, 76 -> 60, 39 -> 31; `unk_b1` 172 -> 145, 82 -> 65, 12 -> 9).
- **`unk_b2` jumps where battles were fought** (ulm60 t56: battle provinces 83 and 87 hold 121 and 124; t68: province
  80, fought that month, 111).
- **`unk_b1` rises without battles**: every province under Asphodel's dominion on turn 2 of e49a (2 to 20; "Dominion
  kills population"), C'tis' capital in ai40 (172). Reading: `unk_b2` = the dead of battles, `unk_b1` = dead
  population. Hypothesis; which of them (or their sum) the game shows a necromancer as "corpses", and which one the
  reanimation orders use, is not known. The file carries both for every nation, also one without necromancers.
- Not exposed by the CLI yet. Needed: one GUI reading of a province's corpse number in a game where both fields are
  non-zero (DIFF_TODO).
- **Settled by two readings of the user's (2026-11-15): land `unk_b1` is the corpse number the game shows.** 67 for
  province 21 in test_asph turn 3 and 86 for Ulm's capital (49) in ulm60 t75, both exactly `unk_b1` with `unk_b2` 0.
  Ulm has no necromancers, so the number is shown to any nation for its own provinces. Field renamed `corpses`
  (confirmed); `show province` and the `corpses` column of `show provinces` give it for own provinces. `unk_b2`
  (battle provinces) stays unexplained: not part of the shown number in these two readings because it was 0 in
  both; a reading of ulm60 t75 province 29 (corpses 0, `unk_b2` 19) would tell.
- **Who sees the number (user, 2026-11-15):** in ulm60 t75 the game does not show corpses for province 29 "due to no
  death mage"; the capital (Odin, D4, stands there) shows 86; in test_asph the capital shows 67 with only a Carrion
  Centaur (undead, H1) there. Rule built: the CLI gives `corpses` for a province where one of the nation's commanders
  with death magic or an undead priest stands, nothing elsewhere. The undead-priest half rests on the one Asphodel
  reading (hypothesis).
- **Settled (user, 2026-11-15, test_asph turn 5 after a battle in province 13): the game shows the sum.** 63 corpses
  on the screen; the file has 15 in the first field and 48 in the second. So `unk_b2` = `corpses_battle`, the dead
  of battles, and the shown number = `corpses` + `corpses_battle`. Both fields confirmed; the CLI gives the sum.

## E51: a global enchantment, cast through the plain ritual order (2026-11-15)

Source: `tools/oracle/exp_e51_global.py`, three hostings of a copy of ulm60 turn 76 on the private install copy; raw
in `tests/fixtures/oracle/raw/e51_global.json`, the last turn file in `tests/fixtures/games/ulm60_e51_global`.
No GUI capture.

- **A global is an ordinary ritual order.** `cast 173 846` (Mother Oak, Nature 5, 50 gems) wrote order 9,
  parameter 846, param2 50, param4/param5 -1, and the host cast it: "Odin has cast Mother Oak. A global enchantment
  for Odin.", no `invalid host_order`, no cheat line, 50 gems gone, nature income +10 from the next month.
  Confirmed (host), like every other ritual; nothing global-specific is in the order.
- **The enchantment record of a global holds the caster's province, not 0** (province 49, the capital where Odin
  stood), `months` 999, and the first byte of `unk_16` is 1 (0 on Man's Tapestry of Dreams the turn before; one
  sample each, so not used). The CLI decides "global" from the spell data (ritual with effect number 81: 53
  spells) and shows `global: true`, `cast_from`.
- **`argument` = the spell's `damage` value**, the enchantment number: Astral Projection 37, Tapestry of Dreams
  138, Mother Oak 46 (3 of 3).
- **Casting our own global again replaces it and spends the gems.** Month 3, same order: "The global enchantment
  overpowered the previously existing Mother Oak and took its place." and "Your global enchantment was dispelled
  when another global enchantment was created." The record is unchanged. Rule `GLOBAL_ALREADY_UP` (warning,
  confirmed for our own; over another nation's it is the manual's contest, hypothesis).
- From the manual (p. 77), not probed: 3/5/7/9 slots by game setting (the CLI assumes 5, `GLOBAL_SLOTS_FULL`); a
  cast with every slot taken contests a random global, our own included; dispel mechanics +1 per extra gem and +5
  per caster level above the requirement plus dice; at most path level x 100 gems; the global ends when its caster
  dies. `static spell`, `show castable --spell` and the cast reply (`GLOBAL_NO_EXTRA_GEMS`) say what extra gems buy.
- Also seen: `empower nature` 4 -> 5 took 75 gems with no cheat line (the 15 x level rule holds at 5). The probe's
  third month wrote the pool to -25 through `Experiment.orders` (the harness applies despite the `NOT_ENOUGH_GEMS`
  error); the host cast anyway, left the pool at 0 and printed a cheat line of 13 gems.
- **Another nation's global is in our turn file** (`tools/oracle/exp_e51_seen.py`, a copy of ea_diff_game turn 25,
  raw in `tests/fixtures/oracle/raw/e51_seen.json`): Muspelheim's pretender was empowered to Astral 5 and cast The
  Eyes of God (1181); the next turn file of Arcoscephale holds the same record as Muspelheim's (nation 34, months
  999, argument 15). Arcoscephale got no message about it: the list is the only notice. Confirmed (host).
- **The province field of a global is the province it is tied to, or 65535.** Mother Oak ("increases Growth in the
  province where it is cast") has 49; The Eyes of God has 65535. The CLI gives `cast_from` only in the first case.
  This is the "origin" the manual says the F6 screen lists.
- `show brief` has a "Global enchantments in effect" block: one line per global, the owner (or "ours") and the
  spell's one line of numbers.
- The host cast both of the second probe's orders with the gem pool left untouched (cheat lines of 75 and 50 gems):
  it does not check the pool for an empowerment or a ritual.
- Open: where the record keeps the extra gems; the slot-limit setting.

## E52: change shape = the unit's monster number in the order file (2026-11-15)

Source: `tools/oracle/exp_e52_shape.py` on the private install copy, raw in `tests/fixtures/oracle/raw/e52_shape.json`.
No GUI capture. The need: an agent designed a Carrion Dragon pretender (1026, other shape Carrion Lord 1027) and the
CLI had no way to change shape.

- **Hypothesis tried: the change is not an order code; the unit record's `type` in the `.2h` is set to the unit
  data's `shapechange` number.** One control and one swap hosting on each of two bases:
  - `_e48/e48_linnormr_plain` (MA Ulm, turn 1): pretender #90, Linnormr 2803 (hp 181) -> next turn Svartalf
    Mastersmith 2802, hp 12; control stays a Linnormr.
  - test_la_pyrene (LA Pyrene, turn 17): commander #166, Sorgina 4046 (hp 10, researching) -> Black Cat 4047, hp 4,
    the research order kept; control stays a Sorgina.
  In both swaps: hosted, no `invalid host_order`, no "unexplainable" line, magic paths and afflictions unchanged.
  The host rescales the hit points itself; the probe left them untouched. Confirmed (host) for these two.
- Built: `dom order change_shape <cnr>...` (kind `change_shape`, not a commander order, one per commander in the
  ledger), rule `SHAPE_NO_OTHER` from the `shapechange` column (180 units), `show commander` lists it under
  `special_orders` with the other shape. The target is the other shape of the unit as the turn file has it.
- Not known: whether the game's own button writes more than the type (hit points, a flag); what happens to items
  the new shape has no slot for (manual, turn step 63: "The game validates orders and items, changes shapes if
  necessary"); whether the host would take any monster number at all (the CLI only offers the unit's own
  `shapechange`); forced shapes (`firstshape`, `secondshape`, land/water shapes) are the game's business and are not
  touched.
- **From the game screen (user, 2026-11-15, the Carrion Wyrm in both shapes):** Carrion Lord hp 63, size 4, prot 2,
  str 21, att 8, def 8, slots two hands, bow, head, body, feet, three misc; Carrion Dragon hp 240, size 10, prot 16,
  str 29, att 16, def 9, a crown slot and three misc. Both show Death 5, Nature 5, the same leadership, age and map
  move. The unit data gives the base values (dragon hp 200, prot 11, str 27; lord hp 53, prot 2, str 19; the screen
  adds this god's bonuses) and the same slots apart from misc (data 2, screen 3). **Items stay on the commander
  through a change; one without a slot in the new shape has no effect** (user). Paths did not change for this
  pretender but may for others (user); the dragon's unit data has `magicboostALL` -2 with `magicboostD` and
  `magicboostN` +1, which would make D and N 4 in dragon shape: not what the screen shows, so the CLI does not
  apply the column to casting and only prints it (hypothesis).
- Built from that: `special_orders` gives a `changes` line (base stats, slots lost or gained, the shape's magic
  columns, flying / stealthy) and `items_without_slot`; rule `SHAPE_ITEMS_IDLE` (warning) on the order.
- **The agent's own pretender, and the "4 in the design screen, 5 in the game" question (user, 2026-11-15).** The
  game's design screen shows the Carrion Dragon as N4 D4 in dragon shape; in the game both shapes show N5 D5.
  Checked, in this order:
  - The writer stores what the game's tool stores. `mid_eriu_0.2h` (game-made, Dragon 266, N8) rebuilds byte for
    byte through `build_file` given its own age; `late_tienchi_1.2h` (Azure Dragon, S5 N6) too. So the file's
    paths are the design's paths, paid from the form's base (D1 -> 5 and N1 -> 5 here), as in a game-made file.
  - The game keeps those numbers through both shapes. test_asph turn 1: the god starts as the Carrion Lord (1027)
    with 5 / 5 in the commander record; after `change_shape` and a hosting it is the Carrion Dragon (1026, hp 260)
    with 5 / 5 (`tools/oracle/exp_e52_magic.py`, raw in `tests/fixtures/oracle/raw/e52_magic.json`). cc35's
    game-made Azure Dragon stands in dragon shape on turn 1 with the file's S5 N6.
  - Empowering Death costs the same in both shapes (the host's cheat line said 45 gems for the undebited order as
    the Lord and as the Dragon; the path went 5 -> 6 both times), so empowerment counts the stored level.
  - The design screen's 4 / 4 equals the unit data: `magicboostALL` -2 with `magicboostD` / `magicboostN` +1 on the
    dragon. Where the game applies that in play (casting, research, the unit screen after a hosting) is not
    measured; the CLI does not apply it. A ritual that needs exactly the stored level, cast in dragon shape, would
    settle it.
- `change_shape` is now host-confirmed for three units: Linnormr, Sorgina, Carrion Lord -> Carrion Dragon.

## E53: MA Asphodel's building prices, measured (2026-11-15)

Source: `tools/oracle/exp_e53_asphodel_prices.py` on the private install copy, raw in
`tests/fixtures/oracle/raw/e53_asphodel_prices.json`. Two bases, both turn 1 with a forest capital: the unmodded
`_e49/e49a` and the user's test_asph (**which has the mod DomEnhanced2_16 enabled**; its host log prints
"illegal itemslot value" warnings while the mod's units load).

- Manual 17.39: "Very Primitive Forts (50% more expensive), temples cost 300 in forests, temples produce nature
  gems, labs cost 300 in forests". The CLI already quoted these from the manual (hypothesis).
- Method: each building ordered with the treasury left as it was; the host's "unexplainable increase of wealth
  (gold N)" is the price (E14/E17). Everything in the capital: the laboratory demolished and built again, a temple
  ordered where one stands (the host prices the order all the same, E19), the fort demolished and Palisades ordered
  with the treasury set to 5000 (the line less the gold added).
- **Result, the same in both games: laboratory 300, temple 300, Palisades 1500**, each equal to the CLI's quote and
  to what `dom order build_*` deducts. Now `confirmed` (`measured/prices.json`: `lab:53:forest`,
  `temple:53:forest`, `fort:53:0->1`; a terrain price has its own key).
- Not measured: Asphodel's prices outside a forest (600 by default; the manual names no other), because no game
  has an Asphodel province that is not a forest: test_asph's border 3 - 2 is impassable (the CLI said
  `BORDER_IMPASSABLE`, the host rejected the move with `invalid host_order 1`). Also not measured: the temple's
  nature gems.
- Seen on the way: after the 5000-gold month the treasury came back as 0 in both games, so a treasury far above
  what the host expects is not kept (one observation each). The fort order showed as under construction the next
  month (`FORT_IN_PROGRESS`).
- The E52 runs on test_asph (the Carrion Wyrm's shapes, the empower prices) were therefore made in a modded game.
  The Linnormr and Sorgina runs were not.

## E54: the real terrain is `terrain_cur`; the map file's mask has no forests (2026-11-15)

Report from a play session: on random maps the CLI showed no forest, swamp, waste, farm or highland province, and
called Asphodel's forest capital "Plains". No host run; every saved game under `savedgames/` read (25 turn files).

- The land record has two u64 masks. `terrain` equals the `.map` file's `#terrain` line. A random map's file carries
  only size, sea, deep sea, freshwater, cave, cave wall, mountains (bit 23) and the start/throne marks: the game
  deals out the land types when it creates the game (`--forestpart` and the like) and does not write them back.
  The CLI read this field.
- `terrain_cur` is the terrain the game plays with. In a province the player has seen it has the land type:
  asph1 70 Asphodel 0x80 (Forest; map 0), ulm60 39 Carrion Mire swamp, 32 Searing Sands waste, 12 Titansbreath
  Peaks highlands, 30 Grain Gate farm, 8 Sea Stag Lake sea + forest (a kelp forest). The names the map generator
  gave agree with it. It can also lack map bits (mountains or freshwater gone: test_asph 3 map 0x800000, now
  forest) and carry the site-frequency bits 13-22.
- In a province the player has **not** seen, `terrain_cur` is blanked to bit 32, plus the sea bit (1,982 of 1,984
  unseen provinces add exactly bit 32 to nothing; E42 found the bit). So the land type of an unseen province is
  not in the player's file. `ftherlnd` is not parsed for lands.
- Over all files: of the seen provinces about half have a land type the map mask lacks; none of the unseen ones
  has one in `terrain_cur`.
- Fix: `staticdata/terrain.effective(cur, base)`: the game's mask where seen, else the map's with
  `terrain_known: false` (a sea or a cave wall is known either way). Unseen land shows `Land type not seen`
  instead of `Plains`, its terrain kinds start with `unknown`, and a ritual's target-terrain condition does not
  refuse on a land type that is not known. Readers: the province model, the map built without map files, the
  price view of `orders/apply.py`; everything in `constraints/` goes through `Context.terrain_mask`.
- Not decoded: bits 61 / 62 (one or both on most seen land provinces), 37, 35, 40, 59 (cave plane). Freshwater
  (bit 3) is on 38-63% of a random map's provinces, in both masks: not checked against the game screen.
  LADEr (hand-made map) has four seen provinces whose `terrain_cur` lost a land type the map gives (44: farm +
  mountains -> 0; 53: forest -> highlands): not explained.
- **Map move, scored again** (the E44 probe data, no new host run). E44 priced the ways with the map mask, so every
  forest, swamp and waste counted as plains. With `terrain_cur` and one more unit flag the manual's table fits
  every sure mover of the three sets: Muspelheim 43 of 43, Arcoscephale 11 of 11 (E44: "not explained"; its land
  is forest, highlands, waste and swamp, a 14-point Commander over a forest costs 16), Ulm all but the mounted
  Black Lord. The flag is `snowmove` in the unit data (Muspelheim's giants): no +1 for snow; without it they could
  not have crossed the Cold 3 forests the host let them cross. Left over: mounted commanders, old-scale data
  values, and unsure movers one point off (Gygja through a mountain swamp, Muspelgygja through two forests).
  The table is still not used for orders.


## E55 asph1: the turn file after a victory, besieged moves, mindless squads, monthly rituals (2026-11-15)

Source: the asph1 run (MA Asphodel, 53 turns; dom_agent `runs/asph1`), fixtures `tests/fixtures/games/asph1_t*`.

- **Victory.** Settings `winnerid` is 255 while a game runs and the winner's nation id in the turn file written by the
  hosting that ended it (asph1 T53: 53 after the fourth throne claim; `dom6ea_` T78: 44 with every rival defeated).
  The host log of that hosting has `Game Victory: 53 [Asphodel, Carrion Woods]`. In that file the statistics block
  ends with `i16 -1, u16 1` instead of `u16 0`, followed by one 8-byte record per province per turn (53 x 132 =
  55968 bytes; u16 owner at +2, 0xffff nobody) and then the usual u32 0x3102 before the battles: the map history
  for the end-of-game replay. Kept as one blob (`map_history`). The lands block is also much larger in that file
  (every province shown).
- **Move out of a besieged fort.** E13 saw the host reject it (`invalid host_order 1`, walls standing). asph1 T30:
  15 commanders inside the breached Bramble Fort at 41 (walls 0) were given a plain move to 54 and all arrived; no
  rejection line in `host_t30.log`. So the headless host polices it only while the walls stand. The game's
  interface offers no Move there at all (user), so the CLI refuses both. Sneak out for an all-stealthy army: allowed
  by the game (user); not measured on the host.
- **Mindless and other units in one squad.** asph1 T25 -> T26: three transfers put non-mindless units (Sagittarian
  Carcass 1093 and Carrion Fury 4027, morale 18) into squads of mindless ones (manikins, longdead, carrion
  beasts; morale 50). On T26 exactly the non-mindless units stood unled, the others had arrived. The seat's
  "sacred" reading was wrong: #103 led 15 Centaurs and a Carcass (all non-mindless) in one squad. Rule from the
  game's interface (user): a squad is mindless or not.
- **Undisciplined.** asph1 T3-T5: squads with Satyrs (data column `undisciplined`) read back as formation skirmish,
  order none, whatever was written; position and target were kept.
- **Monthly rituals.** A monthly cast renews at hosting from the pool the turn's orders left, before gem income.
  Checked on four turns with `report.brief.monthly_shortfall` on the order file after the turn: T26 pool 0, need 8:
  4 of 5 casters on defend next turn; T49 9 of 12: 2 of 6; T50 11 of 18: 4 of 9; T51 19 of 18: none.
- **Bramble Fort commander points.** 2 a month for the capital and for forts made by Carrion Fortress (a 4-point
  Panic Apostate in 2 months, a 2-point Black Dryad every month); a gold-built Palisades in the same game gave 1.
- **Remote site search.** Spell effect 48 with the path index as argument: Arcane Probing 665 (astral), Dark
  Knowledge 952 (death), Voice of Apsu 971, At the End of the Rainbow 986, Augury 1283, Haruspex 1289, Auspex 1297,
  Gnome Lore 1299, Bowl of Blood 1388.
- **Open.** `dom6ea_/early_rlyeh.trn` (T78, also a finished game) still stops at the mercenaries block
  (`mercenary index 65535`); not looked into.

## E56: the positive relation value counts fighting; the password is in the header only; network serials (2026-11-15)

From plan 18 (remote play and diplomacy). No host run: turn files of the saved runs and the fixtures.

- **Positive relation code = a count of fighting.** The brief printed it as `contact (code 17)`. Tabulated per turn
  against the battles in the same turn file for seven seats (asph1 Asphodel, ai40 Ulm, ulm60 Ulm, cc35 Agartha and
  T'ien Ch'i; `dom_agent/runs/<game>/<seat>/tNNN/before/*.trn`): the value appears with the first battle against
  a nation (5 to 13), changes only in a month with a battle between the two, never falls, and stops at 100
  (asph1 Ulm: 7 at T18, 100 from T35; ulm60 C'tis: 13 at T18, 100 from T39 and still 100 after C'tis was
  defeated; ai40 C'tis 12, 17, 24, 28 ... 79). Not one change in a month without a battle. Independents (nation
  0) and the special nation 4 have one too. So it is not a diplomatic state and not a declaration of war. Shown
  as `fought` in `show diplomacy` and as "at blows with you (fighting count N/100)" in the brief. This also fits
  the user's rule for blesses (E45): an enemy's bless is known after a battle, and the relation entry appears
  with the first battle. What the game uses the number for is not known.
- **War countdown.** The `(nation, nation, months)` list before the score rows (E29) is now shown
  (`relations.war_countdowns`, the brief's Nations line). Still one observation: Man on Ulm, 8 down to 1.
- **What other nations send, by the game's wording** (E22 texts): `We have received N gold from X.`,
  `We have received N <Path> gems from X.`, `We have received a magic <Item> from X.`, `A herald has arrived
  from X. ... proposes peace and a non-aggression pact`, `Our herald sent to X has returned. ... has been
  accepted`, `... the head of our herald has been returned`, and `A messenger has arrived from X.` followed by
  a blank line and the text the sender typed. The AI nations' war texts ride the messenger form: `A message
  from X` / `We hereby declare war upon your unholy nation.` and `Let the war begin!`. Only the messenger body
  is text a player typed; `model/turnlog.classify_diplomacy` keeps it apart as `foreign_text`.
- **Password.** 2 of the 79 pretender files in the user's `newlords` and both network games' `.trn` and `.2h`
  carry a header `password`; in each file the encoded password occurs exactly once (the header), with no plain
  or 0x4F-encoded copy elsewhere. `dom pretender password` / `build --password-env` therefore set the header
  field. Not yet checked in the game: that a file written this way asks for the password (plan 18, E63).
  `dom re tree` printed header passwords in clear; it now prints `<set>`.
- **Serial in network games.** Both network fixtures (LADEr, dom6ea_): turn file serial 103 (the server's), the
  game's own order file 100000 (the installation's). A first order file built by the CLI from such a turn file
  used to get 103 + nation. Now a network game (game name `srvgame_...`) takes the serial from the nation's
  existing order file, `--serial`, `$DOM6_SERIAL` or the pretender files in `newlords`, and fails with
  `SERIAL_UNKNOWN` otherwise. Whether a server rejects a foreign serial is not measured (plan 18, E58).

## E57: the server protocol, from a capture; `dom net`; password and serial on a server (2026-11-16)

- **Capture.** `tools/net_proxy.py` relayed the 6.37 client to a local `Dominions6.exe -S -T --port 6001 --era 2
  --randmap 10 capgame` (two human nations, MA Ulm with a password, MA Machaka without). Data in
  `corpus/net/cap1` (git-ignored; the password is readable in it): 13 labelled steps, 6 connections, every byte
  parsed. The client and the server shared one save folder, so the client skipped downloads of files it found
  there; one turn download and one refused one are in the capture.
- **Frames.** tag, `H` (plain) or `J` (u32 plain length + zlib), u32 length, body. Tag `f` for messages. A file
  from the server: frame `i` (u32 size), frame `g` (size, a check value, 0, the check value, then the message),
  answered by frame `h` `37 01`. A lone byte `e` from the server every two minutes. The check value's rule is not
  known; the client never has to make one (order files up to 14 KB went as one `f` frame; larger is untested).
- **Messages** (first byte): `3d` hello (u16 637, u32) -> `04` status; `03` -> `04`; `11` -> `12`; `01` nations
  played (500 bytes); `19` u32 serial ^ 0x64, 47, 613; `05`, `15` -> `02`, `06`, `16` (per nation a check value of
  the order file the server holds); `13` -> `14` map files; `07` u16 nation + password -> `08` ok + `2b` + u32 +
  the .trn; `09` u16 nation + password + `2c` + u32 + the .2h -> `0a` ok; `34` pretender upload; `24` progress
  text; `0b` -> `0c`. Details in `src/dom_adapter/net/protocol.py`.
- **Status `04`.** State (1 waiting for pretenders, 2 running), game name, era, a timer in ms (15 s before the
  start, 3 s before hosting once all had ended; -1 or 0 otherwise; whether it carries the deadline of a timed game
  is a hypothesis), arrays of 250 bytes: slot (1 human), orders (1 unfinished file, 2 turn ended), connected;
  then the turn and the **turn key, equal to the `turnkey` in the header of that turn's files** (952 on turn 1,
  4450 on turn 2). A new turn is seen without a download.
- **Password.** Sent as plain text in `07` and `09`; the server checks it for both (wrong password: `08 00`,
  `0a 00`). The client's own password dialog was answered locally once the turn file was in the folder.
- **Unfinished against ended.** The two uploads differ in header status (1 / 0) and the nation's unfinished flag,
  as in a local game; the status shows 1 or 2.
- **A stale file is taken.** After hosting, the client uploaded turn 1's order file again; the server answered
  `0a 01`, stored it and did not count it. `dom net submit` therefore compares turn and turn key first
  (`STALE_ORDERS`) and reads the status afterwards (`acknowledged`).
- **Closed loop** (scratch copy of capgame, server on port 6011): `dom net status`, `fetch` (no password, wrong,
  right), `init`, orders, `write`, `submit` for both nations; the server hosted turn 2 -> 3 -> 4 and the orders
  were carried out (patrol on turn 3, research on turn 4). Downloads were byte-identical to the server's files.
- **Serial on a server.** Turn 3's order file went up with serial 555555 instead of 100000: taken, hosted,
  carried out. A self-hosted server writes turn files with the installation's serial and the plain game name
  (not `srvgame_`), so `is_network_game` is false there and the local serial rule applies. Illwinter's servers
  (serial 103, `srvgame_`) are not measured.
- **Password set by the CLI, in the game** (user's test, game `test_ulm_pass`): the pretender exported with
  `--password` asks for it in the pretender viewer, when added to a game, and on turn 1; the stored password
  opens it. On a scratch copy the CLI's order file carried the same password and the host took the orders.
- **Open.** Illwinter's lobby games (same protocol assumed, not seen); the timer in a timed game; turn files or
  order files large enough to be split over several `g` frames; `11`/`12`, `05`/`02`/`06`, the two constants in
  `19`; whether `01`/`19`/`05`/`15` are needed before `07` (the client always sends them, so `dom net` does).


## E58: a new game from the CLI on a local server; one serial on two installations is refused there too (2026-11-16)

- **Setup without the game client** (scratch server on port 6012, game `capnew`): `dom net pretender` uploaded
  two pretender files (the status showed both slots; a second upload for a taken slot is `SLOT_TAKEN`), message
  `36` started the game (the timer ran 15 s, then the progress texts, then turn 1). `36` is sent by hand so far.
- **One serial, one folder.** Both nations written in one game folder with serial 100000: the CLI gives the
  second file the first one's compnbr (`shared_compnbr`, even against `--compnbr`). Two turns hosted, both
  nations' orders carried out.
- **One serial, two folders, two compnbrs** (Ulm 4444, Machaka 5555): the server took both uploads and showed
  both as ended; after hosting Ulm's order was carried out, Machaka's was not, and Machaka got the proclamation
  "CD key violation. Your CD key (100036-...) has been used on multiple installations (Machaka and Ulm). Your
  orders have not been executed." The rule of E19/E30 holds on a server, and nothing at upload time says so.
- **Consequence.** Seats written from separate folders on one installation (a human in the game client and an
  agent with its own save folder) need different serials or the same compnbr. A local server takes a foreign
  serial (E57); Illwinter's is not measured.

## E59: the registration number is checked; file serials are free; `domplay remote` live (2026-11-16)

- **Found by the first live `domplay remote` run** (two scripted seats, own save folder, server of E58): the
  upload connection was closed by the server. The client had registered (`19`) with the order file's header
  serial, a per-nation one the CLI makes for a local-looking game (100060, 100076).
- **The server validates the number in `19`.** 100000 (this installation) passes; of 1700 other numbers tried
  about 1 in 15 passed (555555 of E57 was one by luck), the rest got the connection closed at once. It behaves
  like a key with a check value. The rule was not worked out and will not be: the client sends the
  installation's own number or no registration at all.
- **`07` and `09` work without `01`/`19`/`05`/`15`.** Turn download and order upload were both served on a
  connection that had only said hello. `dom net` and the agent's transport now register only when the
  installation's serial is known (`--serial`, `$DOM6_SERIAL`, `newlords`), never with a file's header serial.
- **The header serial of an order file is not checked at upload or at hosting.** Files with serials 100060 and
  100076 (and different compnbrs) were hosted with no violation; so were 100000 twice with one compnbr (E58).
  Only one serial with two compnbrs is refused (E58). So a human in the game client and an agent in its own
  folder do not clash as long as the agent's files carry another serial, which is the default for a game that
  looks local. A game with `srvgame_` in its name takes the installation's serial instead: there the agent
  needs `DOM6_SERIAL` set to another number (not measured on Illwinter's servers).
- **The violation alert works**: on fetching turn 4 the service alerted on Machaka's "CD key violation"
  proclamation left from E58.


## E60: a timed server game, a server restart, a model seat through `domplay remote` (2026-11-16)

- **The status timer is the host deadline.** Game `captime` started with `--minutes 3 --noquickhost`: the timer
  read 180000 ms on turn 1 and counted down; the server hosted when it ran out although both nations had ended.
  The agent's `time_to_host` is therefore real on a timed game.
- **Server killed and restarted.** While the service waited: six "cannot connect" passes, no crash, nothing
  replayed. The restarted server still showed both nations' orders as ended, started the timer again from the
  full interval, hosted, and the service played turn 2.
- **A model seat.** Ulm on `claude-code` (Sonnet, low effort, 25 calls allowed), Machaka scripted, quickhost
  server: turns 11 to 18 fetched, played with real orders (transfers, moves, squad orders), uploaded and
  acknowledged, about 17 s and 0.06 USD a turn.
- **The lock.** A service killed from outside leaves `remote.lock`; the next start refuses for three hours
  unless `--break-lock` is given.


## E64: a province out of sight has a blanked record (2026-11-16, srvtest)

From the turn files of `srvtest` (MA Asphodel against a human MA Ulm; fixtures `tests/fixtures/games/srvtest_t0NN`)
and Ulm's own final file. No host run.

- **The record is emptied, not kept.** A land whose `terrain_cur` has bit 32 clear (seen or sensed once, E42, E54)
  and which no unit or neighbour of ours sees this turn has owner, fortowner, buildings, defense, poptype,
  population, resources, unrest, all scales, dominion, wall_integrity and supply_usage at zero. Name, sites, search
  levels, the terrain, `event_log`, `throne_level` and `unk_f0` (the claiming nation) are kept.
- **Evidence.** T33 province 9 Mark: our file has owner 0, population 0, defense 0; Ulm's file of the same game has
  it as Ulm's, population 1700, PD 51, and the T33 ritual battle there met Ulm's pretender, 47 troops and 177 PD
  units. The same split (poptype non-zero / everything zero) holds in asph1_t050 (28 lands), ai40_t040 (20) and
  cc35_t028 (11); no seen land is in between.
- **What it cost.** The CLI printed such provinces as "Independents, population 0, PD 0, seen: true". The seat
  took 9 for an abandoned throne and marched its last claimers at it for three turns.
- **CLI.** `provinces()` gives `visible` (seen, and not blanked or one of our units stands there). Out of sight the
  owner is `{id: None}`, the numbers are `None`, and `last_known_owner` is the newest "was conquered by X" entry
  of the event log. `show province`, `show provinces`, `show thrones`, the brief's Thrones and Frontier blocks say
  "not visible now"; a river or pass verdict that rests on such a province says its temperature is taken as neutral.
- **Open.** Whether an own unit sneaking in a province always un-blanks it (assumed); provinces that are truly
  independent with a zero poptype would read as out of sight (none in the fixtures).

## E65: who a province defence number puts in the field (2026-11-16, srvtest)

- **The rule** (modding manual `#defcom1` ... `#defmult2b` and the poptype commands; details from the battles):
  every province with PD has the nation's defence commander. With a fort (the capital included): national
  `defunit1/1b/1c` at mult/10 per point, from PD 20 `defunit2/2b` at mult/10 per point above 19 and `defcom2`.
  Without a fort: the population type's units at mult/10 per point; from PD 20 the population's commander and the
  national `defunit1/1b/1c` at mult/10 per point above 19. Counts round down.
- **Nation attributes** (inspector: unknown; matched by unit names on Arcoscephale, Atlantis, Fomoria, Ulm and now
  Asphodel): 74 defcom1, 75 defcom2, 76/77 defunit1/1b, 78/79 defunit2/2b, 80-83 defmult1/1b/2/2b, 84/85
  defunit1c/defmult1c (Asphodel: Harpy x10). Populations: the `pd` string of `poptype_recruits.json`.
- **Evidence**, PD number -> defenders in the battle report, all exact: Asphodel capital 40 -> 153, Holoma 25 -> 77,
  Spire Woods (Bramble Fort) 6 -> 19, Miscya 10 -> 26; Ulm capital 25 -> 45, Duvan (Fortress) 29 -> 55, Golan Fens
  (Fortress) 15 -> 23, Holoma 20 -> 49, Mark 51 -> 177, Miscya 30 -> 93, Bluecoast 1 -> 3.
- **CLI.** `constraints/knowledge/pd.py`; `show province` has `defence_lineup`; the brief's Frontier prints
  "PD 20 (~49 defenders)". The defenders at a storm (wall units, attributes 90-94) are not modelled.

## E66: siege arithmetic (2026-11-16, host logs of ai40 and srvtest turn files)

- **Walls lose `ss - ds` a month.** ai40 province 11: `fortsiege: ss 156, ds 95` and walls 1000 -> 939; then
  155/99 -> 883, 154/102 -> 831, 191/98 -> 738. `fds` is the fort's own share of `ds`.
- **Scale.** The manual gives reduction = strength squared and repair = strength squared / 2 (flyers double; for
  repair mindless 1/8, animals and undisciplined half) without a scale. One hundredth fits E44 (ten Jotun Hirdmen
  and three commanders: ds - fds = 26). A rider's mount has to count as a unit of its own for the two srvtest
  sieges to reach the walls they took: T26 at 10 (Bramble Fort, walls 300 gone in a month against about 530 mostly
  mindless defenders: estimate 597 against 148-190) and T32 at 1 (112 besiegers, 56 of them Black Knights, took
  221 in a month: estimate 310 against 11). Both are lower bounds, not equalities: hypothesis.
- **CLI.** `constraints/knowledge/siege.py`; the brief's Attention has "walls against the rival army next to them"
  for an own fort with a scouted rival army in or next to its province, when the estimate is six months or less.

## E67: bless effects that raise leadership (2026-11-16, srvtest)

- `bless.tsv` attributes 160, 158, 159 are +leadership for troops, magic beings and undead (Inspirational Presence
  160=50, Arcane Command 158=25, Undead Command 159=50, Reanimators 159=5), per pick, passive, for sacred commanders.
  Asphodel's 3x Undead Command: a Black Dryad (undead leadership 100) led as many manikins as 250 allows through
  the game (design note and play agree; no single-turn measurement at the limit).
- **CLI.** `commander_info.bless_leadership`, applied in `leadership()` for sacred commanders of the own nation.

## Notes from srvtest that changed nothing in the code (2026-11-16)

- **Shape and paths (E52 stays open).** The dragon-shaped pretender (stored N5 D5) searched its capital and left
  `searched` at D4 N4 (T2), which fits "-2 all, +1 D/N in dragon shape". But after it died and came back with
  stored N4 it cast Call of the Wild (N4) in dragon shape on T33, which would need N4 after the adjustment. So the
  boosts are not simply applied to ritual paths; the CLI keeps showing the stored paths.
- **A march that ends at a stop leaves no trace in the order.** 18 commanders sneaking 10 -> 1 stood on plain
  defend (parameter 0, param2 0) in 12 on T28 after 13 changed owner; param2 on a defend order holds leftovers of
  other orders (a ritual's gems), not the lost destination. The agent's harness now reports it from its own ledger.
- **Holy limit.** Turn 1, capital dominion 1: a sacred commander and two sacred units queued, all three arrived. The
  rule (limit = the capital's dominion, a warning) is unchanged; whether commanders count, and whether the limit is
  the god's dominion strength, needs a host measurement.
- **Sneaking out of an own besieged fort** worked for 19 commanders on T27 (E55 had it from the user only).

## E68: Illwinter's lobby server: protocol, `dom net --lobby`, a live turn (2026-11-17)

- **One port for every lobby game.** The client holds a single connection to `ulm.illwinter.com:20997` from the
  game list to the end of a turn; there is no port per game. `--ipadr` / `--port` do not redirect it, so the
  capture was made with `pktmon` (administrator) and rebuilt into streams: `corpus/net/lobby2`, `lobby3`
  (git-ignored; the lobby password of the test game is readable in them). Test game `agent007`, MA, Asphodel and
  Ulm, lobby password set.
- **Frames** are a game server's (E57), keepalive byte every 10 s. **Messages** are the lobby's own, listed in
  `src/dom_adapter/net/lobby.py`: `00` hello (carries the installation's serial ^ 0x64) -> `01` game list (1175
  games: id, name, description); `04` game id + lobby password -> `05`, then `13`, `23`, `07`; `06` -> `07`
  status; `1c` -> `1d` map files; `0d` name -> the file in `g` chunks of 2 500 000 bytes; `1a` nation + password
  -> `1b` the .trn; `34` -> `35` the order file the server holds; `44` nation played; `20` order file -> `21 01`.
- **The lobby password is sent on every connection** (`04`), not only when the game is set up.
- **Status `07`.** State 2 running, 3 hosting (a short message); timer in ms (9000 once every turn was ended);
  turn; turn key (equal to the header turnkey, as on a game server); per nation: slot, the turn of the order
  file held (-1 none), its check value, flags (1 unfinished, 2 a client plays it now). Ended = the file is this
  turn's and flag 1 is clear. Every status in both captures parses to what was done at that moment.
- **Files.** Turn files carry serial 103 and `srvgame_agent007`; the client's order files carry the
  installation's serial and a compnbr that differs from one client start to the next (1442, 8914).
- **Live with the CLI and the agent service** (same game): `dom net status --lobby agent007`, `fetch` (the
  turn-2 file byte-identical to the client's), `maps` (the .map files identical); `domplay remote` with a
  scripted seat downloaded turn 2 and the maps, wrote orders and uploaded them; the lobby's status showed
  Asphodel as ended.
- **CD-key check on the lobby host** (turn 2 -> 3). Asphodel's order file came from the agent's folder (serial
  100000, compnbr 19884, uploaded first), Ulm's from the game client on the same installation (same serial,
  another compnbr, uploaded later). The host ran Asphodel's orders and dropped Ulm's: Ulm's turn 3 opens with the
  proclamation "CD key violation Your CD key (100036-...) has been used on multiple installations (Ulm and
  Asphodel). Your orders have not been executed."; Asphodel's turn has no message. As on a local server (E58):
  one serial with two compnbrs in a game costs the later nation its turn, and the upload gives no sign.
- **Two agent seats in one lobby game pass.** Both nations as seats of one `domplay remote` service (one game
  folder, so the CLI gives both order files one compnbr: 17489 with serial 100000): turns 3, 4 and 5 hosted,
  and turns 4, 5 and 6 carry no violation message for either nation.
- **The game client and an agent seat in one lobby game pass when the seat copies the client's compnbr.** The
  agent's `follow_nation`: the seat waits for Ulm's ended turn, downloads Ulm's order file with `34` (compnbr 393
  that client start) into its folder, and the CLI writes Asphodel's file with 393. Turn 6 hosted; turn 7 has no
  violation message for either nation.
- **Open.** A refused
  nation password (taken to be a 0 in the answer), a game before its start, a timed game's timer, pretender
  upload (`dom net pretender` refuses a lobby game).


## E69: game 6.39 (file tag 640): same layout, rivals' details withheld (2026-11-28, plan 19)

Steam updated the install to 6.39 on 2026-11-27 (buildid 26978442; the exe says "version 6.39"; no 6.37 exe copy
is left). Players' notes on 6.38 listed what a player's turn file no longer carries. Probe: `tools/oracle/exp_v639.py`
hosted copies of 6.37 games with 6.39 (ea_diff_game t23_08_live_all, ulm60 t76; srvtest is a finished game) and made a
fresh game (`--newgame`, MA Ind + Pythium, 3 turns). Fixtures: `tests/fixtures/games/v639_*`, `tests/test_v639.py`.

- **Header.** Files written by 6.39 carry version 640 (6.37: 638). Tag 639 (6.38) not seen. The 6.39 host reads
  638 `.2h` files, and our 640 `.2h` (copying the tag from the `.trn`) pass `--verify` and host.
- **Layout unchanged.** Every `.trn`, `.2h` and `ftherlnd` of tag 640 parses through every stage (the `.trn` ends
  with statistics, battles), round-trips byte-exact, no `TURN_FILE_PARTLY_READ`; per-stage sizes match the 6.37 file
  of the same game except the battles stage (one 6.39 run had a battle). No version branch is needed in the parsers.
  `fileformat/versions.py` names the checked tags (638, 640); `load_game` warns `UNCHECKED_FILE_VERSION` for others.
- **Values withheld** (ulm60, 6.37 t76 against 6.39 t77, nation 60):
  - statistics: one row per nation and turn as before, but other nations' rows are all 0 (191 non-zero rows -> 0);
  - land `search_levels`: other nations' entries left out (234 -> 0; own 88 -> 88);
  - land `site_knowledge`: other nations' entries left out (115 -> 0; own 51 -> 51);
  - land `event_log` of a province out of sight (blanked record, E64): empty (11 of 48 -> 0 of 47).
  The CLI never showed rivals' rows, searches or sites (E24, E25), so only `last_known_owner` lost its source;
  `show brief --prev` now fills it from the previous turn's file (the owner when last seen).
- **Fort walls: no change found.** The notes said a fort you do not hold shows a full fort's walls. Measured on
  ea_diff_game, province 12 (Arcoscephale holds the province, Muspelheim the fort, Giant Palisades max 200): during
  the siege both files read walls 0 (host log `fortdef 0`); with every Arcoscephale unit gone, Muspelheim retook the
  province and both files read 30 the next month (log: repair from 0), then 200. ulm60: our besieged castles read
  the falling host value (log fortdef 795 -> file 740 next month). So a besieger and a neighbour see the real walls;
  `STORM_WALLS_UP` and the brief's siege lines stand. A full siege on 6.39 (ea t28, eight commanders into 12): host 200 -> 64 -> 0, Arcoscephale's file 64 then 0, the brief said walls 64/200, then walls down and storm. `show brief --prev` now adds the month's change and the months left at that rate. Not measured: a third nation's damaged fort seen from afar.
- **Host log.** Every pattern `oracle/game_exe.py` parses is still in the exe and most appeared in the 6.39 logs
  (`invalid host_order`, Stale Turn, too old, unexplainable increase of wealth, createfileheader, playturn, eventlog,
  `illegal com|unit`, `failed reading 2h`, `fortsiege`, `Income for`, `initbattle`). Gone: `godchassiscost` (E47
  tool only) and the battle strike/damage lines (`damage %d on`, hitloc, blastsqr, Trying to strike), which nothing
  here used.
- **E13 correction.** E13's one rejection (`invalid host_order 1 (lnr 40, myland 1, myfort 1 ...)`) was read as a
  move out of a besieged fort; 40 was not besieged (Ind held province and fort): it was a plain move three provinces
  away (E40). Since E40 the CLI routes it, so the test pins the move `direct`; 6.39 still rejects it the same way.
- **Recruits.** The notes said 6.38 checks recruitment more strictly. One of every unit `show recruitable` calls ok,
  in every own province (Arcoscephale 94, Muspelheim 88, Ulm 183 queue entries): no `illegal` line on 6.39, the
  units arrived or wait for resources/commander points.
- **--newgame** now enables the mods ticked in the game's menu (Hellenika gave "no players"); `dom game new`
  passes `--nomods` unless a mod is named. 6.37 pretender files are accepted.
- **Nothing else found** by a field-by-field comparison (`tools/fieldstats_diff.py`: per field path the count, share non-zero and distinct values; ulm60 t76/6.37 against t77 and t79/6.39, ea_diff_game t24/6.37 against t28/6.39, both nations; and rivals' units, commanders, kingdoms and designs alone). What moved besides the four items above was game state: battles, queues, scales, expired mercenary contracts (Quickspears 3 -> 2 -> 0 months, still shown with its hirer on 6.39), armies walking in or out of sight. A rival pretender standing out of sight is still listed on 6.39. Not covered: what an ally's file shows (the notes say allies keep each other's searches and sites), and a hired mercenary army standing out of sight on 6.39.
- **Static data.** The exe's bless table is unchanged. Unit, spell and item tables come from dom6inspector, whose
  newest data is still "Update to 6.37" (2026-09-18): balance changes of 6.38/6.39 are not in them.

## E70: full walls per fort type (2026-11-28)

The fort table gave every ladder the standard tier's walls (palisades 200, fortress 500, castle 1000, citadel 1500),
so a Giant Fortress read "walls 1000/500". `tools/scan_fort_walls.py` collected the walls of every fort that is not
besieged (province owner = fort owner, visible, not under construction) in all vanilla turn files on disk
(fixtures, corpus, the save folders, dom_agent's runs). Each type reads one value at rest (counts in brackets):

| family | rungs and walls |
|---|---|
| standard | Palisades 200 (1082), Fortress 500 (993), Castle 1000 (4132), Citadel 1500 (1271), Grand Citadel 2000 (2) |
| giant | Giant Palisades 200 (72), Giant Fortress **1000** (173), Giant Castle not seen, Giant Citadel **2000** (2) |
| city | City Palisades 200 (18), Walled City **400** (189), Fortified City **600** (249), Great Walled City **1000** (178) |
| primitive | Fortified village 200 (4), Wooden Fort **300** (6) |
| underwater | Fortress 500 (26), Castle 1000 (270) |
| one-off | Rock Walls 200, Bramble Fort 300, Castle of Bronze and Crystal 1500, Citadel of Power 1500, Wizard's Tower 2000, Crystal Citadel 2000 |

Lower readings are walls still being repaired after a siege; higher ones (Palisades 2200, Wooden Fort 2300 in the
2024 save `dom6ea_`, an underwater castle at 1100 in ulm60) are wall enchantments. `forts.json` `type_wall` holds the
measured values and `forts.wall_max()` reads them before the tier; Giant Castle 1500 is a guess (`type_wall_guess`),
Ice forts keep the tier values (not seen). The other tier attributes (admin, supply, recruitment, commander points) of
the non-standard ladders are still the standard rung's: not measured.

## E71: mods on the host: workshop mods headless, new spell numbers, a Hellenika game (2026-11-28, plan 20)

Source: private install copy in the session scratchpad (6.39), throwaway games `e71*` in a scratch save folder;
Hellenika v3.00f (workshop 3845043202, `Hellenika_v3_00.dm`) and a one-spell test mod in a private mods folder.

- **Workshop mods load headless.** `--nosteam --enablemod 3845043202/Hellenika_v3_00.dm --newgame` finds the mod in
  the Steam workshop folder by itself (log: `findmodsinfolder ...\workshop\content\2511500\3845043202`), and a
  hosted game loads it again from the turn file's record. `DOM6_MODS=<folder>` moves the user mods folder (the log's
  `modpath=`), so a test mod never has to go into the player's own folder.
- **The turn file's mod record**: name, folder (= workshop id), major.minor (= `#version` 3.00), unk1 = the game's
  own checksum of the file (log `UpdateGameInfoModCrc`; not CRC32, not a byte sum), unk2 1. The CLI keys its data
  sets by the file's sha256 instead.
- **A spell made by `#newspell` gets id 1500, the next one 1501, in load order.** Test mod with one ritual: cast
  order 9 with 1500 -> "Labspell: Probus casts Probe Summoning"; 1474 (the first free id), 1475, 1476, 1480, 1999,
  2000-2002, 1300, 1400 -> `invalid host_order 9`. Not the modding manual's "2000+". On Hellenika: the 362nd
  `#newspell` (the S1 "Tribute to the League") is 1861 = 1500 + 361, cast by the host. Control on the same game:
  vanilla Astral Projection (643) cast. The game's parser also takes a `#word` inside a quoted string as a command
  (a `#description` text that said "#newspell" broke loading with "You must end modding the spell before using a
  #new... command").
- **Hellenika game with a human seat**: a tool-built EA Arcoscephale pretender (vanilla Arch Mage 244, which
  Hellenika keeps) loads ("Load user created god ... mnr 244, owner 5"); the seat's files are
  `early_arcoscephale.2h/.trn` as in vanilla. Game creation with 4 nations on `--randmap 15`: 260 s; a month on
  turn 1: about 15 s. An all-AI game ends at once ("Game Over!"). AI gods are designed by the game as usual
  (`randgod ... 600`).
- **A mod nation's files are `modnat_<id>`**: `dom game new --mod Hellenika_v3_00.dm` with a tool-built pretender
  for Nabatem (225, a nation Hellenika makes with `#selectnation` of an unused id; Queen of Queens 11473) logged
  "Load user created god ... mnr 11473 ... owner 225" and wrote `modnat_225.trn`.
- **Recruit prices from the compiled data, against the host** (cheat detection on, a fresh game, one commander and
  one troop per copy, 22 units of reworked EA Arcoscephale incl. the new Wind Riders 11550-11552): no cheat line for
  10 pairs; one line of 25 gold when Oreiad (555) and Wind Rider 1074 (70) were queued together, none for either
  alone: not a price error, not explained (Oreiad needs 4 commander points, the capital makes 2).
- **Probe pitfall**: `dom init` without `--keep-serial` on a game made from a tool-built pretender gets "Your CD key
  ... has been used on multiple installations": all orders dropped, the turn plays as if nothing was ordered.
- Not yet measured: ids of an unnumbered `#newsite`, host time later in a game.

## E72: Karanaac and Makedon on the host; what the CLI needed for an immobile nation (2026-11-28, plan 20)

Source: probe game `e72` (Hellenika, EA, Karanaac 226 and Makedon 181 as human seats from tool-built pretenders, AI
Knoss, Subartu, Nephelococcygia, U), private install copy, `dom game new --mod`.

- **An immobile commander cannot be ordered to move**: Donnabhan the Wise Figure (immobile) on order 1 to a
  neighbour: "invalid host_order 1", stayed home. New rule IMMOBILE (error, confirmed), also for vanilla's
  immobile pretenders (Monolith, Monument ...). The brief no longer counts immobile commanders as able to enter a
  sea next door (20 vanilla golden briefs changed only in that line).
- **Geodetic Pathways (Hellenika 2974, S1, range 2) teleports its caster**: "Labspell: Menhirius casts Geodetic
  Pathways"; the pretender arrived alone in an independent province and died in the battle.
- **Mod spell conditions are now in the compiled spell attributes** (#provrange 700, #onlygeo* 701-704,
  #onlyatsite 711, #onlycoastsrc 713, #onlymnr 731, #onlyowndst 738 ...), so `show castable` gives Geodetic
  Pathways range 2 (was 6) and drops a site-only ritual. New rule RITUAL_WRONG_CASTER for #onlymnr (hypothesis).
- **#addupkeep** (Hellenika's stones: -gcost) is used in the upkeep estimate (Karanaac 84 -> 10).
  **#fixedresearch** counts for a commander without magic (Cairn 20; 7 vanilla units have it too).
- **#ownsmonrec / #monpresentrec** (a unit or monster tag that must be owned / present): warning
  RECRUIT_NEEDS_UNIT; Makedonian Nobles need a hero-cult champion (tag 11116, which includes the Divine Strategos
  pretender). The host's reaction is not measured.
- "<Nation> Pretender Information" god-list entries are the mod's notes, not bodies: `pretender options` says so.

## E73: commander points, research without magic, resources, site commanders, new-monster defaults (2026-11-29, plan 21)

Sources: the hellenika run (Makedon and Karanaac LLM seats, turns 1-7, `dom_agent/runs/hellenika`); host probes on a
copy of hellenika at turn 7 (`tools/oracle/exp_e73_hellenika.py`, 3 months) and on a copy of ea_diff_game at turn 25
(`tools/oracle/exp_e73_vanilla.py`, 4 months), private install copy (6.39); the user's game-screen readings of two
Hellenika units. Raw results in `tests/fixtures/oracle/raw/e73_*.json`.

- **Commander points.** A mod's `#rpcost` is the commander's point cost: Hellenika's Sage of the Wilds and Lord of
  Heroes cost 4 and the Elder Stone 3 (the CLI had used the mage default 2, so every estimate was a month short).
  With the right costs one rule fits all ten arrivals of the run and both probes: each month the province's points
  plus the carried ones go to the queue in order, several commanders a month when they are covered (Captain and
  Scout together, Scout and Engineer together); **of the commanders queued this turn only the first can arrive this
  month** (Arcoscephale's capital, 2 stored + 3 a month: Philosopher arrived, Scout and Engineer waited a month;
  Makedon's: Seer arrived, Captain and Scout waited); points carry over only from a month in which nobody arrived
  (the land's `waiting` flag: 1 stored with `waiting` off was not spent). `constraints/rules/recruit.py
  simulate_commanders`.
- **Site commanders.** A unit a site recruits with `#com` is a commander: Hellenika's Boar Lord (11813, Armaerix
  Oppidum) written to the troop queue was dropped twice without a message (gold refunded); in the commander queue
  it arrived the next month. The data-only check now knows site commanders (vanilla: Knight Commander and 41 more;
  vanilla recruit lists already used the E33 measurements).
- **Research without magic is accepted.** Karanaac's Cairn (Fixed Research 20, Divinely Inspired, magicstudy 2) on the
  research order in its Magic-2 capital: 28 a month, three months; the Dolmen (Fixed 7): 11; Cairn and Wise Figure
  together 46 = 28 + 18. A vanilla Philosopher (Fixed 10, Sloth Research) in Arcoscephale's capital at Productivity 2,
  Magic 2: 8 a month, four months, no rejection. Fitted (refit after hellenika_test, E74): fixed researchers give
  fixed + (1 + magicstudy) x Magic scale + the Inspiring Researcher bonus of the province (the Wise Figure, Inspiring
  2, stood on defend in the capital); philosophers fixed + 1 per Sloth step, nothing from Magic; a mage with
  magicstudy N gets 2 x N more per Magic step (Wise Figure, Hellenika T1-T5: 18 every turn). An Inspiring Researcher
  (`#inspiringres`) adds its value to every other mage in its province (manual; Karanaac T2-T5 exact with it).
- **A unit's own magic boost counts** (Athenaia, Titan of War and Wisdom, `#magicboost 53 1`, A3 E3 S3 in the file):
  she searched sites at A4 E4 S4 and researched 30, not 24.
- **Resources.** 10 Marverni Noble Warriors (17 resources each) queued in Karanaac's capital (116 resources shown,
  Palisades): 9 arrived, the tenth stayed queued and came the next month; nothing refunded. The month's budget is
  more than the province's own figure (153 used of 116 shown: the fort draws on its neighbours), not fitted.
  Warning RECRUIT_RESOURCES (hypothesis) when the queue needs more than 1.5 x the province's resources.
- **New monsters start from the game's defaults** (the user's game screen: Kaeonian Warsmith 12118 and Makedonian
  Hoplite 12000, which set no stats but mr, morale and encumbrance): hp, strength, attack, defence, precision 10,
  size 3, magic resistance 10, combat speed 11 with their armour. Dom6 leadership grades are 10/50/100/150/200
  (modding manual); `#command N` adds N (Makedonian Captain 75). A `#newweapon` is a damage weapon that adds
  strength and is non-magical until `#nostr` / `#magic`.
- **Vanilla output changed on purpose** (golden check, 103 of 4230 cases, each reviewed): queued commanders'
  `months` (the rule above); `RECRUIT_COMMANDER_POINTS` / `RECRUIT_RESOURCES` notes in `show recruitable`; units with
  a magic boost (dragon and Carrion Dragon shapes, the T'ien Ch'i and Asphodel pretenders of the fixtures):
  `magic_boosted`, castable paths, research points, the brief's `unit_boost` and site-search lines, and so the order
  of `show summons --all`; 18 `static spell` summons (effects 21, 37, 38, 43, 50, 119, 137) now name the unit instead
  of printing its id as damage; national items marked in `static items`; site commanders priced as commanders, so
  the brief's upkeep moved by 2-7 gold in Ulm and R'lyeh fixtures. Philosophers, Monks and Divine Insight units may
  research (`RESEARCH_NON_MAGE`) instead of `RESEARCH_NEEDS_MAGE`.

## E74: hellenika_test findings: mount link, research refit, routs, resources, upkeep, visibility (2026-11-29, plan 21)

From the 15-turn `hellenika_test` run (two Opus seats, four AIs) and the vanilla run archives; no new host probe.

- **Unit record +81 is the mount link**: -1 a unit on its own, -2 a rider, else the unit number of the rider this
  record is the mount or co-rider of. 474 turn files: 8223 linked records, every one pointing at a -2 record. Telling
  mounts by type hid every Kaeonian Peltast (the Warchief's chariot has Peltast co-riders) and, in vanilla, Tien Ch'i's
  60 free Gryphons and Pyrene's Black Goats; riders of types the data does not know were counted with their mounts.
- **Research.** Fixed researchers give fixed + (1 + magicstudy) x Magic scale + the province's Inspiring Researcher
  bonus (fits E73 and hellenika_test t008-t015 after the Wise Figure died: Cairn 26). Carried path boosters count: a
  pretender with a Coin of Meteoritic Iron (+1 astral, 13 levels) researched 35 = 5 + 2 x 14 + 2 every turn from t007.
  On the vanilla archives (cc35, ulm60, asph1, foxgame) 65 of 69 turns where items change the estimate get closer.
  Karanaac's and Makedon's estimates are now exact on every turn without a research event.
- **Units "left behind" by a transfer and a move** (6 units in 4 transfers): every receiver fought at its destination
  that month; the units routed and stood unled where they fled. Not a dropped order. dom_agent's report says so.
- **Resources.** The turn file's province figure is not reduced by unrest (Lama read 80 at unrest 0, 20 and 13).
  Lama (80, no fort, unrest 36-13) recruited one Heavy Cavalry (16) a month: 80 / 2 / 1.36 = 29 (manual: no fort,
  half; unrest divides). Karanaac's capital (Palisades, the Armaerix Oppidum +80) took 168-184 of 116 shown (E73,
  the Boar Lord's 15 counted) and 187-189 of 120 shown: the 1.5x rule fits, the site's flat +80 does not. The
  manual's third budget, recruitment points from population (+50% Palisades, +10% per Order step), may bind too; unit
  costs are calculated by the game and not modelled. `RECRUIT_RESOURCES` uses 1.5x with a fort, half without one,
  both divided by 1 + unrest/100.
- **Dead commanders.** A commander killed this month keeps its province with hp below 0 (hellenika_test: -984, -992;
  srvtest_t033 -1). hp 0 on the map is a foreign commander whose hp is not shown (189 in t23_08_live_all). Such
  records are `dead`, leave the upkeep and are no longer counted as seen.
- **Upkeep.** Hired mercenaries are paid by their contract, not upkeep: leaving out the boss and its squads takes
  ulm60 from 35 to 41 of 75 seat-turns within 50 gold (cc20, cc35, ai40 unchanged) and Makedon's T13-T14 from 50/39 too
  high to 16/5. Open: Makedon's dead pretender (hp 0, off the map) was not charged (T5-T11 exact without it), while
  cc20 and cc35 fit better with their dead pretenders counted; the records stay counted.
- **buffs_1 bits 2^29 and 2^30** are named Communion Master / Slave in the data; the spells that set them are Proud
  Steed, Immaculate Mounts, Army of Immaculate Mounts (2^29) and Invisibility, Infernal Invisibility (2^30). The
  communion spells use buffs_2 (2^57, 2^58). Renamed in `report/spells.py`; Proud Steed was a "path boost".
- **What a player sees of others.** A province out of sight has a blanked record (E64) but its units and commanders
  stay in the turn file: Makedon's file held 31 Subartu units and Knoss's commanders in its capital, all out of
  sight, and every pretender with paths and location. Foreign units and commanders are now shown only alive and in a
  province in sight; rival pretenders never as commanders; a rival god shows name and title only (user 2026-11-29).
  A rival's capital is given once its province has been seen (the E42 bit); before that `capital_guess`, the
  province with the nation's name (283 of 283 capitals in the fixtures carry it, each name unique on its map).
- **Mod data used now:** `#noreqtemple` / `#noreqlab` (the recruit policy rules), `#notfornation` (research,
  summon and spell lists), `#nationrebate` (BaseI nationrebate1/2: 20% off forging), `#fortcost` and the terrain lab
  and temple costs; PD, start army and start terrain in `static nation` (a negative id = a `#montag` group).
- **Vanilla output changed on purpose** (golden check against the plan 21 first-pass outputs, 400 of 4230 cases):
  rival pretenders' state and scales in `show nations` / `summary` / `bless --all`; foreign units and commanders out
  of sight left out of the brief's frontier (`seen_elsewhere`, `next_door`), `show units --foreign`, `show commanders
  --all`; units of mount types standing on their own (Gryphons, Black Goats) shown, riders' unknown-type mounts no
  longer counted in Tien Ch'i and the godw fixtures; research estimates with path-booster items; `RECRUIT_RESOURCES`
  in fortless or unrestful provinces; upkeep without hired mercenaries (srvtest: 427 -> 310); `static spell` of 24
  buff and affliction spells (bit names instead of a damage number); Proud Steed's row in `show spells`.
- **hellenika_test2** (same setup, new map, 10 turns, 2026-11-29): 9 hostings, no rejected order, dropped recruit
  or cheat warning; 3 CLI errors in about 400 calls; about $21. The seats confirmed the second pass (Cairn research
  46 with the Wise Figure, the resource estimate ~186 a month against ~185 delivered, `--from any --squad` within one
  commander). Steam updated `Hellenika_v3_00.dm` on 2026-11-29 12:18: every `#newspell` from Hellenika's own block
  moved up by 4 (Geodetic Pathways 2974 -> 2978); the host and the CLI (data set keyed by the file's hash) agree, the
  seats' guides were rewritten. Fixed after it: `#gemprod <path> <n>` compiled as vanilla's "1S" (Athenaia read
  "Generates Gems 4"); random magic `levels_per_pick` from the data's `link` column (vanilla too: 34 entries with 2-6
  levels a pick, King of the Deep 2, read 1); `show summons` leadership as `static unit` gives it (base + paths);
  an immobile commander never `enters_sea`; `transfer --type` joins the receiver's squad of that type; `buildable`
  names the highest fort (`builds_up_to`; `max_tier` counts from 0); `orders apply` takes `merc` and a gems `n`;
  `static search --nation N` without words lists the nation's own entries; scout reports may leave out mages,
  commanders and single monsters (two seats attacked independents with two Wizards of High Magics and a War Minotaur
  the reports did not name).
- **Vanilla output after hellenika_test2** (golden check against the plan 21 first-pass outputs, 780 of 4230 cases):
  the 400 above, plus `builds_up_to` in `show buildable` (271), rivals' unseen capitals as `capital_guess` in
  `nations` / `summary` / the brief, random magic `levels_per_pick` and `linked` (`linked` now only for picks of 2+
  levels), and `show summons` leadership with the paths added (an undead summon with D1: 100 -> 150).

## E75: a mod update renumbers spells; the host rebuilds known spells (2026-11-29, plan 21)

- Steam updated `Hellenika_v3_00.dm` three times on 2026-11-28/29 (6,855,991 -> 6,860,731 -> 6,866,963 bytes); with
  the last one every Hellenika `#newspell` moved by 4. Turn and order files keep a nation's known spells as numbers,
  so a file made with the old version names the wrong spells under the new one (Karanaac "knew" Union for the Burden
  and Contact Hill Giant at turn 1).
- **Probe** (`tools/oracle/exp_e75_modupdate.py`, raw `tests/fixtures/oracle/raw/e75_modupdate.json`): the first
  Hellenika game's turn-1 state (made with the first version) hosted one month on a private install copy with the
  new file. No rejection, no cheat warning; both nations' known spells at turn 2 are the right ones in the new
  numbering (Geodetic Pathways 2978-2980, Dolmen Gate 2982 ...): the host rebuilds the list when it hosts.
- `tools/replay_game.py` starts a new game from a run's turn-1 snapshot (same map, starts, thrones, names) and, given
  the old version's compiled data set, renumbers the turn-1 lists by name; for `hellenika2` the result equals the
  host's rebuilt lists exactly.
- Hand-written guides went stale with the update: ids after a slash ("Geodetic Pathways 2978 (S1) / 2975 (E1)")
  were missed by the renumbering and fixed by hand after a seat reported them (hellenika2 T1).

## E76: a mercenary company dissolves when its leader retreats (2026-11-29, hellenika2)

- hellenika2 T4: Makedon's two hired companies (Burelk's City Guard, Urgek Beast Brother; hired T2, `months` 2 at
  T4) attacked 60 Zeburia alone and lost. Both leaders survived the battle (1/1 in the battle summary); only the
  Makedonian captain's retreat is in the messages. At T5 both leaders and their companies are gone from the
  commanders and from `show mercs`, with no "have left us" message (an expired contract keeps the company listed
  and says so, E30).
- **Rule (the user, from the game):** a mercenary leader who retreats from a battle, even alive, is dissolved with
  its company; losing any number of its troops otherwise does not end the contract. In docs/MANUAL.md (`order merc`).

## E77: unranged province rituals, flying mounts, the Holy limit, population in tens; hellenika2 fixes (2026-11-30)

- **Probe** (`tools/oracle/exp_e77_flying_korrigan.py`, private install copy, hellenika2 snapshots, each seat's
  pristine order file; raw `tests/fixtures/oracle/raw/e77_flying_korrigan.json`, `e77_korrigan_province.json`):
  - *Flying mount* (t014): Makedon's Lord of Heroes (Hellenika 12121, Wind Lord stats, mounted on a Pegasus 11131;
    the rider's record has no Flying, the mount's has) ordered 77 -> 61 over an unfrozen river (Cold 1 / Heat 0)
    stood in 61 the next month. The user: a flying mount makes flying cavalry. 13 vanilla riders of flying mounts
    (Pegasus Rider, Wind Rider, Wind Lord, Gryphon Rider, Dark Knight, Zhayedan, ...) have no Flying of their own.
    `CI.has_ability` (own or living mount's) now feeds the river/pass exemptions and the map-move flyer check.
  - *Gold of the Korrigan* (t017): Karanaac's Cromlech cast it four times in the game (T15-T18) with 1034-1660 gold
    after orders and no payout. The god (E3 S3 N3 G3) cast in the probe: no payout either. The host log showed why:
    `casting spell Gold of the Korrigan (2971) (a2=0, a3=0)`, `eff_reveal lnr 0`, and its follow-up Glamour Essence
    created no enchantment; Lift the Curse (ranged, a3=79) created `newench 595 ... lnr 79`. With a3=79 the probe
    paid out: gold -900, glamour +17, "The gold of the korrigans has been successfully blessed and buried".
    The CLI wrote 0 for every unranged ritual. The GUI writes 0 for summons (ind snaps `t21_10_ritual_notarget`,
    asph1, ai40, cc35: Summon Ogres, Reanimation, Clockwork Soldiers ...), so only rituals whose effect lands on a
    province get the caster's: `spells.acts_here` (effect 48 host-confirmed; 63 fort, 82 local enchantment, 84
    walls/domes taken the same way, hypothesis; vanilla has none of 48 unranged, 3 of 63, 22 of 82, 5 of 84; Hellenika
    334 of 48 (it drives many rituals through events), 3, 35, 14). `RITUAL_TARGET_IGNORED` says the caster's province is used.
- **Holy limit** (Makedon, T19-T21): 6 sacred arrived at the capital of 9 queued while two other forts brought 6 more
  the same month: the limit is per province. The user: it is the god's dominion strength (the temple screen, U at
  T22: 6 with 2 temples), usually the pretender's candles + 1 per 5 temples. The turn file has it as the high byte
  of the god's commander +152 (the pretender file's dominion, E45): U 6, Makedon 6, Karanaac 4; Ulm's Odin 4 at
  T1 and 3 at T76 with 5 temples, so the byte holds no temple bonus. `GameState.god_dominion()`; the capital's
  dominion stays the fallback when no god is on the map. `RECRUIT_HOLY_LIMIT` counts the recruiting province only.
- **Population**: the turn file keeps it in tens. The user: capitals show over 30,000 in the game; Karanaac's 372
  gold at T1 from one capital of 4034 fits the manual's income = population / 100 only as 40,340. The model now gives
  population x 10 (brief, provinces, province); the blood-hunt odds no longer multiply on their own.
- **CLI fixes from the seats' reports**: `orders apply` takes `"unled": true` and a `type` without squad as the
  subcommand does (Makedon T15, T19); `transfer --unled` takes units in a squad no commander of ours holds (the
  Farstrikers' captain left 24 Sacred Band Hoplites in his squad, T17); `setup --like` copies an unset battle order
  as its code (T19); MOVE_MULTI_TURN through foreign provinces hints the shortest way through own ones (T12); the
  brief marks stored commander points that do not carry over (T2) and has no "last turn" figures on turn 1 (T1:
  "income 0", "other -6" gems); `#fortera 0` is confirmed palisades only by the modding manual (Karanaac T1).
- Mercenary `count` is the company's listed size: Ship Wreckers listed 30, 25 came (Karanaac T20). In MANUAL.md.

## E78: a mod update between the orders and the host; the mod pinned (2026-11-30, hellenika2 T23)

- Steam updated `Hellenika_v3_00.dm` (6,866,963 -> 6,875,498 bytes) at 11:23, the minute the service hosted turn 23.
  The update inserts one spell at 2932 (Chant of the Necropolis): every spell from 2932 up moved by +1; units gained
  two entries at the end (12821-12822), items, sites and nations did not move.
- Karanaac's turn-23 rituals were written with the old ids; the host read them with the new ones and refused all three
  ("Trying to cast a non researched spell"): Telluric Convergence 2984 was read as Astral Convergence, End the Long
  Dream 2969 as The Stones Awaken, Gold of the Korrigan 2971 as Glamour Essence. The host also reported "an
  unexplainable increase of wealth (gold 0, gems 5)": the 5 nature gems of Glamour Essence it refunded were never set
  aside (Gold of the Korrigan costs none). Turn 24 (new ids) was clean: Gold of the Korrigan 2972 at 88 and at 79 cast
  and started Glamour Essence (E77's province fix confirmed on the real game).
- The CLI followed by itself: a compiled data set is keyed by the file's sha256, so the next `dom` call (also in the
  running service) used the new numbering. What does not follow: hand-written guides and the seats' own notes.
- **Mod pinned**: the file and its `Hellenika/` graphics copied to `%APPDATA%\Dominions6\mods\3845043202\` (the
  workshop item id as folder name), then unsubscribed. A copy of the game hosted 25 -> 26 with it; the host log shows
  `findmodsinfolder ...mods/3845043202`; `dom mods find` resolves there first.
- `tools/remap_mod_ids.py --old <dataset> --new <dataset> FILE... [--write]` rewrites spell/unit/item/site ids in a
  text by comparing two compiled data sets: the k-th entry of a name maps to the k-th entry of that name (a same-name
  run like Geodetic Pathways 2978-2980 moves as a whole), and a number is rewritten only when the old name stands just
  before it (`--force` for ids the text names differently). The two Hellenika guides: 43 ids moved.
- dom_agent: `domplay run` records the mods' sha256 when the seats start a turn (`runs/<game>/mods_seen.json`) and stops
  before hosting when a mod file changed since (`--accept-mod-change` hosts anyway); a change between turns is only
  logged.

## E79: game 6.40 (file tag 641): one new settings record (2026-12-01)

Steam updated the install to 6.40 on 2026-12-01 (exe 19:07 UTC; patch notes: thrones in F9, a uwheal crash,
domshape and cheat detection for mods). Probe: copies of hellenika2 (T34, Hellenika) and ulm60 (T76, vanilla) hosted
one turn each with 6.40 (`dom game host`), then the copies were deleted.

- **Header.** Files written by 6.40 carry version 641; the header layout is unchanged (the game name in it is the save
  folder's name, so a renamed copy moves the body; not a change).
- **Settings.** After the version string ("version 6.40") and before the sentinel 0x1501 there is a new list of i16
  values ended by a 0: hellenika2 1392 1391 1376 1363 1360 0, ulm60 1377 1399 1398 1396 1345 1338 1334 1333 0, the same
  in each game's .trn and ftherlnd. Meaning unknown (not read). Without it every 6.40 .trn and ftherlnd failed in the
  preamble and the rest of the file was kept as a blob.
- **The rest.** With the list read, every 6.40 .trn parses to the end (statistics, battles) and round-trips
  byte-exact. `tools/fieldstats_diff.py` 6.39 hellenika2 T34 against 6.40 T35: nothing but the list and game state
  (battles, enchantments). ulm60 6.37 T76 against 6.40 T77: only the 6.38 changes of E69.
- **Writing.** A .2h written by `dom write --init` on the 6.40 .trn (tag copied: 641; a recruit and a patrol) passed
  `--verify` and hosted: no rejection, no cheat warning, the orders took effect. The 6.40 host calls a .2h from the
  previous turn "too old" as before.
- Code: `fileformat/settings.py` reads the list for tag >= 641; `versions.CHECKED` has 641. Fixture
  `tests/fixtures/games/v640_ulm_t077`, `tests/test_v640.py`.

## E80: JSON script stance words; divinely inspired research needs own dominion (2026-12-01, hellenika2 T27-T33)

- **Script stance in JSON.** `order script ... --default ORDER --target T` stores `own_order` / `own_target`;
  `orders apply` passed `"default"` / `"target"` through untouched and the writer ignored them, without a word.
  Makedon's T32 script for Athenaia (`"default": "cast_spells"`) left her on "attack" in the T32 battle (she fought,
  hp 96 -> 88); Karanaac's T27 script for #252 lost its stance the same way. `_as_subcommand` now maps both words.
- **Divinely Inspired researchers.** The host rejected `research` by Karanaac's Cairn #217 (Fixed Research 20,
  `#divineins`) at 87 on T32 and T33 (`invalid host_order 4`); 87 was under Makedon's dominion (strength 1). Over
  hellenika2 T6-T33, Karanaac gave 269 research orders to divinely inspired commanders standing in its own dominion:
  none rejected; the two under another nation's dominion: both rejected. New rule `research.divine_researcher`:
  `RESEARCH_NO_DOMINION` (error, confirmed) when the province has none of our dominion; `RESEARCH_DIVINE_LIMIT`
  (warning, hypothesis: manual 8.8 and `#divineins`, not measured) when more of them would research there than our
  dominion strength. Not measured: own dominion with strength 0, and what the host does with the ones over the limit.

## E81: level 9 research goes spell by spell; the research cost table; the legendary list in the research block (2026-12-02, foxgame T83, ulm60 probe)

- **What the agents hit.** foxgame Marignon queued `evocation` at Evocation 8 (T82: 7429 points). T83's message:
  "Research in Evocation is completed. Evocation has been researched to level 8." The school stayed at 8, progress
  went to 0, no spell was learned; the cost was about 8000 (the CLI said 12800). With the game's default "Limited
  legendary spell research" (manual p. 16 and 80), level 9 of every school but Construction is researched one
  legendary spell at a time.
- **Executable (6.40).** The monthly research step (0x14015abb0) reads the queue's first entry: 0-7 is a school, 10
  or more a SPELL id whose school (spell record +0x24) gets the points (`epic research, spell '%s'` in the host log).
  When the school's progress reaches the cost and the school is at 8, the restriction flag (settings dword bit
  0x1000) is on and the school is not Construction, the cost is paid and the spell learned (0x1401b7bc0); for a
  school entry the "spell" is 0 and nothing is learned. Otherwise the level rises (capped at 9). Before that, the
  queue check (0x1401fa2b0) walks the queue with a running copy of the levels (each school entry +1) and removes a
  spell entry whose school is below 8 at that point (`illegalresgoal p.. '<spell>' ss<school> (lvl N)`). A known
  spell is not removed: the learn call finds it, the points are spent for nothing. An empty queue sends the points
  to the first school below 8 (all at 8+: a level 9 spell the game picks).
- **Cost table.** 0x1401b78c0 returns `table[min(difficulty, 4) + min(level + 1, 9)]` with the table at 0x14334d320:
  `0 20 25 50 100 200 400 700 1300 2400 4400 8100 14900 14900 14900`. At difficulty 2 (`settings.researchdiff`, 2
  in every game seen) levels 1-9 cost 50, 100, 200, 400, 700, 1300, 2400, 4400, 8100. E27's 50 x 2^level was right
  only to level 4.
- **Host probe** (`tools/oracle/exp_e81_legendary.py`, copy of ulm60 T76, results in
  `tests/fixtures/oracle/raw/e81_legendary.json`; each month the school's progress was written into the .2h 10 short
  of the cost, and the host took it, with no cheat line):
  1. queue `[748, 1076]`, evo 8: "Flames from the Sky has been researched. Next to be researched is Call Ancient
     Presence." 748 learned, Evocation stays 8, 1039 points overflow into Conjuration.
  2. `[1076, 750]`: Call Ancient Presence learned; the second legendary costs the same 8100.
  3. `[alteration]` at 8: "Alteration has been researched to level 8. Nothing next in research queue." 8100 spent,
     nothing learned; the overflow went to Enchantment (the first school below 8).
  4. `[1245]` (Lichcraft, Enchantment 6): `illegalresgoal p60 'Lichcraft' ss4 (lvl 6) c0`, the entry dropped.
  Overflows put the cost at 8100 for level 9 and 2400 for 6 -> 7 (enchantment, month 4).
- **GUI.** The user's 2024 GUI game `dom6ea_` (R'lyeh) has queue `[757]`: Stellar Strike picked in the game's research
  screen. So the GUI writes the spell id into the same queue slot.
- **Research block.** The 8 bytes after the queue are not a fixed trailer: `u8 2, u8 n, i16 list ended by -1, 4 x
  0xff`, the list = legendary spells researched, n = list length + 1 (`02 01 ff ff | ff ff ff ff` with none, `02 02
  ec 02 ff ff | ff ff ff ff` after 748, `02 03 ec 02 34 04 ff ff | ...` after 1076). The fixed read misaligned the
  turn file after it (everything from the mercenaries on went unparsed) and the .2h built from it: the host stopped with `get_kingdom: bad knr`
  on the next month. Any game would have broken the month after its first legendary spell. Open: spell 1474 (not in the
  6.37 inspector data) appeared in ulm60 the month Flames from the Sky was learned, and in foxgame Marignon at T84
  with no legendary spell learned.
- **CLI.** `model/research.py` (cost table, queue walk); `research_queue` takes spell ids and names; rule codes
  `RESEARCH_LEVEL9_SCHOOL`, `RESEARCH_SPELL_TOO_EARLY`, `RESEARCH_NOT_LEGENDARY`, `RESEARCH_SPELL_KNOWN` (hypothesis:
  from the exe only), `RESEARCH_SCHOOL_MAX`; `dom write` warns about a kept queue with a school name at 8; `show
  research` lists the level 9 spells of every school at 8 (`level9`) and forecasts spells and wasted entries; the
  brief counts them; `static spell` says how a level 9 spell is researched. The restriction flag is read from
  settings `unk5` bit 0x1000 (set in all 14 games checked; a `--nolvl9rest` game not seen: hypothesis).

## E82: a finished lobby game: state 4, the victory turn is still handed out (2026-12-02, foxgame T101)

- **What happened.** foxgame was won at the hosting of turn 100 (Marignon, one of the agent seats). `domplay remote`
  logged turn 100 as acknowledged and then nothing: the lobby's status said state 4, the service took every state
  but 2 for "no turn yet" and waited in silence. Turn 101 was never downloaded and the game end never noted.
- **The status of a finished game (message 07).** State 4; the turn (101) and turn key stay those of the last
  turn; timer 0. Slots: the winner keeps 1 (human); the defeated nations show ffff (Shinuyama, Vanarus, defeated
  earlier) or fffe (Ulm, defeated in the same hosting; meaning of the difference unknown); the game's AI that is
  still alive keeps 12. Every held-orders turn is -1.
- **The files.** Message 1a still hands out the turn file of turn 101 for every nation, defeated ones included
  (Marignon 1572063 bytes, Ulm 1007410, both checksums good, turn key = the status's). `dom game status` reads
  `winner` Marignon (61) from them (settings `winnerid`), `game_over` true; Ulm, Shinuyama, Vanarus `defeated`.
- **Changes.** `protocol.STATE` 4 = `over`, `Status.over`; lobby slots ffff/fffe parse as -1 = `defeated`
  (`SLOT`); `dom net status` shows `over`, the turn key and the defeated nations; `dom net fetch` works on a
  finished game; `dom net submit` refuses it (`GAME_OVER`). dom_agent: the TCP transport downloads the victory turn
  of a finished game, the service notes the end from the files (or from the server's word when they name no
  winner), fetches every seat's last turn, logs why it waits when the reason changes, and gives every seat one
  final turn (notes, no orders).

## E83: a person's letter is UTF-8; the CLI read it as latin-1 and dropped half the Cyrillic (2026-12-02, foxgame T9-T31)

- **What happened.** Vanarus (a person, game client) wrote to Marignon in Russian from T9 to T31. The seat read
  "� � иве� � � в� � , п� ави� ел�  Marignon!" for "Приветствую, правитель Marignon!": about half the letters
  were gone, and the seat had to guess the letters' content (runs/foxgame/marignon_vanarus_review.md).
- **The file.** The client stores the typed text as UTF-8 bytes in the one-byte-per-character message field. The
  bytes were intact: `text.encode("latin-1").decode("utf-8")` on the turn file's text gives the whole letter.
- **The bug.** `turnlog.clean_foreign` replaced every non-printable character with a space. Read as latin-1, bytes
  0x80-0x9F are C1 control characters, and they are the second UTF-8 byte of П Р С Т У Ф Х Ц Ч Ш Щ Ъ Ы Ь Э Ю Я and
  р с т у ф х ц ч ш щ ъ ы ь э ю я. Those letters became "Ð " / "Ñ " and could not be decoded later.
- **Changes.** `binio/cursor.recover_utf8` (strict UTF-8 when the bytes are valid, else latin-1 as before) is
  applied to every message text in `turnlog.messages` and to queued diplomacy in `GameState.diplomacy()`, before
  control characters are dropped. `commander_info.display_name` uses the same function. Outgoing text beyond
  latin-1 is written as UTF-8 bytes (`to_stored`, in `orders/apply._diplomacy`), the way the client stores it; the
  `nation.text` rule now accepts any text and counts the limit in bytes (`TEXT_ENCODING` only for NUL). Latin-1
  text is stored as before. How the game client shows a letter the CLI wrote in Cyrillic is not yet seen
  (hypothesis: as the person's own letters, since the bytes are the same kind).
- **Tests.** `tests/test_foreign_text.py` (the T9 letter from `tests/fixtures/games/foxgame_t009`, round trips);
  dom_agent `tests/test_mcp_http.py::test_russian_text_end_to_end` (screen, fence, rendering with real letters,
  MCP reply).

## E85: the diplomacy setting is settings `unk5` bits 0x10000 (--weakdiplo) and 0x20000 (--nodiplo) (2026-12-02)

- **Why.** In foxgame (binding diplomacy) the host silently dropped attacks on a pact partner (Ulm T20-T25,
  Marignon T35). In a game with `--weakdiplo` such attacks are allowed, and a seat should know which it plays.
- **Probe.** `tools/oracle/exp_e85_diplomacy_setting.py` created three games that differ only in the flag (era 2,
  random map 10, one human pretender, one AI; `corpus/scratch_save/_e85`). Settings `unk5` in the .trn and in
  ftherlnd: plain 0x5860, `--weakdiplo` 0x15860, `--nodiplo` 0x25860. The other fields that differed (`unk8_1`,
  `unk8_2`, the map name) differ between any two new games.
- **Known games.** foxgame (lobby, binding) 0x5850; every game made by `dom game new` and the GUI games seen so far
  have neither bit, so all of them were binding.
- **Changes.** `GameState.game_info()["diplomacy"]` = `binding` | `non-binding` | `none`
  (`model/game.py diplomacy_setting`); the brief's second line says which. Not yet done: a check on how the host
  treats an attack on a pact partner in a `--weakdiplo` game, and the order warning that would use the setting.

## E84: a throne is claimed only through its fort; a priest's claim under an enemy fort wipes the holder's claim (2026-12-03, foxgame T40 and T62)

- **Seen in foxgame.** At Faircliff (31, T40) and Shem (138, T62) Marignon held the field, the claimer's fort stood
  (walls 692 of 1000 and 500 of 500), and a High Inquisitor (H3) of Marignon was ordered to claim. Both times the
  game proclaimed the claim, set none for Marignon, and the fort holder's claim was gone in that same hosting. The
  CLI had accepted the order and the brief had suggested it.
- **Probe.** `tools/oracle/exp_e84_throne_claim.py` (raw results `tests/fixtures/oracle/raw/e84_throne_claim.json`).
  Base ea_diff_game t23: province 12, field Arcoscephale (5), fort Muspelheim (34). Province 12 and Muspelheim's
  Cliffport (5) were made level-1 thrones claimed by 34 (land `unk_f0`, throne level, site slot, in ftherlnd and the
  turn files). The host kept the hand-made claims: it proclaimed "The Throne of War has been claimed", and
  Muspelheim's `unk_a8` read 2.
  - **hold:** nobody orders a claim; three months. 34's claim on 12 stays every month while it holds only the fort.
    A claim is not lost with the field.
  - **claim:** Arcoscephale's pretender claims at 12. Host log `*** nothing to be claimed here`; 34's claim stays
    (months 2 and 3).
  - **h3 / h3walls:** Demetria (#109, made H3) claims at 12, walls 0 or 200. Host log `Demetria the Melissa claiming a
    throne`, a proclamation to everyone "Demetria the Melissa has claimed The Throne of War in the name of ...", then
    `throne in 12 declaimed`: `unk_f0` 0, Muspelheim's points 2 -> 1, Arcoscephale's 0. Nobody holds the claim
    afterwards. That is foxgame, exactly. The walls do not matter.
  - **storm:** the champions storm the breached fort and take it: 34's claim is 0 in the same hosting; the month after,
    the pretender claims and `unk_f0` = 5.
- **Rule.** A throne is claimed by the holder of its fort (without a fort, the province's owner); the claim stands
  until the fort falls. A claim order under an enemy fort is refused for the pretender; given by a level-3 priest it
  is executed wrongly: the holder's claim is wiped, none is set, and every nation reads that it was claimed. The
  user's reading (2026-12-02): a Dominions 6 bug. The CLI refuses the order (`CLAIM_FORT_ENEMY_HELD`, error) so that
  no seat relies on or stumbles into it; a prophet claimer was not tested.

## E86: binding and non-binding pacts at the host; the war countdown (2026-12-03)

- **Probe.** `tools/oracle/exp_e86_weakdiplo.py` (raw `tests/fixtures/oracle/raw/e86_weakdiplo.json`). Base
  ea_diff_game t23, Arcoscephale (5) and Muspelheim (34) at war (relation 14), Muspelheim's breached fort at 12 under
  Arcoscephale's siege. Month 1 Arcoscephale proposes a pact (host log `diplomsg, nap prop from 5 to 34`), month 2
  Muspelheim accepts: both relations -13. Month 3 Arcoscephale's champions storm the fort.
  - **binding** (the game as it is, unk5 0x5a50): the storm does not happen, no message; the fort stays
    Muspelheim's, the relations stay -13.
  - **weak** (bit 0x10000 set in ftherlnd and both turn files): the storm happens and takes the fort; host log
    `setwarlevel Arcoscephale-Muspelheim -> 5`; both relations 5. The pact is gone in the month it is broken.
  - The relation codes are the same in both games (-13): only the setting tells them apart (E85).
- **Countdown** (foxgame, binding): Marignon's `order war` at T32 and T85 (diplomacy kind 3) turned -13 into -3,
  -2, -1 and then a fighting count (5) at T36 and T89. An attack ordered at -1 (T35) was dropped; the next month's
  went through. So with relation -k on turn T, attacks go through from turn T + k. `declare_war` is now confirmed.
- **CLI.** Rule `nation.pact`: a move into a pact partner's province or a storm of its fort is an error
  `PACT_BLOCKS_ATTACK` in a binding game (with the turn the war starts when a countdown runs) and a warning
  `PACT_BREAK` in a non-binding one. Not covered: sneak and attack rituals (not probed). The brief's Nations line
  says "pact ending: war from turn N" during a countdown.

## E87: Gift of Water Breathing: the largest gift counts, and over it the whole move is refused (2026-12-03)

- **Seen in foxgame.** Ulm T90: commanders with two gift items read "water breathing 255 of 300" (the CLI added the
  items) and none of them moved at T91; the assault on the sea throne lost its army. Marignon T86-T87: Paladins
  678 and 407 did not move; the seat measured a knight at 5 size points where the CLI counted 3. The
  `MOVE_INTO_SEA` warning said "units beyond the gift stay behind".
- **Probe.** `tools/oracle/exp_e87_water_breathing.py` (raw `tests/fixtures/oracle/raw/e87_water_breathing.json`).
  ea_diff_game t23, Arcoscephale's Stentor (#53, size 3) with 40 Cardaces (size 3, 120 points) at 44, ordered into
  the sea 40; items written into his record in the turn file and ftherlnd.
  - one Pills (75): `*** Stentor the Myrmidon Champion has an invalid host_order 1`; nobody moved.
  - two Pills (75 + 75): the same refusal. Gifts do not add up.
  - one Manual (150): he and all 40 went in and fought the sea's defenders.
- **Changes.** `knowledge/sea.py`: capacity = the largest of the unit's own gift and its items' gifts; a mount's own
  record is not counted; a mounted unit counts at its mount's size when larger (Knight 3 on a Destrier 5; from
  Marignon's T86 count, not probed). `MOVE_INTO_SEA` over the gift is an error ("the host refuses the whole move").
  The Thrones block counts sea-capable commanders the way the Frontier does (it had natives only: "1 of 239"
  against "11").
- **Open.** Whether the gift covers its carrier (123 of 150 here either way); a mounted unit's size on a host.

## E88: fort and alchemy charges at the host; the foxgame "cheating" proclamation (2026-12-03)

- **Seen in foxgame.** T60, to every player: "Marignon had an unexplainable increase of wealth (gold -600, gems 2,
  items 0) this turn. This could be caused by cheating." Marignon's T59 orders: `build_fort` by #76 at 15 (Castle,
  fort type 2), priced 600 by the tier table (`COST_DEFAULT`, not measured), and alchemy of air 8, glamour 8,
  water 4, nature 2, blood 4.
- **Probe.** `tools/oracle/exp_e88_fort_alchemy.py` (raw `tests/fixtures/oracle/raw/e88_fort_alchemy.json`), ea_diff_game
  t23, one hosting each, the treasury left as it was so the cheat line names the host's charge:
  - control: no cheat line.
  - new fort at 16 (none there): `gold 1000` (the confirmed Palisades price).
  - upgrade of Arcoscephale's fort type 3 at 31: `gold 1000`, under_construction 1. The CLI said "no fort can be
    built here" (`COST_UNKNOWN`): the EA upgrade path of nation 5 is missing from its fort table.
  - alchemy air 8, glamour 8, water 4, nature 2 as the writer does it (2 gems -> 1 astral pearl): no cheat line. The
    writer's alchemy matches the host on those paths (blood not tried).
- **The foxgame case.** Province 15 was Vanarus's fort until T58, and Vanarus was upgrading it: under_construction 3
  and the low byte of `buildings` counting up (2, 3, 4, 5) T55-T58. Marignon took the fort at the T58 hosting
  (T59 file: under_construction 0, the counter gone) and ordered the upgrade; the host built it (T61 fort type 3)
  and charged nothing, so the 600 the writer deducted read as Marignon's own gold going missing ("gold -600"). The
  conquered fort's paid upgrade carried over; the T59 file shows no trace of it, so the CLI cannot see the case from
  one turn file. Where the "gems 2" came from is not found (not the alchemy of the probed paths).
- **Changes.** `build_fort` in a fort taken in the last hosting warns that a construction the old owner paid for may
  be finished for free and that the writer's deduction would then read as cheating (`FORT_MAYBE_PAID`).

## E89: province defence line-up refit on foxgame (2026-12-03)

- **Data.** Every battle of foxgame with a province-defence group (summary groups 4/5), both seats, deduplicated:
  223 battles of Ulm (60) and Marignon (61) with the province's state in the previous and in the battle turn's file
  (PD, fort, owner), the population type, terrain and global enchantments. Fixture of 15 of them:
  `tests/fixtures/pd/foxgame_pd_battles.json`.
- **Result.** With the PD in force, 215 of 223 match E65's rule as refit below, head count and unit types; the old
  rule matched 201. The other 8 are all one case: the PD was raised in the turn's orders and the province then lost,
  so neither file shows the PD that fought (each fits exactly one higher PD: Soddorth 20 -> 25, Land Pristine
  35 -> 45, Thing Woods 1 -> 20 ...).
- **A raised PD fights at its new value.** 35 battles had a PD bought in the same turn (1 -> 20, 20 -> 30, 30 -> 50,
  1 -> 60): the battle used the new PD. A brief's estimate is for the PD its turn file shows; it cannot see a
  raise. Ulm's T95 "Faircliff ~84" against 164 fought is this (Marignon 30 -> 50). Likewise a fort finished in the
  turn comes after the battle (Range of Shadow T47: no-fort line-up, the Palisades in the next file).
- **A storm meets the walls, not the PD** (battle kinds "storm" and the unnamed `sides` 5, 11 battles): the fort
  owner's wall units at `wallmult x level` (palisades 1, fortress 2, castle 3, citadel 4) and its wall commanders,
  whatever the PD. Ulm: 12/36/48 Pikeneers and as many Crossbowmen + Commander of Ulm + Master Mason at
  palisades/castle/citadel, PD 15 to 35 alike; Marignon: 32 Crossbowmen + 30 Halberdiers at a fortress, 48 + 45 at a
  castle, + Inquisitor + Architect. Nation attributes: 345/346 and 348/349 #wallunit/#wallmult (348/349 repeat for
  a second type, R'lyeh), 347 and 350 #wallcom. Attributes 90-94 (Ulm: Commander of Ulm; Infantry of Ulm x12,
  Pikeneer x12) are then probably the gate guards (#guardcom/#guardunit/#guardmult, hypothesis): none appeared in a
  battle. Ulm's capital
  "PD 25 (~45 defenders)" against 98 at the T99 storm is this. The walls stand even at PD 0 (Strongbay T38-T43).
- **Under water** (Tritons, Mermen; 6 battles): neither Ulm nor Marignon has a #uwdef set, and no national unit or
  commander fights, fort or not: the population's units at mult/10 per point, its commander from PD 1 and a second
  one from PD 20. Attributes 171-180 are the #uwdefcom1/2, #uwdefunit1/1b/2/2b and their multipliers (Atlantis,
  R'lyeh by unit names); for a nation that has them the land rule is applied to them (not measured).
- **Mechanical Militia** (Marignon from T95, 4 battles, exact): 2 x PD + 1 Mechanical Men and from PD 20
  PD - 18 Iron Flies in the caster's provinces (PD 20: 41 + 2; 50: 101 + 32; 60: 121 + 42), twice the manual's
  "+1 per point". Ulm's T100 "PD 60 (~204 defenders)" at Gennom against 285 is this plus the sea rule (120 Mermen,
  2 Merman Captains, 121 Mechanical Men, 42 Iron Flies). Fata Morgana is applied by the manual's words with a range
  up to the same doubling; Guardians of the Deep is named, not counted.
- **Not PD.** Marignon's fort-province misses quoted with it (T40 "~90/~110", T43 "~8", T55 "~270@50%", T58
  "~170@20%") are scout estimates of armies, not the PD line-up.
- **CLI.** `constraints/knowledge/pd.py`: `lineup(..., underwater, enchantments, fort_type, fort_owner)` gives
  `range` [low, high] (an unknown population counts up to 3 units a point; a manual-only enchantment up to the
  doubling), `enchantment_units`, `notes` and `storm` (the wall defenders, `walls()`); `short()` and `text()` print
  "~90-160" when the high end is more than 20% over the low. `of_province(p, enchantments)` reads the sea from the
  terrain mask and gives the walls for a fort without PD.
