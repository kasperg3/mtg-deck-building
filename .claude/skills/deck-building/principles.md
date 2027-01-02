# Deck-building principles

What makes a set of swaps a better deck rather than ten defensible
one-for-ones. Written from mistakes made in this repo; the examples are the
decks in `decks/`. Read before *choosing* cards: for a review, a new deck or
an upgrade comparison. A swap the user named needs only **Rules for cuts**,
to tell them what it costs.

A "package" below is any set of swaps decided together: a round of tuning,
a new deck's list, or one direction on a comparison page.

## A deck is a plan: an engine *and* a way to win

Judge a package by what it does once all its cards are on the table, not by
whether each cut is fair. An engine produces advantage; it doesn't end the
game. A package that only makes the engine run better can still lose to a
deck that just has bigger threats, so ask both: does the engine run, and how
does the game end?

Keep a ledger for the deck **before** choosing cards, and again after the
swaps. `python3 tools/deck_stats.py "<Deck>" --cards` prints every card's
rules text to fill it from. Four columns:

- **Enablers**: cards that make the engine fire. Extra land drops for a
  landfall deck, sacrifice outlets for a death-trigger deck, counter sources
  for a counters deck, mana, recursion.
- **Payoffs**: cards that turn those triggers into advantage.
- **Support**: what keeps the engine alive. Protection, evasion, card
  selection.
- **Finishers (win conditions)**: cards that turn the advantage into a won
  game, grouped into **routes** (combat, drain, mill, …).

A column that is the deck's plan will be far over the usual target (twelve
land enablers in a landfall deck). That is the engine, not a surplus.

### What counts as a finisher

Use this rule so counts are comparable between decks. Count nonland cards
outside the command zone that can end a game on their own:

- **Threat:** a creature with 5+ power, or one that grows there by itself
  (Lily Bowen, Managorger Hydra, Forgotten Ancient), that also has evasion
  (flying, trample, menace, can't be blocked) or is hard to answer
  (indestructible, ward, returns when it dies). Any creature with 7+ power
  counts regardless. Self-sacrificing Saga creatures don't count.
- **Team closer:** team-wide evasion or double strike (Herald of Secret
  Streams, Chocobo Knights), repeated team pumps (Wakka, Mazirek, Felidar
  Retreat), extra combats (Moraug), a scaling one-shot team pump (Biomass
  Mutation), or an army maker that makes two or more bodies, or a 4+ power
  body, per trigger (Rampaging Baloths, Scute Swarm). One 1/1 or 2/2 per
  trigger doesn't count.
- **Drain or burn:** repeatable damage or life loss to each opponent
  (Sabotender, Mayhem Devil) or scaling X damage (Walking Ballista).
- **Mill:** a repeatable mill engine, in a deck whose plan mills.
- **Alternative win:** a card that wins outright on a condition the deck
  meets in normal play (Simic Ascendancy in a +1/+1 counter deck).

Support that only makes another card a finisher (a counter doubler, a
single-target pump, evasion for one creature) doesn't count.

**Target: 5–8 finishers across at least two routes in a 100-card deck, 3–5
across two routes in a 60-card Oathbreaker deck** (opponents start at 20
life there, so a smaller threat closes).

### Rules for finishers

Counter Blitz's Cheer Every Turn upgrade fixed the engine but cut Sin,
Summon: Magus Sisters and Forgotten Ancient for cheap evasive 1/1s. The deck
then depended on three cards to close, so two removal spells left it
attacking with small creatures. From that:

1. **Count finishers before and after.** A package shouldn't end with fewer
   than it started with unless you can say why (a stronger single route
   replaces two weak ones; the deck was over target).
2. **A cut finisher needs a replacement finisher**, or the count must stay
   at target. "It's slow" or "it's expensive" is not enough to cut the top
   end; cut a durdly utility card instead.
3. **The finisher must use the engine, not compete with it.** Sin grows by
   removing counters from your own creatures, which turns off Herald
   (unblockable only with +1/+1 counters). Forgotten Ancient *hands out*
   counters, so it feeds the same finishers. Prefer the second kind.
4. **Don't stack one finisher type.** Three team-evasion enchantments are
   one route that dies to one enchantment wipe. Mix a resilient single
   threat, a team-wide closer and, where the colours allow, a non-combat
   route.
5. **Write how it wins**, naming the finishers and the board you need
   ("Herald plus three creatures with counters"). If you can't write that
   sentence, the package has no plan.

### Rules for the package

1. **Buy the thin column.** Landing Party had ten landfall payoffs and one
   card that plays an extra land, so the payoffs fired once a turn. Five
   *more* payoffs changed nothing; it had to buy land drops. If one column is
   at 8+ and the other at 1, more of the fat column is win-more.
2. **Ask what the command zone needs and whether the package supplies it.**
   Spock needs the top card to be known, needs to survive, and needs to
   connect; the stock list gave him none of the three. Tamiyo needs two
   creatures that get through by turn four, and to survive being attacked.
3. **Cards that fill two columns are the best slots.** Mole Man, Moloid
   Master is a land-drop enabler *and* a landfall payoff.
4. **Check the package against itself.** Whispersilk Cloak grants shroud,
   which locks out your own Aqueous Form; Swiftfoot Boots (hexproof) was
   correct.
5. **Say how it loses.** If the deck folds when the commander is answered
   twice, or when its one or two finishers are removed, tell the user.
6. **Engine cards don't outrank finishers.** Between another payoff for an
   engine that already works and keeping a finisher, keep the finisher.
7. **Protection is two different things.** Hexproof, ward and "can't cast
   spells during your turn" answer *spells*. They do nothing against
   *attackers*, which is how a planeswalker usually dies: that takes
   blockers that stay untapped (vigilance, creatures that don't attack),
   effects that tax or stop attacks on **planeswalkers** (many say only
   "can't attack you": read the card), fogs, or removal. Count the two
   separately.

### Rules for cuts

1. **A cut can weaken the cards that stay.** World Shaper runs 15 cards that
   can only fetch basic lands, wanting about 22 basics from the 14 in the
   deck. Cutting a Forest would have made every one of them worse; Llanowar
   Wastes, which none of them can find, was the right slot. Before you pick
   a cut, ask what in the deck **searches for it, counts it, or names its
   type** ("basic land", "Forest card", "Vulcan"), and whether it is an
   **enabler or payoff of an engine** the deck runs. `tools/swap.py
   --dry-run` prints what it finds of this; it doesn't find everything.
2. **Don't cut what the plan or the command zone needs** (see the ledger),
   or a finisher without a replacement.
3. **Read the changelog.** A card the user brought back, or chose over
   another, is not yours to cut: ask. A card the changelog shows was cut
   needs a reason that is new since then before it comes back
   (`tools/pool.py` marks these "<Deck>: cut <day>").
4. **In a Commander deck, check EDHREC** (below) before cutting a card most
   decks with that commander play.

### A multiplier is only worth what it multiplies in this deck

Doubling Season was first rated "high" for both World Shaper and Landing
Party. In World Shaper it doubles 5/5s, 4/4s and X/Xs, so each trigger gains
a big body. In Landing Party most tokens are 1/1s, so each trigger gains a
1/1, no better than Hardened Scales. Neither deck's drain is doubled: life
loss and damage aren't tokens or counters. Before you rate a token, counter,
trigger or damage doubler, run `python3 tools/multipliers.py decks/<deck>.md
"<card>"` (`swap.py --dry-run` runs it for a card coming in) and read:

- **what it multiplies, by size**: a doubled 5/5 adds a 5/5, a doubled 1/1
  adds a 1/1. "+1 per event" effects (Hardened Scales) are worth the number
  of events, not their size;
- **what it makes worse**: counters you don't want doubled;
- **what it doesn't touch**: say whether it reaches the deck's main win
  route.

State the gain as what one typical trigger gains ("two 5/5s and a 5/3 become
six bodies"), not as "doubles everything".

## Finding cards: by role, never by memory

Name the role you need, then look for it. Card names recalled from memory
skew to famous cards that don't fit the curve, the budget or the collection.

### 1. The collection

`python3 tools/pool.py "<Deck>"` lists the loose cards the deck could play
(in its colours, legal, not on its list) with their whole rules text, price
and place. The full pool is long (about 60 KB for two colours): read it once
with `--compact` (name, cost, rules text: about half that), or go straight
to a role:

- evasion: `--type creature --text "flying|can't be blocked|menace|trample"`
- counters: `--text '\+1/\+1 counter|proliferate'`
- removal: `--text 'destroy target|exile target|counter target|fights'`
- card draw: `--text 'draw'`; ramp: `--text 'add \{|search your library for .* land'`
- protection from spells: `--text 'hexproof|ward|indestructible|phase out'`
- protection from attackers: `--text "can't attack|prevent all|vigilance|tap target|doesn't untap|stun counter"`
- cheap plays: `--mv-max 2`; lands: `--type land`

A pattern finds the wording you thought of and cards that merely mention it
("can't attack *alone*"). For a role that matters, read the whole type
(`--type creature --mv-max 3`) rather than trust one pattern.

### 2. Every card there is

`mcp__mtg-search__search_cards`, with `color_identity` and `format` from the
deck so every result is playable.

- **One need per call.** Queries in one call are merged into one ranking, so
  "protect a planeswalker" and "+1/+1 counter sources" in one call crowd
  each other out.
- **Each query is worded like the rules text of a card that would do the
  job**: `"Creatures you control with +1/+1 counters on them can't be
  blocked."`, not "evasion for my counter deck".
- **Two queries is usually right, four only for a broad need** (the tool's
  own description suggests 2–4; in this repo fewer has worked better). Every extra
  query dilutes the others: a fourth, looser query ("Creatures you control
  have vigilance.") has filled the results with its own matches, and an
  exact-text query has missed its own card among three siblings. For one
  specific effect, send that one wording alone.
- **Filters, not words:** `types=["creature"]`, `mana_value_max=3`. Don't
  put colours, types or costs in the query text.
- **The ranking is text match only.** It doesn't know which card is strong,
  popular or cheap, and it matches reminder text too. Ask for 15–25 and
  judge; each result costs about 130 tokens. The `roles` on a result help
  sort them: of the attack-tax cards only those with `protects-planeswalker`
  cover a planeswalker (Propaganda and Ghostly Prison say "can't attack
  you").
- **`mcp__mtg-search__find_similar` on the best card you already have** is
  often the better search: ten cards like Omnath, Locus of Rage gave
  Titania, Avenger of Zendikar and Greensleeves where a four-query search
  gave commons. Use it for redundancy and for a cheaper or in-colour version.
- **`color_identity` means "fits inside"**, so RG also returns every
  mono-green and colourless card. For exactly those colours, an exact
  wording, or the cheapest, use the index instead:
  `python3 tools/pool.py --any --identity RG --exact --format oathbreaker
  --type planeswalker` (every card there is, cheapest first; `--text`,
  `--name`, `--mv-max` as for the pool).

### 3. Owned? What does it cost?

`python3 tools/pool.py --cards "A" "B" "10 Forest" … --deck "<Deck>"` on the
names worth considering:

| Mark | Means |
|---|---|
| ✓ | a loose copy: free to use |
| ✗ | owned, but every copy is in another deck's box. Not available (a card is in one place); the line gives the price of a second copy |
| € | not owned, or fewer loose than asked for, with the cheapest price |
| ⊘ | this deck can't play it: banned, outside the colours, or already on the list |

The totals are Scryfall's cheapest printing without shipping, and an odd
printing can be far off. Never price from memory.

### 4. Read the card

`pool.py` and `deck_stats.py --cards` print the whole current rules text;
that is reading the card. Search results shorten long text, so call
`mcp__mtg-search__get_card` for:

- a card you only saw in search results, before it is named to the user;
- the command zone of a new deck;
- any card whose **rulings** decide whether the plan works (an interaction,
  a replacement effect, "does this count as…").

In `get_card`'s answer read the `legality:` block for the deck's format. The
short `legal:` line above it leaves formats out (Oathbreaker among them).

Say in the proposal which search produced a non-obvious pick, so the
reasoning is checkable later.

Without the mtg-search tools, use `pool.py --any` and Scryfall's search
(`https://api.scryfall.com/cards/search?q=f:commander+id<=WUG+o:"additional
land"&order=edhrec`); still never memory.

## Commander only: check cuts against EDHREC

Before cutting a card from a Commander deck, check how often decks with the
same commander play it:
`https://json.edhrec.com/pages/commanders/<slug>.json` (slug: lowercase
name, punctuation dropped, spaces as hyphens, e.g. `tidus-yunas-guardian`).
For each card in `container.json_dict.cardlists[].cardviews[]`, `num_decks /
potential_decks` is its inclusion rate. Read it as a sanity check, not a
ranking: most lists for a precon commander are near-stock, so every precon
card looks popular.

- Cutting a card that is in **≥ 60%** of that commander's decks needs a
  reason EDHREC can't see (it works against this plan, a strictly better
  card replaces it).
- When two cards are equally weak on paper, cut the one with the lower
  rate. That's how Counter Blitz kept Gatta and Luzzu (60%) and cut
  Summoner's Sending (25%).
- A low rate is not a reason to cut on its own: new cards haven't been
  picked up yet.

There is no such data for Oathbreaker: skip this.
