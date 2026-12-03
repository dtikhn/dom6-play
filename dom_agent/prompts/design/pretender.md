# Judging a design

The design points buy five things, and each point goes to only one of them.

## What the points buy

- **Scales.** They act in every province under your dominion for the whole
  game (game manual 4.1.5.1, Scales, says what each one does). A good scale pays every
  turn; a bad scale costs every turn. Points taken from scales are the most
  expensive points in a long game and the cheapest in a short one. Check
  the nation's and the form's scale limits in `pretender options`.
- **Dominion strength.** It sets how fast your dominion spreads and how much
  a province can hold, and it sets the holy limit: the sacred units a
  province can recruit in one month are the god's dominion strength plus
  one per five temples the nation has (6.40; game manual 5.1.1.1), in every
  province that recruits them. A nation that will live on sacred troops needs it high; a
  nation without them needs only enough not to be pushed out by its
  neighbours' dominion.
- **Magic paths.** They do three jobs at once: the bless (below), what the
  god itself can cast, forge and find, and which divine spells the nation's
  priests get (game manual 4.1.3). The paths worth most are those the
  nation's own mages lack or hold only at low level: one god can open a
  whole line of rituals, items and site searches. A path the nation already
  has in every fort is worth least.
- **The physical form.** A form is a price, a set of starting paths, a
  starting dominion and a body. Starting paths are a discount on the paths
  you want. A strong body matters only if the god will fight, and only if
  it is awake early enough for that to matter. Immobile forms start with
  high dominion; they cannot walk to a throne or to a battle. Some forms
  have two shapes: `static unit <id>` lists `Shape Changer: <other shape>`
  among the abilities. Look up both. A dragon starts the game as a wizard
  and becomes the dragon only when the player orders it (`order
  change_shape`, in effect the turn after), the two shapes differ in hit
  points, protection, weapons and item slots, and a shape can cast worse
  than the other. If you pick such a form, say in the note which shape does
  which job and when to change.
- **The awakening.** Awake costs nothing extra and gives a commander from
  turn 1: an expander, a researcher, a site searcher. Dormant gives 150
  points and a god after about a year; imprisoned gives 350 and a god after
  about three. Until then the nation has no pretender on the map and its
  incarnate bless effects are off.

## The bless

A bless falls on sacred units only (the dom manual's bless rule, below). So
judge it by the units that carry it:

- **How many sacred units will the nation field, and how good are they
  before the bless?** `pretender sacred` and the `sacred` block of
  `pretender options` list them with where they come from; `static unit
  <id>` shows the body. Sacred troops recruited in every fort, or cheap
  ones recruited in numbers, make every bless point count many times.
  Capital-only sacreds are capped by the capital's holy limit each month. A nation
  whose only sacred units are priests and a few commanders gets almost
  nothing from a bless: spend its points elsewhere and say so in the note.
- **What does the unit lack?** A bless is worth most where it covers a
  weakness or doubles a strength: protection or defence for a hard hitter
  that dies, attack for a tough unit that does not kill, resistances
  against the damage the unit will meet, reinvigoration for heavy armour
  that tires.
- **Small effects against one big one.** Effects of 5 bless points or more
  are incarnate: they work only while the god is awake and alive. With a
  dormant or imprisoned god they are missing for the first year or three,
  exactly when sacred troops expand. Effects under 5 points work from
  turn 1 whatever the god does. Stackable effects can be taken several
  times. A design that puts everything into one incarnate effect and then
  sleeps its god for three years has paid for a bless it cannot use in
  the opening.
- **Who casts it.** A priest must cast the blessing in each battle. Every
  army with sacreds needs one; count the nation's cheap priests. Passive
  effects need no blessing.
- **Bless points are not design points.** They come free with path levels
  above 1 (plus a nation's bonus), so high paths bought for the bless also
  give a strong caster, and paths bought for casting also give a bless.
  Unspent bless points are lost; `pretender check` notes them.

## Reading the game you are told about

- **Length and opponents.** Against computer players and in a long game,
  scales and a broad god pay back; in a short or crowded game, early
  strength (an awake god, a bless that works from turn 1) decides.
- **Thrones.** If thrones win the game, something must claim them: the
  pretender, the prophet or a level-3 priest. An immobile or imprisoned god
  claims nothing for a long time.
- **Water, caves, special terrain.** Check what the nation and the form can
  enter before the plan depends on it.

## Before you build

Read the design as the player will meet it on turn 1: what can be recruited
in the capital this turn, what the first ten turns of expansion are made of,
when the god arrives, and what the bless does on that day and on the day the
god wakes. If the answer to "what is this nation's army in the first year"
is not in the design, change the design.
