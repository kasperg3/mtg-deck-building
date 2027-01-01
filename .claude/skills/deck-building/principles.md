# Deck-building principles

What makes a set of swaps a better deck rather than ten defensible
one-for-ones. Written from mistakes made in this repo; the examples are the
decks in `decks/`. Read before choosing cards for a review, a new deck or an
upgrade comparison. "Direction" below means any package of swaps, whether it
is one of three on a comparison page or a single round of tuning.

## Every direction is a plan: an engine *and* a way to win

Ten defensible one-for-ones can still be a bad deck. Judge a direction by what
it does once all ten cards are on the table, not by whether each cut is fair.
An engine produces advantage; it doesn't end the game. A direction that only
makes the engine run better can still lose to a deck that just has bigger
threats, so judge every direction on both: does the engine run, and how does
the game end?

Keep a ledger for the stock list **before** choosing cards, and again after the
swaps. Every direction needs all four columns:

- **Enablers** — cards that make the engine fire: extra land drops for a
  landfall deck, sacrifice outlets for a death-trigger deck, top-deck control
  for a "cast from the top" commander, mana accelerants, recursion.
- **Payoffs** — cards that convert those triggers into advantage.
- **Support** — what keeps the engine alive: protection, evasion, card
  selection, graveyard hate for your own plan.
- **Finishers (win conditions)** — cards that turn the advantage into a won
  game: big or evasive threats that can kill on their own, team-wide pumps or
  evasion granters (Herald of Secret Streams, Chocobo Knights, Felidar
  Retreat), drain and burn that scales (Hearthhull, Ob Nixilis, the Fallen),
  and alternative routes such as mill or rad counters. Group them into
  **routes** (combat, drain, mill, …).

### Win conditions are a column, not an afterthought

Counter Blitz's Cheer Every Turn upgrade fixed the engine (Cheer fired every
turn) but cut Sin, Summon: Magus Sisters and Forgotten Ancient for cheap
evasive 1/1s. The deck then depended on Herald of Secret Streams, Chocobo Knights and
Wakka to close, so two removal spells left it attacking with small creatures.
It took a later review to bring Forgotten Ancient back. Rules:

1. **Count finishers in the stock list and in every direction.** Target
   **5–8 finishers across at least 2 routes** (see the analysis table). A
   direction may not end with fewer finishers than stock unless its
   `win_conditions_note` says why (e.g. a stronger single route replaces two
   weak ones, or the core package trades a finisher for interaction). Record
   the count as the `Win conditions` metric; `verify_comparison.py` fails when
   a direction drops below stock without that note.

   **What counts as a finisher** — use this rule so counts are comparable
   between decks. Count nonland cards in the 99 (not the commander) that can
   end a game on their own:
   - **Threat:** a creature with 5+ power, or one that grows there by itself
     (Lily Bowen, Managorger Hydra, Forgotten Ancient), that also has evasion
     (flying, trample, menace, can't be blocked) or is hard to answer
     (indestructible, ward, returns when it dies). Any creature with 7+ power
     counts regardless. Self-sacrificing Saga creatures (Summon: Magus
     Sisters) don't count.
   - **Team closer:** team-wide evasion or double strike (Herald of Secret
     Streams, Chocobo Knights, Shuttlecraft Galileo), repeated team pumps
     (Wakka, Mazirek, Felidar Retreat), extra combats (Moraug), a scaling
     one-shot team pump (Biomass Mutation, Fangs of Kalonia overloaded), or an
     army maker that makes two or more bodies, or a 4+ power body, per trigger
     (Rampaging Baloths, M'Ress, Scute Swarm). One 1/1 per trigger doesn't count.
   - **Drain or burn:** repeatable damage or life loss to each opponent
     (Sabotender, Mayhem Devil, Braids) or scaling X damage (Worldsoul's
     Rage, Walking Ballista).
   - **Mill:** a repeatable mill engine, in a deck whose plan mills.
   - **Alternative win:** a card that wins the game outright on a condition
     the deck meets in normal play (Simic Ascendancy in a +1/+1 counter deck).
   Support that only makes another card a finisher (a counter doubler, a
   single-target pump, one-creature evasion like Rikku) doesn't count. List
   the finishers in the analysis note and the `Win conditions` interaction row
   so the count can be checked.
2. **A cut finisher needs a replacement finisher.** If a card going out is in
   the Finishers column, the same direction must add a finisher, or the count
   must stay at target. "It's slow" or "it's expensive" is not enough on its own
   to cut the deck's top end; cut a durdly utility card instead.
3. **The finisher must use the engine, not compete with it.** Sin, Unending
   Cataclysm grows by removing counters from your own creatures, which turns
   off Herald (unblockable only with +1/+1 counters) and Cheer. Forgotten
   Ancient grows from every spell cast and *hands out* counters, so it feeds
   the same finishers. Prefer the second kind.
4. **Don't stack one finisher type.** Three team-evasion enchantments are one
   route that dies to one enchantment wipe. Mix a resilient single threat, a
   team-wide closer, and (where the colours allow) a non-combat route.
5. **Write how it wins in `how_to_play.summary`** naming the actual finishers,
   and name the board state you need ("Herald plus three creatures with
   counters"). If you can't write that sentence, the direction has no plan.

Rules that came out of getting this wrong:

1. **Buy the thin column.** Landing Party had ten landfall payoffs and one card
   that plays an extra land (Exploration), so the payoffs fired once a turn.
   Adding five *more* payoffs changed nothing; the direction had to buy land
   drops. If one column is at 8+ and the other at 1, more of the fat column is
   win-more, however good the individual cards are.
2. **Ask what the commander needs and whether the direction supplies it.**
   Spock needs the top card to be known, needs to survive, and needs to connect
   — the stock list gave him none of the three. A direction whose plan dies to
   one removal spell or one blocker is not a plan.
3. **Cards that fill two columns are the best slots.** Mole Man, Moloid Master
   is a land-drop enabler *and* a landfall payoff; Penance is top-deck control
   *and* a free cast.
4. **Check the package against itself.** Whispersilk Cloak grants shroud, which
   locks out your own Aqueous Form — Swiftfoot Boots (hexproof) was correct. A
   second "cast from the top" effect competes with the commander for the same
   card rather than supporting him.
5. **Say how it loses.** If a direction folds when the commander is answered
   twice, or when its one or two finishers are removed, put that in the `pitch`
   and only recommend it to a user who wants that build.
6. **Engine cards don't outrank finishers.** When choosing between another
   payoff for an engine that already works and keeping a finisher, keep the
   finisher. More engine on top of a working engine is win-more.
7. **A cut can weaken the cards that stay.** World Shaper runs 15 cards that
   can only fetch basic lands (fetch lands, Harrow, Planar Engineering, Horizon
   Explorer, …), wanting about 22 basics from the 14 in the deck. Cutting a
   Forest for Echoing Deeps would have made every one of them worse; Llanowar
   Wastes, a painland none of them can find, was the right slot. Before you
   pick a cut, ask what in the deck **searches for it, counts it, or names its
   type** ("basic land", "Forest card", "Desert", "Vulcan", "Zombie"), and
   whether it is an **enabler or payoff of an engine** the deck runs (land
   sacrifice, landfall, mill). Prefer a cut nothing else depends on, unless
   dropping that mechanic is the point: a direction can change what the deck
   does, and then the dependants should go too (cut them or list them as next
   cuts), not just lose their support.
8. **A multiplier is only worth what it multiplies in this deck.** Doubling
   Season was first rated "high" for both World Shaper and Landing Party. In
   World Shaper it doubles 5/5s, 4/4s, 5/3s and X/Xs (Omnath, Titania, both
   Baloths, Formless Genesis) and Hearthhull's station counters, so each trigger
   gains a big body. In Landing Party most tokens are 1/1 Officers, Moloids and
   Insects, so each trigger gains a 1/1, which is no better than Hardened
   Scales. Neither deck's drain is doubled: life loss and damage aren't tokens
   or counters. Before you rate a token, counter, trigger or damage doubler,
   run `python3 tools/multipliers.py decks/<deck>.md "<card>"` and read:
   - **what it multiplies, by size**: a doubled 5/5 adds a 5/5, a doubled 1/1
     adds a 1/1. "+1 per event" effects (Hardened Scales, Peregrin Took) are
     worth the number of events, not their size;
   - **what it makes worse**: counters you don't want doubled (Baloth Prime
     enters with 12 stun counters under Doubling Season);
   - **what it doesn't touch**: name the deck's main win route and say whether
     the multiplier reaches it ("doesn't double the drain; gets Hearthhull to
     8 a turn sooner").
   Then state the gain as what one typical trigger gains ("two 5/5s and a 5/3
   become six bodies, 15 → 30 power"), not as "doubles everything".

### Search by role, never by memory

Name the role you need, then search for it. Card names recalled from memory
skew to famous cards that don't fit the curve or the budget.

1. **The collection first.** `python3 tools/pool.py "<Deck>"` lists the loose
   cards the deck could play (in its colours, legal, not on its list) with
   rules text, price and where they stand. Narrow it by role:
   - evasion: `--type creature --text "flying|can't be blocked|menace|trample"`
   - counters: `--text '\+1/\+1 counter|proliferate'`
   - removal: `--text 'destroy target|exile target|counter target'`
   - card draw: `--text 'draw'`, ramp: `--text 'add \{|search your library for .* land'`
   - cheap plays: `--mv-max 2`; lands: `--type land`
   A regex only finds the wording you thought of, so for a role that matters
   read the whole type (`--type creature --mv-max 3`) rather than trust one
   pattern.
2. **Then every card there is.** `mcp__mtg-search__search_cards` with
   `color_identity` and `format` from the deck, so every result is playable.
   - **One need per call.** Queries in one call are merged into one ranking,
     so "hexproof for planeswalkers" and "+1/+1 counter sources" in the same
     call crowd each other out.
   - **2–4 queries, each worded like the rules text of a card that would do
     the job**, each a different way to do it: for evasion,
     `["Creatures you control with +1/+1 counters on them can't be blocked.",
     "Creatures you control have flying.", "Target creature can't be blocked
     this turn."]`. "Evasion for my counter deck" finds little.
   - **Filters, not words:** `types=["creature"]`, `mana_value_max=3`. Don't
     put colours, types or costs in the query text.
   - **The ranking is text match only.** It doesn't know which card is
     strong, popular or cheap: ask for 15–30, then judge.
   - `mcp__mtg-search__find_similar` for "a cheaper or in-colour version of
     X" and for redundancy ("more cards like Herald of Secret Streams").
3. **Own it? What does it cost?** `python3 tools/pool.py --cards "A" "B" …
   --deck "<Deck>"` on the names worth considering: ✓ loose, ✗ only in another
   deck's box (not available: a card is in one place), € not owned with the
   cheapest price and a total. Never price from memory.
4. **Read the whole card** with `mcp__mtg-search__get_card` before it goes in
   a list: search results shorten long text, and rulings decide interactions.
5. Say in the review which search produced a non-obvious pick, so the
   reasoning is checkable later.

Without the mtg-search tools, use Scryfall search with `order=edhrec`
(`f:commander id<=WUG o:"additional land" -t:land`); still never memory.

### Check cuts against EDHREC

Before cutting a card, check how often decks with the same commander play it:
`https://json.edhrec.com/pages/commanders/<slug>.json` (slug: lowercase name,
punctuation dropped, spaces as hyphens, e.g. `tidus-yunas-guardian`). For each
card in `container.json_dict.cardlists[].cardviews[]`, `num_decks /
potential_decks` is its inclusion rate and `synergy` how much more it shows up
here than in other decks of those colours. Read it as a sanity check, not a
ranking: most lists for a precon commander are near-stock, so every precon card
looks popular.

- Cutting a card that is in **≥ 60%** of that commander's decks needs a reason
  in its `why` that EDHREC can't see (it works against this direction, a
  strictly better card replaces it).
- When two cards are equally weak on paper, cut the one with the lower
  inclusion rate. That's how Counter Blitz kept Gatta and Luzzu (60%) and cut
  Summoner's Sending (25%) instead.
- Don't treat a low rate as a reason to cut on its own: new cards (Loading Zone,
  12%) haven't been picked up yet.
