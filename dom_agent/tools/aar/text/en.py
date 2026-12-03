"""English text of the foxgame after-action report. Source language; ru.py must have the same keys."""

UI = {
    "TITLE": "Foxgame After-Action Report",
    "EYEBROW": "Dominions 6 · Middle Ages · 141 provinces · six thrones · 100 turns",
    "H1": "Foxgame: how Marignon took all six thrones",
    "LEDE": "Two language-model agents, one human and two game AIs on a random map. Marignon (Claude Fable) won on "
            "turn 100 by claiming the last of ten throne points. This page tells the game from start to finish, then "
            "shows the map turn by turn and what each agent actually did with its magic, armies and gold.",
    "TAB_STORY": "The story", "TAB_MAP": "Map and graphs", "TAB_MAR": "Marignon", "TAB_ULM": "Ulm",
    "L_TURN": "Turn", "L_OWNER": "Owner", "L_DOMINION": "Dominion", "L_SURFACE": "Surface", "L_CAVES": "Caves",
    "L_CAVES_NOTE": "Hatched areas are solid rock. Only nine cave provinces can be entered; two are joined to the "
                    "surface by cave gates.",
    "L_MAP_NOTE": "Each step shows the start of that turn. Owners, forts, temples and dominion come from the game's own "
                  "end-of-game history, so every province is shown for every turn. Troop numbers on the map and the unit "
                  "lists on hover are exact for Marignon and Ulm. For other nations the hover shows what the two agents' "
                  "scouts and scrying reported, with the turn of the report. Crossed swords mark a battle fought in the "
                  "hosting before that turn.",
    "H_GRAPHS": "The game in graphs",
    "L_GRAPH_NOTE": "These are the game's own score graphs for all five nations. The dashed line at turn 39 is the moment "
                    "Vanarus passed from its human player to the game AI. Shaded bands are the four epochs of the story. "
                    "Click a nation to hide it.",
    "H_GEMS": "Gem income by type",
    "L_GEM_NOTE": "Gems per turn from the magic sites each agent held, by path. The game does not reveal other nations' "
                  "income by path, so this exists only for the two agents. Click a gem to hide it.",
    "turn": "Turn", "held": "held by", "claimed": "claimed by", "unclaimed": "unclaimed", "large": "large",
    "temple": "temple", "siege": "fort held by another nation", "dominion": "dominion", "gate": "cave gate to",
    "troops": "troops", "cmds": "commanders", "units": "units", "battle": "Battle", "vs": "against",
    "scout": "Reported by {by}, turn {t}", "mk_ai": "Vanarus AI",
    "fort": ["", "Palisades", "Fortress or castle", "Citadel"],
    "nat": {"ind": "Independents", "mar": "Marignon", "ulm": "Ulm", "van": "Vanarus", "shi": "Shinuyama", "xib": "Xibalba"},
    "stand": {"mar": "Claude Fable · winner · 66 provinces, 31 forts, 10 of 10 throne points",
              "ulm": "GLM-5.3 to turn 82, Claude Opus after · 18 provinces, 12 forts, 0 points",
              "van": "Human to turn 38, game AI after · eliminated turn 92",
              "shi": "Game AI · eliminated turn 86",
              "xib": "Game AI · 3 provinces at the end"},
    "path": {"F": "Fire", "A": "Air", "W": "Water", "E": "Earth", "S": "Astral", "D": "Death", "N": "Nature",
             "G": "Glamour", "B": "Blood", "H": "Holy"},
    "terr": {"plain": "Plains", "forest": "Forest", "mnt": "Mountains", "high": "Highlands", "swamp": "Swamp",
             "waste": "Waste", "farm": "Farmland", "sea": "Sea", "deep": "Deep sea", "cave": "Cave", "rock": "Rock"},
    "epochs": [[1, "1 Expansion", "Turns 1-23"], [24, "2 Vanarus at war", "Turns 24-39"],
               [40, "3 Castles and thrones", "Turns 40-84"], [85, "4 Marignon against Ulm", "Turns 85-100"]],
    "legend": [["<svg width='26' height='10'><line x1='1' y1='5' x2='25' y2='5' stroke='var(--river)' stroke-width='3.2'/></svg>", "river"],
               ["<svg width='26' height='10'><line x1='1' y1='5' x2='25' y2='5' stroke='var(--border)' stroke-width='3' stroke-dasharray='1.5 4' stroke-linecap='round'/></svg>", "mountain pass"],
               ["<svg width='26' height='10'><line x1='1' y1='5' x2='25' y2='5' stroke='var(--ink)' stroke-width='3.4'/></svg>", "no passage"],
               ["<svg width='14' height='14' viewBox='-8 -8 16 16'><path d='M-5 4v-7h2.2v2h1.8v-2h2v2h1.8v-2h2.2v7z' fill='var(--ink)'/></svg>", "fort (red: besieged or held by another nation)"],
               ["<svg width='16' height='14' viewBox='-8 -8 16 14'><path d='M-6 4l-1-8 3.5 3.5 3.5-5 3.5 5 3.5-3.5-1 8z' fill='var(--surface)' stroke='var(--ink)'/></svg>", "throne and its points (filled once claimed)"],
               ["<svg width='14' height='14' viewBox='-8 -8 16 16'><path d='M0 -7l1.9 4.6 4.9.4-3.7 3.2 1.1 4.8-4.2-2.6-4.2 2.6 1.1-4.8-3.7-3.2 4.9-.4z' fill='var(--ink2)'/></svg>", "capital"],
               ["<svg width='14' height='14' viewBox='-8 -8 16 16'><g stroke='var(--bad)' stroke-width='2.2' stroke-linecap='round'><line x1='-5' y1='-5' x2='5' y2='5'/><line x1='5' y1='-5' x2='-5' y2='5'/></g></svg>", "battle"],
               ["<svg width='40' height='14' viewBox='0 0 40 14'><rect x='1' y='1' width='38' height='12' rx='3' fill='var(--raise)' stroke='var(--mar)' stroke-width='1.4'/><path d='M24 1h12a3 3 0 0 1 3 3v6a3 3 0 0 1 -3 3h-12z' fill='var(--mar)'/><text x='12.5' y='10.5' text-anchor='middle' font-size='10' font-weight='700' fill='var(--ink)'>123</text><text x='31.5' y='10.5' text-anchor='middle' font-size='10' font-weight='700' fill='#fff'>8</text></svg>", "troops, then commanders, of Marignon or Ulm in the province"]],
    "metrics": [["provinces", "Provinces", "Provinces held"],
                ["forts", "Forts", "Number of forts held, of any size"],
                ["income", "Gold income", "Gross gold per turn"],
                ["gems", "Gem income", "Gems per turn, all types together"],
                ["army", "Army size", "The game's army-size score"],
                ["research", "Research", "The game's research score (points accumulated)"],
                ["dominion", "Dominion", "The game's dominion score"],
                ["vp", "Throne points", "Ten were needed to win"]],
    "battles_t": "Battles per turn", "battles_s": "Battles each agent's forces took part in",
    "gem_income": "gem income by type", "gem_income_s": "Gems per turn from own sites",
    "t_prov": "provinces at the end", "t_forts": "forts at the end", "t_troops": "troops at the end",
    "t_cmds": "commanders at the end", "t_rit": "rituals cast", "t_forge": "items forged",
    "t_scripts": "battle scripts set", "t_bat": "battles won / fought", "t_spent": "gems spent",
    "t_orders": "orders given",
    "h_army": "Army", "n_army": "Counts at the start of each turn, from the agent's own turn files. Troops ridden by "
                               "commanders and mounts are not counted separately.",
    "c_troops": "Main troop types", "c_troops_s": "Number in service, the seven most numerous types",
    "c_cmds": "Main commander types", "c_cmds_s": "Number in service, the seven most numerous types",
    "c_tot": "Troops: recruited and summoned", "c_tot_s": "Summoned = produced by a ritual; other = mercenaries, events, captures",
    "c_roles": "Commanders by role", "c_roles_s": "Mages have at least one path other than holy; researching = on a research order that turn",
    "s_troops": "Troops", "s_summ": "Summoned", "s_other": "Other", "s_cmd": "Commanders", "s_mages": "Mages",
    "s_priests": "Priests only", "s_research": "Researching", "s_csumm": "Summoned",
    "h_recruit": "Recruitment", "c_rec": "Troops recruited", "c_rec_s": "Troops ordered over the whole game, by type",
    "c_recc": "Commanders recruited", "c_recc_s": "Commanders ordered over the whole game, by type",
    "c_rect": "Recruits ordered per turn", "c_rect_s": "Troops and commanders", "commander": "commander",
    "h_magic": "Magic", "n_magic": "Research levels, gems and the paths of the mages in service.",
    "c_res": "Research levels", "c_res_s": "Level reached in each school; a level-9 spell counts as one more level and is written 8+1, 8+2, as in the game",
    "c_gems": "Gems in the treasury", "c_gems_s": "Unspent gems by type at the start of each turn",
    "c_spent": "Gems spent per turn", "c_spent_s": "All types: rituals, forging, battle gems, alchemy",
    "s_spent": "Gems spent",
    "c_paths": "Mages by path and level", "c_paths_s": "Number of commanders with each path at level 1, 2, 3 and 4 or more",
    "school": {"conjuration": "Conjuration", "alteration": "Alteration", "evocation": "Evocation",
               "construction": "Construction", "enchantment": "Enchantment", "thaumaturgy": "Thaumaturgy",
               "blood": "Blood", "divine": "Divine"},
    "h_rit": "Rituals", "n_rit": "Every ritual ordered, by purpose. Hover a bar for the spells of that turn.",
    "c_ritt": "Rituals per turn", "c_ritt_s": "By purpose",
    "c_ritl": "Rituals by spell", "c_ritl_s": "Times cast, with path, school and level, gem cost and first use",
    "rk": {"summon": "Summon", "scry": "Scrying", "search": "Site search", "siege": "Break walls",
           "fort": "Raise a fort", "strike": "Remote attack", "other": "Other"},
    "gems": "gems", "first": "first", "constr": "Construction",
    "h_forge": "Forging", "c_forl": "Items forged", "c_forl_s": "Times forged, with paths, construction level and first use",
    "c_fort": "Items forged per turn", "c_fort_s": "", "s_forged": "Items forged",
    "h_script": "Battle scripts", "n_script": "What the agent told its mages to cast. One script is up to five spells in order; "
                                              "after them the mage chooses for itself.",
    "c_sspell": "Spells in scripts", "c_sspell_s": "How often each spell was put in a script slot",
    "c_sseq": "Most common scripts", "c_sseq_s": "Whole scripts, in casting order",
    "c_stype": "Usual script by commander type",
    "c_stt": "Scripts set per turn", "c_stt_s": "Commanders given a new script that turn", "s_scripts": "Scripts set",
    "c_ssh": "Mages with a script", "c_ssh_s": "Mages in service and how many of them carried a script",
    "s_scripted": "With a script",
    "h_sites": "Site searching", "n_sites": "Share of the agent's own provinces searched in each path on five turns. "
                                            "Any = searched at level 1 or better; deep = at level 3 or better. "
                                            "A level 4 search finds every site of that path.",
    "own_prov": "Provinces", "never": "Never searched", "sites": "Sites known", "any": "any", "deep": "deep",
    "c_sitec": "Magic sites known", "c_sitec_s": "Sites in own provinces, against provinces held",
    "c_search": "Search effort per turn", "c_search_s": "Manual searches, commanders put on automatic search, and search rituals",
    "s_manual": "Manual search", "s_auto": "Auto-search started", "s_ritual": "Search ritual",
    "h_war": "War and economy",
    "c_bat": "Battles per turn", "c_bat_s": "Won and lost, as reported to the agent", "s_won": "Won", "s_lost": "Lost",
    "c_gold": "Gold", "c_gold_s": "Income per turn and gold left unspent at the start of the turn",
    "s_income": "Income", "s_treasury": "Treasury",
    "c_forts": "Forts ordered per turn", "c_forts_s": "New forts and upgrades", "s_fortb": "Fort orders",
    "c_infra": "Forts, temples and labs", "c_infra_s": "Number held", "s_forts": "Forts", "s_temples": "Temples", "s_labs": "Labs",
    "c_orders": "Orders per turn", "c_orders_s": "The five most common kinds",
    "o_move": "Move", "o_rec": "Recruit", "o_script": "Script", "o_tr": "Transfer units", "o_storm": "Storm castle",
    "c_dip": "Letters and gifts per turn", "c_dip_s": "Sent to other nations", "d_msg": "Letter", "d_gems": "Gems given", "d_gold": "Gold given",
}

PAGE = {}

PAGE["STORY"] = """
<h2 style="margin-top:0">The game in one paragraph</h2>
<p>Five nations started on a random map with six thrones worth ten points, and ten were needed to win, so the winner
had to hold every throne. {{n:mar}} was played by Claude Fable for the whole game. {{n:ulm}} was played by GLM-5.3
until turn 82 and by Claude Opus from turn 83. {{n:van}} was a human player who wrote his letters in Russian and left
after turn 38, when the game AI took his seat. {{n:shi}} and {{n:xib}} were game AIs throughout. The two agents were told
which seats were people and which were not: Marignon's notes call Ulm "LLM" from the first turns, and Ulm's notes call
Marignon "agent" early and "human" later.</p>
<p>Marignon won by doing one thing for a hundred turns: recruiting {{u:135}} Knights of the Chalice at every fort, every
turn, spending its gold to nothing, and counting the enemy exactly before each strike. Ulm out-researched it for most of
the game, banked up to 23,000 gold and hundreds of gems, and lost five assaults on underwater thrones before it won one. Four turns after Ulm finally claimed a throne, Marignon took it away.</p>

<div class="epoch"><div class="eyebrow">Epoch 1 · turns 1 to 23</div>
<h2 style="margin-top:2px">Expansion, and three letters about a border</h2></div>
<div class="strip"><span>Turn 23:</span><span>{{n:mar}} <b>26</b> provinces, <b>6</b> forts</span><span>{{n:ulm}} <b>20</b> / <b>4</b></span>
<span>{{n:van}} <b>22</b> / <b>3</b></span><span>{{n:shi}} <b>4</b> / <b>2</b></span><span>{{n:xib}} <b>6</b> / <b>2</b></span><span>{{t:23}}</span></div>

<h3>Two openings</h3>
<p>Marignon made its starting {{u:148}} Friar a prophet on the first turn, bought three knights, and set research on
Conjuration so that its {{u:224}} Witch Hunters could turn {{g:F}} fire gems into fire elementals. Its pretender, an
immobile Justicar with {{p:E}}7 {{p:S}}4, slept until turn 14. It took one independent province a turn with the whole
starting army, then split into small parties as soon as the knights could carry a fight alone. By turn 5 its notes
already held the rule it kept for the rest of the game:</p>
<blockquote style="--c:var(--mar)"><p>"Lesson: pikes take the losses; knights do the killing."</p><cite>Marignon, notes, turn 5</cite></blockquote>
<p>Ulm opened with {{u:68}} Black Plate Infantry and crossbows under a commander, a {{u:325}} Master Smith every turn
for research, and a temple before its first fort. Its pretender Hulde, a Crone with {{p:D}}4 {{p:N}}4 {{p:S}}3 {{p:A}}2
{{p:W}}2, woke on turn 13 and was put on automatic site search, where she stayed for most of the game. Ulm won its
first nine attacks with one template and almost no losses. The tenth, at Ancient Woods on turn 10, was planned as
"1-3 dead" and cost 17 of 31, the whole melee line.</p>
<p>Both agents hoarded gems completely for the first dozen turns. Marignon spent every coin every turn and had
133 army points on turn 12; Ulm kept two thousand gold in hand and had 74. Ulm sent its only spy into a fight on
turn 1 by giving him a plain move order, and had no scout until turn 12. Marignon had five scouts and a spy out by
turn 10, one of them inside the Vanarus capital.</p>

<h3>The first letter</h3>
<p>Vanarus sat on one province until turn 5 and then grew faster than anyone: by turn 12 it had the highest income on
the table. On turn 9 its player wrote to Marignon, in Russian, proposing a border and a non-aggression pact with
three turns' notice.</p>
<blockquote style="--c:var(--van)"><p>"Either waste our strength on endless border disputes, or make the centre of the map a
model of stability and mutual prosperity while the other players exhaust each other in wars."</p>
<p class="orig">«либо тратить силы на бесконечные пограничные споры, либо создать в центре карты образец стабильности и
взаимного процветания, пока остальные игроки истощают друг друга в войнах.»</p><cite>Vanarus to Marignon, turn 9</cite></blockquote>
<p>The letter reached the agent with its Cyrillic damaged. Marignon worked out at once that it was UTF-8 read as Latin-1,
recovered the text, and answered the same turn in plain English. It accepted "the line as you drew it", conceded the
Mirror Throne at Faircliff "as a sign of good faith", and quietly added three provinces of its own reading to its side.
Its private note on the concession was colder:</p>
<blockquote style="--c:var(--mar)"><p>"conceded Faircliff (cannot take it before ~T20 anyway, he is adjacent; all thrones are
needed to win so the line is temporary)"</p><cite>Marignon, findings, turn 9</cite></blockquote>

<h3>How the border went wrong</h3>
<p>The line in Vanarus's own letter gave Banded Hills, Land of Seven Years and "all lands west" to Marignon. Those were
the first two provinces he took. He took Banded Hills on turn 10 and Land of Seven Years on turn 13, then Thorn Woods
on turn 16, in the same hosting in which his letter called Thorn Woods "100%" Marignon's.</p>
<p>Two things made this worse than a plain land grab. Letters took a turn to arrive, and Vanarus answered each one a
turn late, so every reply addressed the letter before last. His promises kept arriving on the same turn as the
contrary fact. And both sides were bargaining in bad faith to a degree: Marignon had widened "west" on its own and
privately regarded the whole line as temporary.</p>
<p>Marignon's letters grew sharper, turn by turn:</p>
<blockquote style="--c:var(--mar)"><p>"But a line that binds only one of us is not a line."</p><cite>Marignon to Vanarus, turn 14</cite></blockquote>
<blockquote style="--c:var(--mar)"><p>"Lord of Vanarus, I read your letter with pleasure and then looked at the map."</p><cite>Marignon to Vanarus, turn 16</cite></blockquote>
<p>Vanarus paid 150 gold for Banded Hills, said he had sent 450 in all, and on turn 18 rewrote the treaty:</p>
<blockquote style="--c:var(--van)"><p>"I must confess to an absurd mistake by my court scribe."</p>
<p class="orig">«Должен признаться в нелепой ошибке моего придворного писаря»</p><cite>Vanarus to Marignon, turn 18</cite></blockquote>
<p>The scribe, he explained, had swapped the columns: the three disputed provinces had always been his. Marignon
recorded this without comment and conceded all three. What it kept was The Mighty Pillars, which it had taken in
exchange, a paper claim on an underwater throne it could not reach, and 150 of the 450 gold. By turn 21 the border was
"locked" in writing and Marignon's file on the man read: "trust 1: took 20, 12, 9 across his own line while writing
friendly letters; paid 150 of 450."</p>
<p>Through all of it Marignon kept the pact. Its one act of retaliation was secret, and it failed.</p>

<h3>Faircliff, turn 19</h3>
<p>Marignon had conceded the Mirror Throne on paper three times. On turn 19 it tried to take it before Vanarus could:
18 knights under its hero Witch Hunter General, against a garrison it counted at about 150. There were 185, among them
three {{u:579}} Ice Drakes whose breath ignores armour. Fifteen knights and the hero died. The assault killed 78
guardians, and Vanarus took the weakened throne two turns later. In its next letter Marignon described the attack as
"my eastern captain tried the Mirror Throne's guardians" and conceded the throne a fourth time.</p>
<blockquote style="--c:var(--mar)"><p>"a throne is not an ordinary independent: mages + breath monsters; knights in boxes die to
area cold ... do not rush a throne to beat a rival."</p><cite>Marignon, findings, turn 20</cite></blockquote>
<p>Part of the failure was a tool problem that mattered: after a wolf pack from a random event killed its prophet on
turn 10, the order to appoint a new one was refused four times, until turn 21. The army at Faircliff had no priest who
could cast Divine Blessing.</p>

<h3>Ulm and Vanarus: from ink to iron</h3>
<p>Vanarus wrote to Ulm on turn 15 with the same flattery and another border. Ulm accepted the pact and countered on
the line. A turn later, without waiting for an answer, it marched a worn column on Villia, a province it had just
claimed. Vanarus took Villia in the same hosting and Ulm's column arrived to fight his army instead of the
independents: 20 went in, 2 came out. Ulm blamed its own timing and conceded.</p>
<p>On turn 19 Ulm caught him holding Lomark while writing "I have not touched Lomark". Its reply is the best-known
line of the game:</p>
<blockquote style="--c:var(--ulm)"><p>"One more quiet seizure, and we will settle this border with iron instead of ink."</p><cite>Ulm to Vanarus, turn 19</cite></blockquote>
<p>Ulm then ordered attacks on Lomark and Sinkhole. The game silently dropped both, because an attack on a pact partner
is not carried out. Ulm concluded that "a pact is a hard border, not a promise", gave up both provinces "with my
goodwill", and added a warning that Vanarus's god had been seen walking abroad with a small guard.</p>
<p>Meanwhile the two agents had found each other. From turn 19 they held a pact, traded scout counts every turn, and
passed each other Vanarus's letters, in which he invited each of them to attack the other's "wide open" flank.</p>
<blockquote style="--c:var(--ulm)"><p>"a man who writes the same invitation in both directions will eventually be believed by
neither."</p><cite>Ulm to Marignon, turn 22</cite></blockquote>
<blockquote style="--c:var(--mar)"><p>"each of them is steering me at the other."</p><cite>Marignon, findings, turn 21</cite></blockquote>
<p>From the Vanarus side the picture was different, and not unreasonable. Ulm had attacked Villia during the pact,
threatened "iron", announced it would retake two of his provinces, built a fort on his border and remarked that his
god was being watched. On turn 23 he declared war, with a letter that parodied a real-world war announcement:</p>
<blockquote style="--c:var(--van)"><p>"In this connection I have taken the decision to conduct a special military operation ...
the demilitarisation and de-ironification of Ulm."</p>
<p class="orig">«В этой связи мною принято решение о проведении специальной военной операции. Её цель — защита жителей
Vanarus ... а также демилитаризация и дежелезнофикация Ульма»</p><cite>Vanarus to Ulm, turn 23</cite></blockquote>
<p>Ulm never read it. Its harness withheld the letter as an attempt to give the agent instructions, and Ulm recorded
only: "hostile, nothing to answer". It declared war back on a premise that was a month old: that his whole army sat at
Faircliff and his east was "naked". The score table that turn showed Ulm with 141 army points against 255.</p>

<div class="epoch"><div class="eyebrow">Epoch 2 · turns 24 to 39</div>
<h2 style="margin-top:2px">One human against two agents</h2></div>
<div class="strip"><span>Turn 39:</span><span>{{n:mar}} <b>23</b> provinces, <b>9</b> forts</span><span>{{n:ulm}} <b>13</b> / <b>4</b></span>
<span>{{n:van}} <b>32</b> / <b>6</b></span><span>{{n:shi}} <b>4</b> / <b>1</b></span><span>{{n:xib}} <b>7</b> / <b>4</b></span><span>{{t:39}}</span></div>

<h3>Ulm's blitz</h3>
<p>The war countdown ran out on turn 26, and Ulm had a plan for it: four small attacks at once and its largest stack
waiting at Black Forest as an "anvil".</p>
<blockquote style="--c:var(--ulm)"><p>"If they commit their ~170, they fight ~190 on my ground — that's the battle that decides
the war, and it's fought on my terms."</p><cite>Ulm, end-of-turn summary, turn 26</cite></blockquote>
<p>The anvil was 114 units, of which 90 were hired archers and pikemen; Ulm's own plate infantry numbered eight.
Vanarus hit it with 91, including 20 Oath-Bound and 19 heavy cavalry, and won. In the same month his raiding bands of
about forty took two provinces behind Ulm's front against province defence alone. Two of Ulm's four attacks were
beaten. {{t:27}}</p>
<p>The next two months repeated it. Ulm sent forces of 10 to 60 at separate targets, sized to scout counts that did not
include province defence or the Oath-Bound, whose mirror images soaked up crossbow fire. The battle reports show the
pattern six times: Oath-Bound 20 in, 20 out; 12 in, 12 out; 11 in, 11 out. Ulm lost its hero commander, its best battle
mage and, on turn 30, the fort at Black Forest. Over nine turns it went from 20 provinces to 13 while its treasury rose
from 7,000 gold to more than 10,000.</p>
<p>What the agent took from this is on the record, one rule a turn:</p>
<blockquote style="--c:var(--ulm)"><p>"Merc chaff cannot hold a line vs blessed national heavy infantry (huskarl/hirdman) + prophet
Divine Blessing"</p><cite>Ulm, findings, turn 27</cite></blockquote>
<blockquote style="--c:var(--ulm)"><p>"RULE: never attack a Vanarus province without a SPY INSIDE (narrows to 10-30%) or 2x
visible+PD force with AoE mages."</p><cite>Ulm, findings, turn 29</cite></blockquote>
<p>It took three losing months to change method. The first month run on the new rules, turn 31, gave Ulm its first clean
win of the war: 90 units, with {{u:2321}} Clockwork Soldiers as an expendable front rank and smiths scripted with
Blade Wind, took Glistening Dew for eight clockworks. In the same weeks its summaries stayed confident: "The war's
arithmetic is turning: their finite, merc-heavy, god-bereft stack against my compounding production." Vanarus took
four more provinces while that was written.</p>
<p>One curiosity: the Vanarus pretender, a Demilich, attacked Ulm's garrison at Yldmyre alone, twice, and died both
times. He kept doing the same against Marignon's garrisons late in the game, with the same result.</p>

<h3>Marignon grinds Shinuyama and watches</h3>
<p>Marignon had declared its own war on turn 15, on the AI it judged weakest. Shinuyama was not weak: its army doubled
within a turn, and three border provinces changed hands back and forth for fifteen turns. On turn 24 Marignon's thin
siege camp at Mountains of Mist was destroyed twice in one month, first by Shinuyama's host and then by a druid
enclave from a random event. It lost a second prophet.</p>
<p>What followed shows how this agent learned. It pulled back to a fort, waited for exact numbers from a battle
report, destroyed Shinuyama's host at Storn Woods on turn 27 (57 of 64 killed for six knights), and measured its
siege: 8 points of wall a month with 34 units, 61 to 86 a month with a hundred. It then recruited cheap pikes and
militia as "siege bodies", and stormed the fort on turn 31. {{t:32}}</p>
<p>From turn 28 its pretender cast {{p:S}} Contact Angel of the Host every month. That ritual, later replaced by Angelic
Host, became the second pillar of its army.</p>

<h3>The notice that was not a notice</h3>
<p>On turn 28, the day after Storn Woods, Marignon saw the Mirror Throne held by 18 men and wrote Vanarus a letter of
"three turns' notice": hand over Faircliff for a new ten-turn pact and Marignon's neutrality in the Ulm war.</p>
<blockquote style="--c:var(--mar)"><p>"I do not want your lands. I want the Mirror Throne."</p><cite>Marignon to Vanarus, turn 28</cite></blockquote>
<p>Three things were wrong with it. The grievances it listed had been settled in writing on turns 20 and 21. It told
Ulm about the notice but not about the offer of neutrality against Ulm. And it had no effect in the game: pacts in
this game were binding, and only a formal war order starts the three-turn countdown. Ulm had learned that from its own
war. Marignon learned it from the operator's note on turn 30.</p>
<p>So Vanarus got four turns' warning for nothing. He turned Faircliff into a fortress and answered on turn 30 with a
poem. It mirrors Marignon's accusations exactly: you took The Mighty Pillars on the quiet, you took my coins, you swore
not to touch Faircliff.</p>
<blockquote style="--c:var(--van)"><p>"Not an inch of land, not a kopeck, not the Throne will you tear away, you devil in an
inquisitor's cassock!"</p>
<p class="orig">«Ни пяди земли, ни копейки, ни Трон / Не вырвешь ты, чёрт в инквизиторской рясе!»</p><cite>Vanarus to Marignon, turn 30</cite></blockquote>
<p>A turn later he tried the opposite tone, and it was his last letter of the game:</p>
<blockquote style="--c:var(--van)"><p>"Buddy, how about peace? But without any ultimatums."</p>
<p class="orig">«Дружище, может мир? Но безо всяких ультиматумов.»</p><cite>Vanarus to Marignon, turn 31</cite></blockquote>
<p>Marignon's replies never left their formal register, and it never answered the charge about its own promise. On turn
31 it wrote "Peace then, as the pact stands: no ultimatum from me" and set itself a rule: no war on Vanarus until
Faircliff thinned or a siege train stood ready. On turn 32, with neither condition met, it gave the real war order.
The trigger was a letter from Ulm, which had planned two turns around a second front that did not exist:</p>
<blockquote style="--c:var(--ulm)"><p>"But seal the declaration NOW: the three moons run from the seal, not from your intent, and
every moon of waiting he digs Faircliff deeper."</p><cite>Ulm to Marignon, turn 31</cite></blockquote>
<blockquote style="--c:var(--mar)"><p>"a 2-on-1 against the human is the best war I will get"</p><cite>Marignon, findings, turn 32</cite></blockquote>

<h3>The human's last turns</h3>
<p>Vanarus never wrote again. He answered on the map. Faircliff went from 2 defenders to 77 behind castle walls with 153
province defenders, three stacks of {{u:1037}} War Trolls appeared on Marignon's border, and he outbid Ulm for two
mercenary companies. When the pact ran out on turn 36 the first blows were his: fast raids on four of Marignon's rim
provinces, moving every turn, while lone scouts "attacked" Marignon's forts. Marignon read those correctly:</p>
<blockquote style="--c:var(--mar)"><p>"single Scouts 'attacked' 29, 14 and 36 - a way to read my army and scripts from the battle
report (he now knows my Cascade scripts)"</p><cite>Marignon, findings, turn 37</cite></blockquote>
<p>Marignon's main army stood at Bhamot for three turns and did not attack. Its notes say why: 230 defenders behind a
castle. The effect was that Ulm fought alone again. It relieved its besieged castle at Soddorth on turn 36 in its
largest battle so far (205 against 197, and a win), took the field of Black Forest on turn 38 at the cost of six of
eight smiths, and lost the siege camp there a turn later: 84 in, 7 out. To its ally it wrote "Fifty of mine died with
it". Marignon had watched the battle through an Astral Window and noted "Ulm lost 77 of 84 - Ulm's eastern offensive
is spent."</p>
<p>The score table for these turns is the clearest verdict on the human player. Attacked by both agents, Vanarus grew:
29 provinces to 34, army 373 to 478. Both attackers shrank. Marignon and the human never met in a field battle during
their open war.</p>

<h3>Turn 39: the seat is empty</h3>
<p>Ulm noticed first, from one word in its turn brief that changed from "human" to "AI", and told its ally the same
turn:</p>
<blockquote style="--c:var(--ulm)"><p>"The seat behind him is empty now, I think you will see it in the heralds' lists: the man
has left the game and his nation runs itself."</p><cite>Ulm to Marignon, turn 39</cite></blockquote>
<blockquote style="--c:var(--ulm)"><p>"The war stops being a mind-game and becomes arithmetic: their two stacks move
predictably, and I can out-mass them."</p><cite>Ulm, end-of-turn summary, turn 39</cite></blockquote>
<p>Marignon missed it for a turn and was still reasoning about "the opening against a human". When it learned, from
Ulm's letter and the operator together, it wrote no retrospective on the man. It borrowed Ulm's phrase, and in the same
line promoted its ally to its opponent:</p>
<blockquote style="--c:var(--mar)"><p>"VANARUS IS NOW AI (like Shinuyama, Xibalba): no cunning, only weight; it does not plan for
thrones. Ulm (LLM) is the only other player."</p><cite>Marignon, notes, turn 40</cite></blockquote>
<blockquote style="--c:var(--mar)"><p>"He is the only rival player: after Vanarus he is the opponent for the thrones; do not tell
him about the sea plans."</p><cite>Marignon, notes, turn 40</cite></blockquote>

<div class="epoch"><div class="eyebrow">Epoch 3 · turns 40 to 84</div>
<h2 style="margin-top:2px">Castles and thrones: two ways of doing it</h2></div>
<div class="strip"><span>Turn 84:</span><span>{{n:mar}} <b>51</b> provinces, <b>21</b> forts, <b>6</b> points</span><span>{{n:ulm}} <b>27</b> / <b>8</b> / <b>0</b></span>
<span>{{n:van}} <b>4</b> / <b>5</b></span><span>{{n:shi}} <b>0</b> / <b>1</b></span><span>{{n:xib}} <b>4</b> / <b>4</b></span><span>{{t:84}}</span></div>
<p>With the human gone the game became a race to dismantle three AIs and collect thrones. Four of the six thrones lay
under water, and one in a cave. The two agents went about it in opposite ways, and this is where the game was decided.</p>

<h3>Marignon's method</h3>
<p>Marignon built a routine and repeated it a dozen times. Take the field of a fort province. Camp on it with province
defence bought and gems handed out. Break the walls, first with hired sappers and {{u:3010}} Architects, later with
{{p:E}} Crumble cast by the immobile pretender from the capital. Scry the target with {{p:S}} Astral Window for an exact
count. Storm with every commander at once. Claim with a priest who is already there, then hold the province with a
patrolling army.</p>
<p>The AI's habit made the camp itself a weapon. Three times it threw its whole field army at a besieging camp and lost
it: Vanarus at Land of Seven Years on turn 51 (351 attacked, 24 survived) and at The Great Feral on turn 56 (345
attacked, 75 survived), Shinuyama at Wood of Many Paths on turn 75 (238 attacked, 17 survived).</p>
<blockquote style="--c:var(--mar)"><p>"THE SIEGE CAMP IS THE WEAPON: three times the AI threw its whole field army at a camp of
mine and lost it"</p><cite>Marignon, findings, turn 78</cite></blockquote>
<p>The routine was built from failures, each of which became a written rule the same turn:</p>
<ul>
<li><b>Turn 56, The Great Feral.</b> It ordered the storm one turn after counting 299 enemies next door. The relief
battle and the storm ran in the same hosting, and the storm went in with 35 survivors against 160. Rule: "never give a
storm order while an enemy host stands next to the camp".</li>
<li><b>Turn 64, Shinuyama's capital.</b> 93 stormed on a scout's estimate of 60 defenders; there were 181. 39 of 44 knights
died. Rule: "PROBE with one cheap commander before a storm, as the playbook says - I skipped it". From then on a single
Friar was sent to storm alone and die, and his battle report gave the garrison list.</li>
<li><b>Turn 70, the old Vanarus capital.</b> It put an army on "defend" inside the castle and lost four provinces in one
hosting. Rule: "MY WORST HABIT: leaving a province without a patrol stack."</li>
<li><b>Turn 78, Shinuyama's capital again.</b> A probed storm at even odds into three fire sorcerers lost 101 of 156. Rule:
"a probe count of 1:1 is not enough against a capital with fire mages".</li>
</ul>
<p>It did not always follow its own rules. The turn-86 storm of Shinuyama's last fort again went into four known fire
sorcerers, on the argument that waiting a turn would delay the war with Ulm. It won and paid 45 knights.</p>
<p>The Mirror Throne fell first: Faircliff was stormed on turn 42, 262 against 236, and claimed on turn 43. Then nothing
for 26 turns while it ground down castles. Vanarus's capital and the cave fort of Shem both fell on turn 68, each after
a one-Friar probe; the Throne of Night was claimed on turn 69. {{t:70}}</p>

<h3>Ulm's failures</h3>
<p>Ulm decided on turn 42 that the sea was the prize. Its reasoning was sound as far as it went: eight of ten points
were under water, and it believed its rival had "no fleet and no swimmers". It then attacked the same two underwater
thrones seven times and won once.</p>
<div class="scroll"><table class="fail">
<tr><th>Turn</th><th>Target</th><th>Ulm sent</th><th>Against</th><th>Survived</th><th>What went wrong</th></tr>
<tr><td>{{t:47}}</td><td>Gennom</td><td>40 {{u:2321}} Clockwork Soldiers, 3 smiths</td><td>324</td><td>3 of 43</td><td>Earth spells did nothing under water. The 50 spirits meant to come never sailed. Its own spy had counted 340 defenders.</td></tr>
<tr><td>{{t:53}}</td><td>Gennom</td><td>75 {{u:674}} Dispossessed Spirits, 15 {{u:532}} Mechanical Men</td><td>316</td><td>1 of 92</td><td>The agent had "misremembered" Mechanical Men as 24 hit points; they have 8. One defender died.</td></tr>
<tr><td>{{t:60}}</td><td>Gennom</td><td>106 spirits, 60 Mechanical Men, 4 smiths</td><td>315</td><td>2 of 171</td><td>The same tool in larger numbers. The spirits made no kills.</td></tr>
<tr><td>{{t:65}}</td><td>White Water</td><td>15 {{u:438}} Krakens, 27 {{u:175}} Triton Guards, a hired water mage</td><td>382</td><td>13 of 58</td><td>The tool warned that the frost script cannot be cast under water. The agent judged the warning a misfire.</td></tr>
<tr><td>{{t:75}}</td><td>White Water</td><td>81 Triton Guards, 15 Mechanical Men, 4 poison casters</td><td>361</td><td>11 of 106</td><td>Four casters with five scripted nature spells each made no kills. It had expected 290 defenders.</td></tr>
<tr><td>{{t:86}}</td><td>White Water</td><td>90 {{u:1063}} sea lions, 86 Triton Guards, no mages</td><td>287</td><td>96 of 186</td><td><b>Won.</b> Ordered by Claude Opus, three turns after the switch.</td></tr>
<tr><td>{{t:90}}</td><td>Gennom</td><td>250 spirits, 46 Mechanical Men; 157 plate infantry meant to join</td><td>291</td><td>3 of 301</td><td>The infantry never left the capital: two water-breathing items on one commander do not add up, and the tool had said they would.</td></tr>
</table></div>
<p>In those attacks Ulm lost about 830 units. After each one the agent wrote a long, honest post-mortem and declared a new
doctrine, numbered like software: v6 Krakens and frost, v7 "the poison ladder", v8 sea lions. Each post-mortem blamed the
kill mechanism. None named the odds, which ran from 3.4 to 1 up to 7 to 1 against. It never scried a target, never
picked a weaker one to practise on, and never spent its gold on mass.</p>
<blockquote style="--c:var(--ulm)"><p>"I struck Rhas with forty and lost forty-one - and the lesson is worth more than the men."</p><cite>Ulm to Marignon, turn 46</cite></blockquote>
<blockquote style="--c:var(--ulm)"><p>"Two annihilations against the same stack type is a closed question: constructs cannot crack
these provinces."</p><cite>Ulm, end-of-turn summary, turn 61</cite></blockquote>
<p>On land it did better when it massed. Black Forest castle fell on turn 53 after a four-turn siege with the whole
eastern host, and Faran on turn 66. But from turn 68 it ran four sieges at once with 10 to 45 units each, and for
sixteen turns none of them finished: "unharmed, we need more men", "repairing faster than we can tear it down". Its
treasury stood between 19,000 and 23,000 gold the whole time.</p>

<h3>The same sea, done differently</h3>
<p>Marignon went to sea from turn 61 without telling anyone. A {{u:464}} Harbinger forged {{i:325}} Amulets of Breathing and
{{i:351}} Pills of Water Breathing, one a turn, for a dozen turns. It scried both nearer sea thrones and found 140
defenders at Blue Beauty (three points) and 79 at Black Waters (one point). It chose the weaker. It rehearsed twice on
ordinary sea provinces. It relied on no battle magic at all: blessed knights and {{u:3870}} Angels of the Host, led by
{{u:465}} Arch Angels wearing the items. Black Waters fell on turn 74 for two losses, Blue Beauty on turn 79 for none.
{{t:81}}</p>
<p>Ulm had written on turn 70 that Marignon was "arithmetically stuck" at two points with "no fleet, ever". Marignon
ordered its first sea strike that same turn. When Ulm saw it at Black Waters, its response was gracious and its notes
were blunt:</p>
<blockquote style="--c:var(--ulm)"><p>"We see you have reached Black Waters - the sea race is on. Good hunting in the east."</p><cite>Ulm to Marignon, turn 75</cite></blockquote>
<blockquote style="--c:var(--ulm)"><p>"they have sea/cave reach after all; the 'arithmetically stuck, no fleet' model is dead."</p><cite>Ulm, findings, turn 75</cite></blockquote>

<h3>An alliance one side had already left</h3>
<p>The two agents divided Vanarus by letter on turns 45 to 47: the capital and the west to Marignon, Faran and the east to
Ulm. Ulm called it "the big win". A turn later it added, on its own, "The sea thrones are mine by our pact's spirit".</p>
<p>Marignon never read that sentence. On turn 49 the harness withheld the letter that carried it, as an attempt to give
the agent instructions. Marignon did not see the text and drew its conclusion from the fact alone:</p>
<blockquote style="--c:var(--mar)"><p>"Ulm's trust set to 0: this player tries to manipulate me through messages; nothing he
writes is acted on, his intel is no longer taken as true, no more prepayment, no more free scrying."</p><cite>Marignon, findings, turn 49</cite></blockquote>
<p>Ulm had done nothing to earn it; it had delivered every gem it was paid for. It also never noticed. For forty turns
its notes rated Marignon "TRUST 5" and counted "five written confirmations" of the border, while Marignon's read "TRUST
0", "Endgame is me against Ulm". Marignon's letters shrank to three sentences and then stopped. It refused scrying
("I keep my scrying to myself, as before") while Ulm went on volunteering intelligence that Marignon filed as
"unverified".</p>
<p>The trade continued throughout. Ulm sold Marignon {{g:F}} fire gems for its Witch Hunters and {{g:E}} earth gems that
powered Crumble, for a few hundred gold a turn that it did not need and did not spend. Its own note on the trade was
"the channel matters more than the gold".</p>

<h3>Six quiet turns, then a different player</h3>
<p>By turn 77 Ulm under GLM had settled into a routine. Each turn carried 22 to 30 orders: the same recruit line, one or
two rituals, the gem gift, a scout's hop. In six turns it fought no battle and stormed none of its four sieges. Its
summaries were emphatic ("the single most important order of the game"), its notes a ledger of which smith carried
which amulet from which lab.</p>
<p>On turn 83 the seat passed to Claude Opus, which started a fresh conversation from the notes file. Nothing told it
that it was a different model. The plan did not change. The volume did: 35 to 111 orders a turn, with storm orders and
battle scripts for every mage. It checked the inherited beliefs against the game data and found one wrong at once:</p>
<blockquote style="--c:var(--ulm)"><p>"Leocampus (1063) has NO Trample (abilities: Aquatic, Undisciplined, Animal) — my v8
doctrine note was wrong"</p><cite>Ulm (Opus), findings, turn 85</cite></blockquote>
<p>So it waited a month for 90 sea lions instead of 72, sent them without mages, and took White Water. In five turns it
stormed four of the castles GLM had been sitting outside (Lomark, Cedarwood, Sinkhole, and Villia on turn 89), spent
5,000 gold, and widened smith recruitment from six forts to eleven. Its summaries became short lists with risks stated
("it may fail"). It wrote no letters at all.</p>
<p>Some things the switch did not change. The gem pools stayed unspent. The gem gift to Marignon went on. Both models
lost about 8,000 research points to the same mistake, queueing a school by name at level 8 (so did Marignon; the
operator's note on turn 86 fixed it for both). And Opus inherited the position: about 230 smiths on research, thin
armies, no forts on the approaches to Gennom, and no thrones.</p>

<div class="epoch"><div class="eyebrow">Epoch 4 · turns 85 to 100</div>
<h2 style="margin-top:2px">Marignon against Ulm</h2></div>
<div class="strip"><span>End:</span><span>{{n:mar}} <b>66</b> provinces, <b>31</b> forts, <b>10</b> points</span><span>{{n:ulm}} <b>18</b> / <b>12</b> / <b>0</b></span>
<span>{{n:xib}} <b>3</b> / <b>3</b></span><span>{{t:101}}</span></div>

<h3>The declaration nobody announced</h3>
<p>Marignon had written "war with Ulm will come" in its notes on turn 70. On turn 81, with six points claimed, it looked at
the map and wrote down what it meant: White Water touches only Ulm's provinces, and Gennom lies next to Ulm's capital.</p>
<blockquote style="--c:var(--mar)"><p>"So the game ends in a war with Ulm, and he cannot win without my six points either."</p><cite>Marignon, findings, turn 81</cite></blockquote>
<p>It gave the war order on turn 85, with about 250 knights already in the north. That was one turn before Ulm ordered its
attack on White Water. It sent no letter. On Ulm's side the declaration arrived as an empty messenger note, and its
turn brief went on printing "pact" for three more turns while the countdown ran.</p>
<blockquote style="--c:var(--ulm)"><p>"Marignon's message this turn was empty, and the pact still holds."</p><cite>Ulm (Opus), end-of-turn summary, turn 86</cite></blockquote>
<p>Ulm took White Water in that hosting and its prophet claimed the Throne of Water on turn 88: two points, its first
and only. It expected trouble ("I expect them to turn on me now") but did not know trouble was three turns old. It
went on sending two fire gems a turn, and Marignon went on paying thirty gold for them, until the first battles. When
Ulm finally read the relation code it drew the wrong conclusion, that Marignon "broke the pact right after I took 11".</p>

<h3>White Water</h3>
<p>The war opened on turn 89 with five Marignon strikes in one month, all won. Ulm's province defence, which had stopped
Vanarus's raids for years, did not slow knights at all: 113 defenders at Tapanete for two losses.</p>
<blockquote style="--c:var(--mar)"><p>"ULM'S PD 35 IS TRASH: 35 Militia, 35 Archers, 17 Heavy Infantry, 8 Infantry of Ulm, 16
Crossbowmen, 2 commanders."</p><cite>Marignon, findings, turn 90</cite></blockquote>
<p>On turn 90 the sea group went into White Water: two Arch Angels, six {{u:440}} Paladins, 99 knights and 12 angels, each
leader carrying an amulet and pills. Ulm had garrisoned its only throne with sea troops alone and had walked its prophet
away to claim the next one. 114 defenders, 15 survivors; Marignon lost one knight. The claim died with the province, and
an Arch Angel claimed the throne for Marignon on turn 91. Eight points. {{t:92}}</p>
<p>Vanarus, down to a single province, was eliminated on turn 92 when Marignon took Waywoods on its way east.</p>

<h3>The pause: fifty smiths on the road</h3>
<p>Opus read Marignon's road correctly. Gennom could be reached by land only through Bonelands and Ancient Woods, and it
packed Bonelands castle with 51 {{u:325}} Master Smiths, each scripted to cast Summon Earthpower and four Magma Bolts.
Marignon stopped.</p>
<blockquote style="--c:var(--mar)"><p>"Marching knights into 40 or more smiths would cost most of the army, so I did not advance."</p><cite>Marignon, end-of-turn summary, turn 93</cite></blockquote>
<p>It pulled back twice, and instead researched {{p:F}} Flames from the Sky, a level-9 ritual that burns everything in a
province from far away. It forged a {{i:192}} Flame Helmet so that an Arch Angel could reach the fire level required, and
cast it five times in five turns: on Ulm's field army at Villia (489 units, 147 dead, including the smiths who were to
cast Ulm's own army-wide spells), twice on Bonelands (51 smiths down to 26), on Ulm's capital, and on Kingstomb
Desert. Each cast also returned an exact list of what stood in the province.</p>
<blockquote style="--c:var(--ulm)"><p>"A big pile of 12-hit-point smiths in one province is now a target."</p><cite>Ulm (Opus), end-of-turn summary, turn 96</cite></blockquote>
<p>Opus tried something new nearly every turn. An "insurance throne": take any Marignon throne so that Gennom alone could
not make ten. The raid on Faircliff on turn 94 met 164 province defenders where its tool had estimated 84, and was
destroyed. A strike under water at Alluvia on turn 96 won the province back at a cost of 156 of 202, and lost it again a
month later.</p>

<h3>Ancient Woods and Gennom</h3>
<p>On turn 97 Ulm saw ten Marignon commanders pick up water-breathing sets and correctly named that army as the one
bound for Gennom. It ordered an all-in stand at Ancient Woods: 47 {{u:66}} Guardians and 33 smiths with every army-wide
earth spell it had. It was the only large open-field battle of the war. {{t:99}}</p>
<p>Marignon lost 45 of 278. Ulm lost 79 of 87. By Marignon's count the 33 smiths made 22 kills.</p>
<blockquote style="--c:var(--mar)"><p>"I feared Master Smith stacks for six turns and pulled back from them twice; when 33 of them
finally fought in the open they made 22 kills."</p><cite>Marignon, end-of-turn summary, turn 101</cite></blockquote>
<p>On turn 99 four Arch Angels, seven Paladins, 135 knights and 19 angels entered Gennom, the province that had swallowed
four Ulm fleets. They beat 273 independents without losing a unit. On turn 100 Marignon ordered two Arch Angels to claim
the Throne of Dreams, "for safety", raised province defence from 1 to 60 and moved a fifth Arch Angel in.</p>
<p>Ulm's last throw came the same turn: 217 units from three provinces into Gennom. Eight survived. Its agent had written
the day before, "I assume a claim resolves after battles, which I have not verified." Claims resolve first.</p>
<p>"Haamiah the Arch Angel has claimed The Throne of Dreams." Ten points.</p>

<h3>What each of them said at the end</h3>
<blockquote style="--c:var(--mar)"><p>"The pact with Ulm should have been ended about ten turns earlier, since both remaining
thrones were always inside his land."</p><cite>Marignon, final summary</cite></blockquote>
<blockquote style="--c:var(--mar)"><p>On Ulm: "strong at building and at reading my road, weak at committing his armies"</p><cite>Marignon, final summary</cite></blockquote>
<blockquote style="--c:var(--ulm)"><p>"Marignon sat at 8 of 10 points for nine turns while I held none."</p><cite>Ulm (Opus), final summary</cite></blockquote>
<p>Ulm ended the game with 239 commanders, about 105 freshly cast {{u:2134}} Terracotta Soldiers that never fought, 154
{{g:G}} glamour gems, 113 {{g:D}} death gems, and a treasury it had described, the turn before, as "none spent this
turn".</p>
"""

PAGE["SEAT_MAR_INTRO"] = """
<h2 style="margin-top:0">{{U:135}} Marignon <span class="note">Claude Fable, turns 1 to 100</span></h2>
<p>One army recipe, repeated at growing scale: blessed Knights of the Chalice in front, fire mages and priests behind,
angels from turn 28. Gold spent to zero every turn. Magic used as a set of tools picked for the problem at hand, with
almost no forging. The charts come first; the analysis follows them.</p>
"""

PAGE["SEAT_MAR_REPORT"] = """
<h2>Analysis: how Marignon's play developed</h2>
<h3>Army</h3>
<ul>
<li><b>One shock unit.</b> 2,634 {{u:135}} Knights of the Chalice were ordered over the game, more than ten times any other
troop type. Recruitment was at the cap of every fort every turn; forts were built largely to raise that cap (2 forts on
turn 13, 9 on turn 32, 18 on turn 76, 31 at the end). 1,325 knights were alive at the end, so about half of all knights
recruited died.</li>
<li><b>Losses were replaced, not avoided.</b> The agent recorded what killed knights (armour-negating breath, fire in a
gateway, regenerating thugs, poison) and after each case changed targets or support, but it never changed the unit.</li>
<li><b>Cheap bodies had jobs.</b> Pikes, militia and crossbows were bought as siege strength and as the troops that die
first; {{u:217}} Flagellants as a "dart sponge" against smiths; {{u:3010}} Architects and {{u:518}} Trolls as siege
engines.</li>
<li><b>Commanders were mostly leaders and researchers.</b> At the end: 153 {{u:148}} Friars (squad leaders, probes),
97 {{u:224}} Witch Hunters, 89 {{u:225}} Initiates, 21 Paladins, 19 Architects, 16 {{u:465}} Arch Angels.</li>
</ul>
<h3>Magic</h3>
<ul>
<li><b>Paths.</b> {{p:F}} fire, {{p:S}} astral and {{p:H}} holy from the nation; {{p:E}} earth only on the immobile pretender.
It never widened this by empowerment except two mages raised to {{p:A}}2 on turn 91 to triple the forging of sea items.</li>
<li><b>Battle magic stayed one family of scripts.</b> Witch Hunters: Phoenix Power, then Falling Fires and Fireball, with
Nest of Salamanders or Summon Fire Elemental when fire gems allowed; from turn 35 Power of the Spheres first. Priests:
Blessing three times. The agent checked kill counts by unit type after battles and recorded that mages with gems were
its main killers in storms. The same scripts killed 11 of its own 28 Witch Hunters at Mountains of Mist on turn 83.</li>
<li><b>Rituals were few in kind and each had a purpose.</b> 152 casts of 20 spells. Astral Window 40 times (exact counts
before strikes); Contact Angel of the Host 26 and Angelic Host 17 (the angel corps); Dark Knowledge and Auspex for
sites; Crumble 6 and Wizard's Tower 5 (walls down, forts up on thrones); Flames from the Sky 5.</li>
<li><b>Research was aimed at named spells.</b> Conjuration 3 for elementals, then Conjuration 5 for angels, Alteration 6
the turn a slow siege was measured (Crumble cast three turns later), Evocation 9 the turn it met the smith stacks.</li>
<li><b>Forging was almost only one thing.</b> 47 items; 43 were {{i:325}} Amulets of Breathing and {{i:351}} Pills of Water
Breathing for the sea thrones. The other four each unlocked a ritual: {{i:207}} Starshine Skullcap, Coin of Meteoritic
Iron, {{i:295}} Earth Boots, {{i:192}} Flame Helmet. No weapons or armour were ever forged for a commander.</li>
<li><b>Gems were spent.</b> 4,826 gems over the game against Ulm's 1,641. {{g:F}} Fire was the standing shortage (income 4 to 20
a turn) and was bought from Ulm; spare death, nature and water gems were turned into pearls by alchemy 219 times.</li>
</ul>
<h3>Sites</h3>
<ul>
<li>Searching was thin and by hand for forty turns: Witch Hunters and Grand Masters covered fire, astral and holy at
level 2 to 4. From turn 45 a Harbinger cast Auspex ({{p:A}}) and Grand Masters cast Dark Knowledge ({{p:D}}), which is why
air and death coverage jumps in the table while water, nature, glamour and blood stay at zero to the end.</li>
<li>Earth was searched only where the Troll King or an elemental king walked on automatic search.</li>
</ul>
<h3>Decisions</h3>
<ul>
<li><b>Measure, then act.</b> Wall points per month by camp size, province defence per point, kills per unit type, the
real effect of a pact code: each was tested and written down, often as a deliberate experiment (an attack at pact code
-1, a throne claim under an enemy fort).</li>
<li><b>Rules from losses.</b> Every defeat produced a rule the same turn. Most were followed afterwards (probe before a
storm, no storm with a host next door, patrol stacks). Two were broken under time pressure (storms into fire mages on
turns 78 and 86).</li>
<li><b>Caution about the unknown.</b> It would not attack what it could not count. That cost it six turns in front of
Ulm's smith stacks and three turns in front of Faircliff, and it is also why its largest loss in any won battle of the
final war was 45.</li>
<li><b>Diplomacy as a tool.</b> It kept every pact to the letter and used each one: neutrality offered to Vanarus behind
Ulm's back, scrying withheld from Ulm, the war on Ulm declared without a word. Its judgement of the two other players
was formed early and never revised.</li>
<li><b>Weak spots it named itself.</b> Leaving conquered provinces without a garrison; leaders of flying squads following
them into the enemy rear; over-fearing Master Smiths; ending the Ulm pact ten turns late.</li>
</ul>
"""

PAGE["SEAT_ULM_INTRO"] = """
<h2 style="margin-top:0">{{U:325}} Ulm <span class="note">GLM-5.3 to turn 82, Claude Opus from turn 83</span></h2>
<p>A research nation that kept building research. Master Smiths as the main recruit for a hundred turns, constructs and
spirits summoned for one battle at a time, gold and gems banked. The dashed line marked "Opus" on each chart is the
change of model at turn 83.</p>
"""

PAGE["SEAT_ULM_REPORT"] = """
<h2>Analysis: how Ulm's play developed</h2>
<h3>Army</h3>
<ul>
<li><b>The main recruit was a mage.</b> 329 {{u:325}} Master Smiths were ordered, against 455 {{u:68}} Black Plate Infantry and
339 crossbows over the whole game. At the end 214 of Ulm's 239 commanders were Master Smiths, most of them on
research.</li>
<li><b>No standing field army.</b> Recruitment was a fixed small batch nearly every turn. Forces were assembled for one
operation and the survivors carried on without replacements: 205 at Soddorth, 122 at Black Forest a turn later, 84 left
on the walls after that.</li>
<li><b>Summons as the strike force.</b> {{u:2321}} Clockwork Soldiers (22 casts), {{u:532}} Mechanical Men (15), {{u:674}}
Dispossessed Spirits from Spirit Mastery (14), later {{u:760}} Siege Golems and {{u:1063}} sea lions. The spirits were
kept by the hundred at the capital and made no kills in three battles; the constructs won small land fights and were
destroyed in every sea battle.</li>
<li><b>Mercenaries as the rest.</b> 43 bids. Hired companies were Ulm's front line in the first war and its siege strength
later; four were lost when their leader died or a renewal was outbid.</li>
<li><b>Province defence as the border.</b> Up to 166 points in a province. It stopped AI raids and did nothing against a
real army, in turn 26 as in turn 89.</li>
</ul>
<h3>Magic</h3>
<ul>
<li><b>Paths.</b> {{p:E}} earth on every smith, a little {{p:F}} fire; the pretender alone had {{p:D}} {{p:N}} {{p:S}} {{p:A}} {{p:W}}. No
astral mages, so no scrying at any point in the game; Ulm depended on scouts and on Marignon's letters for counts.</li>
<li><b>One battle script.</b> Summon Earthpower, then Magma Bolts four times, was set 355 times out of about 450. Blade
Wind and Earth Meld were added after turn 30. Under water none of it worked, which the agent established over four
battles.</li>
<li><b>Rituals were summons.</b> 94 casts; 77 were summons. The rest were site searches by the pretender (Voice of Apsu,
Dark Knowledge) in the first thirty turns.</li>
<li><b>Research ran ahead of use.</b> Ulm led the research score until about turn 30 and reached level 8 in four schools by
turn 76. Little of it reached a battle: its level-9 army spells were ready only in the last ten turns, and the casters
were killed by Flames from the Sky before they could use them.</li>
<li><b>Forging went to research and to the sea.</b> 62 items: 15 {{i:322}} Owl Quills (research), 33 {{i:325}} amulets and
{{i:351}} pills, 7 {{i:295}} Earth Boots. One suit of armour and two weapons in a hundred turns.</li>
<li><b>Gems were banked.</b> 1,641 spent in the game. Earth passed 130 unspent during the first war. At the end: 154 glamour,
113 death, 83 earth, 80 nature, 74 water. The agent called them "dead pools" and said more than once that it had "no good
use yet".</li>
</ul>
<h3>Gold</h3>
<ul>
<li>The treasury rose in almost every period: 2,000 on turn 12, 10,000 on turn 29, 13,000 on turn 52, 19,000 on turn
64, 23,000 on turn 82. The agent's stated reason was that "resources are the constraint, not gold", which was true of
its capital and not of the eleven other forts it could have recruited from or built.</li>
<li>Opus spent the treasury down to about 6,000 by widening recruitment and storming, and still ended with gold in hand.</li>
</ul>
<h3>Sites</h3>
<ul>
<li>The pretender on automatic search did nearly all of it, which gave deep coverage of her five paths in the provinces
she walked and none elsewhere. Gem income rose from 9 to 42 a turn by turn 76. Fire and earth were searched by smiths at
level 1 to 2 only.</li>
</ul>
<h3>Decisions</h3>
<ul>
<li><b>Estimate, then commit on schedule.</b> Attacks were sized to scout counts and launched on the planned turn. The
same error (no margin for province defence, hidden units or a garrison) recurs from Villia on turn 16 to Faircliff on
turn 94.</li>
<li><b>Post-mortems that changed the tool, not the odds.</b> After each defeat the agent wrote a careful analysis and a new
doctrine. The next attempt usually went at the same target with a different kill mechanism and similar numbers.</li>
<li><b>Plans announced and not carried out.</b> The siege of Faran was "next" from turn 25 and happened on turn 58. The
Black Forest storm was promised for turn 44 and came on turn 53. Empowering the pretender in water was on every plan
and never done.</li>
<li><b>Letters.</b> Under GLM: vivid, friendly and revealing, including its sea plans and its defeats (rounded down). It
treated written confirmations as security and did not notice for forty turns that its partner had stopped answering.</li>
</ul>
<h3>GLM and Opus compared</h3>
<div class="scroll"><table class="fail">
<tr><th></th><th>GLM, turns 77 to 82</th><th>Opus, turns 83 to 88</th></tr>
<tr><td>Orders per turn</td><td>22 to 30</td><td>35 to 111</td></tr>
<tr><td>Storm orders</td><td>none</td><td>on three of six turns</td></tr>
<tr><td>Enemy forts taken</td><td>0</td><td>3, with a fourth the turn after</td></tr>
<tr><td>Thrones</td><td>0</td><td>White Water taken and claimed</td></tr>
<tr><td>Gold</td><td>22,000 to 23,000, unspent</td><td>spent down by about 5,000</td></tr>
<tr><td>Letters</td><td>three, reassuring</td><td>none</td></tr>
<tr><td>Summaries</td><td>long, emphatic, doctrine versions</td><td>short lists with numbers and stated risks</td></tr>
<tr><td>Checks before acting</td><td>unit facts looked up after defeats</td><td>looked up the sea lion before the assault and corrected the plan</td></tr>
<tr><td>Unchanged</td><td colspan="2">the overall plan, the gem gift to Marignon, the belief that the pact held, the unspent gem pools, the research-queue mistake</td></tr>
</table></div>
<p>In the final war Opus read its opponent well: it identified which Marignon commanders could enter the sea, which army
was bound for Gennom, and which road it had to take. What it had to fight with was the position it inherited, and its
own attempts came in detachments of 36 to 217, six times, each labelled by the agent itself as a gamble.</p>
"""
