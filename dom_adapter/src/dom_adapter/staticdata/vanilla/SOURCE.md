Vanilla Dominions 6 game data tables, copied from https://github.com/larzm42/dom6inspector
(gamedata/*.csv), commit 68904be9da4a683e93ceff6ae457d430be2e43dd (2026-09-18), GPL-3.0.
Matches game version 6.37 as far as known. Re-fetch with tools/fetch_vanilla_data.py.
The installed game is 6.39 since 2026-11-27; the inspector had no newer data on 2026-11-28 (its last commit is
"Update to 6.37"), so balance changes of 6.38/6.39 are not in these tables (RE_LOG E69). `bless.tsv`, read from
the 6.39 executable, did not change.

`poptypes.csv` (id, name) is not from the inspector: it is the "Poptypes" table of the Dominions 6 Modding
Manual ver 6.36, page 62 (https://www.illwinter.com/dom6/dom6modman.pdf; local copy and text dump in
`corpus/docs/`). The turn file stores the number in each province record (land `poptype`, RE_LOG E27).
