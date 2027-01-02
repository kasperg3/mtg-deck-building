---
name: deck-comparison
description: Upgrade a precon Commander deck by comparing directions. Analyse the stock list (mana curve, win conditions, interaction, card draw, ramp) and propose two or three upgrade directions as packages of card swaps, written as a spec in comparisons/ and rendered as an HTML comparison page with card images and prices. Use when the user asks to upgrade a precon, compare upgrade directions, pick or apply a direction, or change a comparison page. For single swaps, tuning, reviews and new decks use deck-building instead.
---

# Deck upgrade comparison

Produces `comparisons/<deck>-upgrades.json` (the spec, written by you) and
`comparisons/<deck>-upgrades.html` (generated, self-contained viewer for
choosing a direction; `.gitignore` keeps it out of the repo, so open it
locally). The page shows card faces for every swap instead of rules text, so
keep prose short. Once a direction is picked, the website's deck page shows
only what was chosen; see **Website**.

## Formats, non-precon decks and one copy per deck

The steps below are written for a Commander precon, the usual case. Three
things can differ, and `tools/decks.py` is where they are defined:

- **Format.** A deck's `- **Format:**` line picks its rules (`python3
  tools/decks.py --formats`): size, copies, the command zone and the Scryfall
  legality to check. For a deck that isn't Commander, search with that format
  (`format="oathbreaker"`), skip the bracket sections (brackets are
  Commander-only; `tools/brackets.py` says so for such a deck), and let
  `tools/verify_comparison.py` check size and legality against the format.
- **No precon.** A deck without `decks/precon/<deck>.md` was built from the
  collection. Its spec's `deck` is the deck file itself, and there is no stock
  list to compare against.
- **One card, one place.** A copy is in one deck's box or `Loose`
  (`inventory.csv`, Location), and a deck holds everything on its list. Before
  proposing a buy, check for a `Loose` copy: mark that swap `"owned": true`. A
  copy in another deck's box is not available: the swap needs a second copy
  (a buy), or the other deck cuts the card first, which is the user's call.
- **Shelved specs.** `"shelved": "<date>"` at the top of a spec means the
  upgrade was taken out of the deck again: the deck file is the stock list and
  the cards bought for it are loose. The tools then check and show only the
  directions; `deck_changes` and `bracket3` stay in the file as a record. To
  bring an upgrade back, remove the line and re-apply the swaps that are still
  wanted (the deck file's changelog lists them in order).

## Read the principles first

`.claude/skills/deck-building/principles.md` holds the rules every package of
swaps is judged by, and how to find cards. A direction is a package. Read it
before picking cards; its section names are used below:

- **A deck is a plan**: the ledger (enablers, payoffs, support, finishers),
  kept for the stock list and for every direction.
- **What counts as a finisher**, and the target of 5–8 across two routes.
- **Rules for finishers, for the package, for cuts**, and **A multiplier is
  only worth what it multiplies** (`tools/multipliers.py`).
- **Finding cards**: the collection first (`tools/pool.py`), then
  `mcp__mtg-search__search_cards`, then `tools/pool.py --cards` for what is
  owned and what it costs.
- **Check cuts against EDHREC.**

Where those rules land in a spec:

| Rule | In the spec |
|---|---|
| Count finishers before and after | the `Win conditions` metric and its interaction row, which lists them; `verify_comparison.py` fails when a direction drops below stock without a `win_conditions_note` saying why |
| Write how it wins | `how_to_play.summary`, naming the finishers and the board |
| Say how it loses | the direction's `pitch` |
| A cut something else depends on | the swap's `dependency_note`, or pick another cut |
| A cut EDHREC says most decks keep | the swap's `why` |

## Scryfall data (local only)

Card images, mana values and prices come from Scryfall's `default_cards` bulk
file, reduced to `.cache/card-index.json`. The cache is **not in git**
(`.gitignore`), so a fresh clone won't have it.

- **Before pricing candidates or building**, check `.cache/card-index.json`.
  If it's missing or older than 7 days, download it first:
  `python3 tools/build_comparison.py --refresh`. That's an ~80 MB download,
  ~10 s, and leaves a ~20 MB index.
- Both build scripts also download it automatically when it's missing or
  stale, so `--refresh` is only needed up front or to force fresh prices.
- Never commit `.cache/`.
- `tools/verify_comparison.py` caches the rules text it fetches in
  `.cache/oracle.json` and the Commander Spellbook combos in
  `.cache/combos.json` (both ignored), so repeated review runs work offline.
- Scryfall's `game_changer` flag lags behind Wizards' announcements and has no
  categories, so `tools/brackets.py` overrides it (see **Brackets**).

## Steps

1. **Load the deck.** Read `decks/<deck>.md` and run
   `python3 tools/deck_stats.py "<Deck>"` (types, curve, colours). Call
   `mcp__mtg-search__get_deck` with the output of `deck_stats.py "<Deck>"
   --list` (or the precon's name) and `format`: it gives a role for each
   card, which is how to count the categories below.

2. **Analyse the stock list.** The build script computes the curve; you supply
   the judgement:
   - Curve: count nonland cards by mana value, note dead or clunky slots and the top end.
   - Win conditions: list the finishers by route (see **Win conditions are a
     column**). Put them in `analysis.interaction` as the first row,
     `"category": "Win conditions"`, and in `stock_metrics["Win conditions"]`.
   - Interaction, counted against these targets for a casual or upgraded-precon table:

     | Category | Target |
     |---|---|
     | Win conditions | 5–8, across 2+ routes |
     | Spot removal | 8–10 |
     | Board wipes | 2–3 (fewer for go-wide decks) |
     | Instant-speed answers | 5+ |
     | Protection | 2–3 |
     | Card draw / advantage | 8–10 |
     | Ramp | 8–10 (plus 36–38 lands) |
   - Flag categories below target with `"low": true`.
   - Note the bracket: `python3 tools/brackets.py decks/<deck>.md` lists the
     Game Changers with their category and the combos Commander Spellbook
     finds, and compares the bracket the cards fit with the one the deck file
     declares. Name the bracket as `3 (Clash)`. See **Brackets** below.

3. **Pick directions.** Propose **three** directions that fit the commander. Each
   direction has **10 swaps in total** (the user's standing request).
   - If interaction is short in every direction, put a shared **core package**
     (usually 3–5 cheap removal spells, preferably instants) in `core`. Each
     direction then gets `10 − len(core)` swaps of its own.
   - Cut the weakest cards first: cards that cost too much for their effect,
     do nothing on the board, or work against the direction. Finishers are not
     "weakest" just because they're expensive; see rule 2 under **Rules for
     finishers** in `principles.md`.
   - Design each direction as one plan (see **A deck is a plan** in
     `principles.md`): write down the enablers, the payoffs, the support and the
     finishers it needs, then choose cards that fill the gaps in the stock
     ledger. If the six direction cards don't reference each other, it's still
     a card list; if none of them is or feeds a finisher, it's an engine with no
     way to win.
   - Lower or hold the average mana value. Never add a board wipe that hurts
     the deck's own plan.

4. **Respect the budget.** The user buys on Cardmarket. The default is
   **up to €30 per deck**, counting the core package (the bracket 3 package has its own €30). Set `budget_eur` in the
   spec (`budget_usd` also works). To price candidates before choosing, look
   them up in `.cache/card-index.json` (fields `eur` and `usd`, cheapest paper
   printing). Real Cardmarket totals have come in below these estimates
   (€26 actual against €35 estimated), but still keep about €1–2 of margin
   because prices drift between the weekly refreshes. Prefer cheap
   functional reprints, e.g. Ramunap Excavator over Crucible of Worlds.

5. **Find cards with the tools, not from memory** (**Finding cards** in
   `principles.md`): `python3 tools/pool.py "<Deck>"` for loose cards first,
   then `mcp__mtg-search__search_cards` with `color_identity` and
   `format="commander"`, one need per call, one or two queries worded like
   rules text; then `python3 tools/pool.py --cards … --deck "<Deck>"` for what is
   owned and what the rest costs. A card with a loose copy gets
   `"owned": true` on its swap. Read every card's whole text
   before it reaches the spec (`pool.py` prints it; `mcp__mtg-search__get_card`
   for a card seen only in search results). For a token, counter, trigger or
   damage doubler, run `tools/multipliers.py` against the deck before you rate
   it (**A multiplier is only worth what it multiplies** in `principles.md`).
   Don't add Game Changers unless the user wants a higher bracket, and below
   bracket 4 never add a Permanent Fast Mana Game Changer, a card that
   completes a two-card combo, or a second extra-turn card (see **Brackets**).
   Avoid cards already in the deck. The build script warns about Game Changers
   and cards already in the deck; `verify_comparison.py` checks the bracket.

6. **Write the spec** at `comparisons/<deck>-upgrades.json` using the schema below.
   Card names must match Scryfall exactly. Each `why` is one or two sentences
   covering what the new card does for the plan and why the old card is weaker.

7. **Build** (stdlib only, no installs):
   ```
   python3 tools/build_comparison.py comparisons/<deck>-upgrades.json
   ```
   - Prices and images come from Scryfall's `default_cards` bulk file, cached in
     `.cache/card-index.json`. The script re-downloads it automatically when it is
     older than 7 days; `--refresh` forces a re-download.
   - Fix every `warning:` line (unknown name, card not in deck, card already in
     deck) and rebuild.
   - The script prints the average mana value and the cost of the cards coming
     in for each direction.

8. **Report** in chat: a short table per direction with average MV, cost
   (USD/EUR), win conditions (count and routes) and plan, your recommendation,
   and the path to the HTML file.
   Don't repeat the swap list in prose; the page shows it. Offer to apply the
   chosen direction to `decks/<deck>.md`, adding a changelog entry.

## Review before the list is final

Mandatory. Run it **after the user picks a direction and before writing buy
lists, committing, or changing `decks/<deck>.md`**. Run it again whenever the
picked list changes (budget change, swapped card). It exists because the first
World Shaper list cut its own key creatures: Hearthhull's drain only works at
8+ charge counters, and Juri grows from *any* sacrificed permanent, not just
creatures.

1. **Read the exact rules text, never from memory or role tags.** Use
   `mcp__mtg-search__get_card` or the Scryfall API (`/cards/named?exact=`) for
   the commander and for **every card going in and every card coming out**.
   Watch for:
   - Station or level boxes: lines printed under `N+ |` belong to that box
     and only work at that level.
   - "Permanent" vs "creature" vs "land", "you control" vs "any player",
     once-per-turn limits, sorcery-speed restrictions.
   - What the commander needs to work (creatures with power for Station,
     counters already on creatures for Cheer, nonland mills for Mothman), and
     whether any cut removes one of those enablers.
2. **Check each cut against the plan.** For every card going out, ask: does it
   trigger, enable or pay off the commander or the direction? Is it one of the
   deck's finishers? If either is yes, cut a different card, or (for a
   finisher) make sure the direction adds one back. Check its EDHREC inclusion
   rate (see **Check cuts against EDHREC**). Record the reason in the swap's
   `why`. Then ask **what else needs it** (rule 1 under **Rules for cuts** in
   `principles.md`): the cards that search for it or name its subtypes, and the
   engine side it sits on. `verify_comparison.py` lists these mechanically
   (step 4). For each flag, decide which it is and say so in the swap's
   `"dependency_note"`: an accepted cost ("keeps the only red source"), or a
   change of plan ("landfall is no longer the plan; Tireless Tracker was its
   last payoff"). Otherwise pick a different cut.
3. **Check each new card's interactions.** Confirm each claimed combo actually
   works by its text (e.g. moving a counter is "putting" one, so +1 effects
   apply). Drop any claim you can't confirm. For a multiplier, check its
   `why` against the verifier's **What the incoming multipliers multiply**
   section: the gain it claims must match the sizes listed there, and it must
   say what the multiplier doesn't reach.
4. **Validate the final 100 — mechanically, not by eye.**
   ```
   python3 tools/verify_comparison.py comparisons/<deck>-upgrades.json
   ```
   It re-applies the core plus each direction's swaps and checks: every cut is
   in the deck and every addition isn't, no card twice or both ways, 100 cards
   after the swaps, colour identity and Commander
   legality from Scryfall, Game Changers from the cached index, `budget_eur`,
   and the metrics it can derive from rules text (`Lands`, `Different land
   names`, `Extra land drops`, `Landfall payoffs`) so hand-counted numbers can't
   drift. It also fails a direction whose `Win conditions` metric is below
   the stock count, and warns when the spec doesn't count win conditions at
   all.
   **Brackets** (`tools/brackets.py`, `tools/combos.py`): the played deck
   must fit the bracket its deck file declares (Game Changers, Permanent Fast
   Mana, extra-turn cards, two-card combos from Commander Spellbook, except
   the deck file's `Unintended combos`), and the
   bracket 3 package must fit bracket 3 with every option taken; either fails
   the check. A direction that needs a higher bracket than declared is a
   warning, and so is a card whose text reads like mass land denial (read it
   and decide). When Spellbook can't be reached and nothing is cached, combos
   are reported as not checked: read the cards for combos yourself.
   **Dependencies of every cut** (directions, `deck_changes`, `bracket3`;
   `tools/deck_dependencies.py`), read from rules text, in their own section
   of the output. They **never fail the check**: cutting a mechanic can be the
   point of a direction, so a flag is a question, not an error.
   - *Searches* (flag): a cut that a search effect in the deck can find, when
     the cards those effects can find are already fewer than they want
     (basics in World Shaper: 14 for about 22).
   - *References*: other cards that name the cut card's subtype or "basic"
     ("Forest card", "Affinity for Vulcans"). A note when there are fewer of
     them afterwards, a flag when none are left. Cards that make their own
     tokens of that type (Avenger of Zendikar's Plants) don't count, and the
     commander counts as a card in the deck.
   - *Engines*: land sacrifice, landfall and mill enablers and payoffs. A flag
     when the last enabler goes while 2+ payoffs stay; a note when a cut comes
     from the thinner side. Counter engines aren't matched from text (too
     fuzzy); count those in the ledger by hand.
   Every flag needs a decision before the list is final: a `"dependency_note"`
   on the swap (accepted cost or change of plan), or a different cut. Mention
   open flags in the review you report to the user.
   **Incoming multipliers** (`tools/multipliers.py`), last section of the
   output, for review only: for every token, counter, trigger or damage
   doubler coming in, the deck's big and small tokens, the counters it
   doubles, the counters it makes worse, the triggers it repeats, and the
   damage and life loss to opponents it doesn't multiply.
   Exit code 1 blocks the commit. Add `--offline` when Scryfall is
   unreachable; it works from `.cache/oracle.json`.
   For a per-direction card list, `python3 tools/build_comparison.py
   comparisons/<deck>-upgrades.json --after <direction-id>` still prints it.
   **Release gate:** a card from a set that hasn't released yet reports
   `not_legal` on Scryfall. That is not a deck problem — note the release date
   and carry on (the Landing Party precon releases 2026-11-13, so every TRC/TRK
   card read as illegal for the fortnight before it).
5. **Recount after the swaps** — the tool does the derivable ones; you still
   count win conditions, spot removal, wipes, instant-speed answers,
   protection, card draw and ramp by hand, and update each direction's
   `metrics` so the page matches. Then ask the win-condition question out
   loud: if the opponents remove the two best finishers, what does this
   direction still attack or drain with?
   Cross-check the directions against each other: categories the core supplies
   (spot removal, instant-speed answers, wipes) must come out *identical* in
   every direction unless that direction adds interaction of its own — if one
   number differs, you missed a count. Then re-check the ledger: does the
   direction still hold up as one engine, or did the swaps quietly remove an
   enabler or a payoff you counted on?
6. **Check consistency.** No stale text in the spec (old budget figures, cards
   no longer in the list, wrong claims in `why`/`pitch`/`notes`), the build
   shows no `warning:` lines, and the cost is within budget with margin.
7. **Report the review to the user:** what you changed and why, what passed,
   and any card you're unsure about (e.g. an odd price). Get their OK before
   writing buy lists, committing or editing deck files.

## After the user picks a direction

Set `"picked": true` on that direction in the spec and rebuild the page. Then
run **Review before the list is final** (above) before anything below.

Write the buy list (include every deck the user has picked so far, so the
combined total stays correct):
```
python3 tools/build_buylist.py comparisons/<deck>-upgrades.json:<direction-id> [...]
```
This writes `buylists/<deck>.md` (checklist, cheapest printing per currency,
mass-entry text) and `buylists/README.md` (combined total). Apply the swaps to
`decks/<deck>.md` only once the user has the cards.

When the user says they bought the cards:
1. Add them to the inventory with `python3 tools/add_cards.py <list> --source
   <Shop> --notes "for <Deck> (<direction>)"` (the **collection** skill: the
   printing comes from the order, never a guess). Rows for cut cards stay;
   they're still owned.
2. Apply the swaps to the deck file:
   `python3 tools/apply_direction.py comparisons/<deck>-upgrades.json <direction-id>`
   (reads the spec's `deck`, normally the stock snapshot in `decks/precon/`,
   and writes `decks/<deck>.md` with a changelog entry and its Tokens
   section).
3. `python3 tools/sync_inventory.py` moves the copies: the new cards into the
   deck's box, the cut cards to `Loose`. A `warning:` line means the deck
   lists a card its box can't get: the only copy is in another deck, or it
   isn't owned. Then `python3 tools/check_inventory.py` must pass.

## Every deck change goes in the comparison

The deck page on the website, built from the spec, is where the user reads
what their deck is and why. A swap made only in `decks/<deck>.md` is
invisible there, which is how Counter Blitz ended up two swaps ahead of its
own comparison. So a swap after the direction was applied (a card from a
booster, a review fix, a card brought back from the precon) is made with

```
python3 tools/swap.py "<Deck>" --in "Card In" --out "Card Out" --why "…"
```

which writes the deck file, its changelog, the spec's `deck_changes`, the
Tokens section and the inventory in one go (the **deck-building** skill has
the workflow around it). What the tool can't do for you:

1. **Write the why about the card going in.** While the card stays in the
   deck, the **Swaps** overview shows it as the reason the card is there. If
   the swap brings back a card an earlier swap cut, reword that earlier
   swap's why too: it is now shown next to whatever precon card its card ends
   up replacing.
2. **A swap that is decided but not made** goes in the spec by hand with
   `"pending": true` (in the picked direction or in `deck_changes`). The deck
   page shows it as Planned, and the verifier checks that it fits the deck
   as it is. Remove the flag when `swap.py` makes it.
3. **Rebuild the page and run `verify_comparison.py`.** It fails unless the
   stock list plus the core, the picked direction (minus pending swaps) and
   `deck_changes` reproduces the played deck card for card. Changes apply in
   date order: those dated after `bracket3.applied` come after the package
   (so a later change may bring back a card the package cut), and a package
   is checked against the deck as it was on its `applied` or `declined` date.
4. **Keep the guide true.** If the swap takes out a card that the picked
   direction's `how_to_play` (or an applied package's `notes`) names, rewrite
   that point. The deck page strikes through card names that have left the
   deck, but the guide is what the user plays from.

A shelved spec is not written to: the deck is the stock list for now and
`swap.py` records such a swap in the changelog only.

## Brackets

The rules as of the **2026-12-14 update** live in `tools/brackets.py`
(`python3 tools/brackets.py` prints them). It is the one place the tools read
them from; never restate a bracket rule from memory.

| Bracket | Name | Game Changers | Permanent Fast Mana | Extra turns | Two-card combos | Mass land denial |
|---|---|---|---|---|---|---|
| 1 | Exhibition | none | none | at most one card | no | no |
| 2 | Battlecruiser | none | none | at most one card | no | no |
| 3 | Clash | up to 3 | none | at most one card | no | no |
| 4 | High-Power | up to 6 | up to 3 of the 6 | allowed | allowed | no |
| 5 | Unlimited (includes cEDH) | no limits | | | | |

- **Game Changers come in five categories:** Disruption, Tutors, Resource
  Advantage, Permanent Fast Mana and Combo Pieces. The list and categories are
  in `tools/brackets.py`, because Scryfall's flag lags (on 2026-12-14 it still
  had Consecrated Sphinx and lacked Displacer Kitten). A card Scryfall flags
  that the file doesn't know still counts, and the verifier warns about it.
  Sol Ring is not a Game Changer: every deck gets one.
- **Two-card combos** that loop, lock or win are out of brackets 1–3 at any
  point in the game (the old "not before turn six" exception is gone). The
  rule is about intent: never add a card that completes one. A combo that
  came in the precon may stay if the user wants it (ask; don't cut it on your
  own). List it in the deck file under the Bracket line as
  `- **Unintended combos:** A + B (why it stays; how not to use it)`, several
  separated by `;` (so no `;` inside a note). The verifier then doesn't count
  it against the bracket, reports it as kept, and warns once it is no longer
  a combo in the deck; the deck page shows the line. World Shaper keeps The
  Gitrog Monster + Dakmor Salvage this way (both in the precon; user's call,
  2026-12-14). Etiquette: don't win with an unintended combo.
  `tools/combos.py decks/<deck>.md` lists what Commander Spellbook knows; it
  doesn't know every combo, so still read new cards against the deck. A
  combo that needs a third card (Syr Konrad and Mindcrank end games only
  with The Water Crystal) is allowed in bracket 3.
- **Extra turns:** "Do you intend to take more than one additional turn?" One
  extra-turn card is fine; two, or one in a deck built to recur it, is not.
- **When Wizards announces a change**, update `tools/brackets.py` first
  (`UPDATED`, `BRACKETS`, `GAME_CHANGERS`, `REMOVED`), then run
  `verify_comparison.py` on every spec and `tools/brackets.py decks/*.md` to
  see which decks and packages it affects.

## Bracket 3 package (bottom of the page)

`bracket3` in the spec is a set of swaps against the deck **as played**
(`played_deck`), shown as the last section of the page. Use it when the user
wants a deck moved up to bracket 3.

- **The rule:** bracket 3 (Clash) allows up to three Game Changers, none from
  the Permanent Fast Mana category, no two-card combos, at most one extra-turn
  card and no mass land denial (see **Brackets**). The page prints the rule
  from `tools/brackets.py`, so the spec doesn't carry it. Get the Game
  Changers from `python3 tools/brackets.py`, never from memory; it changes.
- **What bracket 3 needs is not Game Changers.** It is a faster, more
  consistent version of the same plan: more enablers for the engine, premium
  cheap interaction (the stock lists are short on counterspells and one-mana
  removal), finisher redundancy, and card flow. Add a Game Changer only when it
  does something for this commander (Crop Rotation in a land deck), not because
  a slot is free.
- **Source candidates from EDHREC first:** the commander page's most-played
  cards that the deck doesn't run, with their inclusion rates, then role
  searches for gaps. Read every card's text before it goes in.
- **Budget:** `bracket3.budget_eur` (€30 was used for the first four) covers
  the ten `swaps`. Cards worth more than the whole budget (Field of the Dead,
  Cyclonic Rift) go in `premium`, each with its own cut, so the user can see
  the price and choose. Mark a card the user already owns loose `"owned": true`;
  it costs nothing and stays out of the buy list.
- **Don't add what bracket 3 forbids.** Leave out every two-card combo, early
  or late (Bloodchief Ascension with Mindcrank), and fast-mana Game Changers
  (Ancient Tomb, Chrome Mox, Gaea's Cradle, Serra's Sanctum, the Moxen), and
  say so in `notes`. Flag a borderline card already in the deck (Planetary
  Annihilation) with its replacement.
- **Cuts follow the same rules as any direction:** check the EDHREC rate, don't
  cut a finisher without replacing it, don't cut a card the user deliberately
  brought back, and don't reuse the cut of a pending swap. Count win conditions
  before and after in `win_conditions`.
- **Declining it:** if the user decides a deck stays below bracket 3, set
  `bracket3.declined` to the date and leave the deck file alone. The page keeps
  the package for reference, marked "not planned", and the deck page and buy
  lists leave it out.
- **Applying it:** when the user puts the package into the decks, apply the
  swaps to `decks/<deck>.md` with a changelog entry, set
  `bracket3.applied` to the date, and add the new cards to `inventory.csv`
  (Source `To buy` until the user says they are bought, then the shop and
  date). The page then shows the package as in the deck and compares it with
  the deck before it; the deck page counts the swaps as added and cut.
- `verify_comparison.py` checks the package: every cut is in the played deck,
  100 cards with and without the premium options, colour identity, legality,
  bracket 3 with every option taken (Game Changers, fast mana, two-card
  combos, extra turns), the budget, and win conditions not below the current
  count.

For a new comparison on an already-upgraded deck, point the spec's `deck` at
`decks/<deck>.md` (the current list), not the precon snapshot.

## Spec schema

```jsonc
{
  "title": "Mutant Menace — Upgrade Options",
  "deck": "decks/mutant-menace.md",          // repo-relative path
  "date": "YYYY-MM-DD",
  "budget_eur": 30,                          // optional (or budget_usd); build warns when a direction's cards-in cost exceeds it
  "summary": "One paragraph: what the commander does and the overall plan.",
  "analysis": {
    "notes": ["Curve / mana / weakness observations, one line each"],
    "interaction": [
      {"category": "Spot removal", "stock": 5, "target": "8–10", "low": true, "cards": ["Putrefy", "..."]}
    ],
    "stock_metrics": {"Win conditions": 6, "Spot removal": 5, "Game Changers": 0}   // the "Stock" column of the comparison table
  },
  "core": {                                   // optional; omit or empty swaps if not needed
    "name": "Core interaction package",
    "description": "Why these go in every direction.",
    "swaps": [{"in": "Card In", "out": "Card Out", "why": "..."}]
  },
  "directions": [
    {
      "id": "counters",                       // anchor slug
      "name": "Counter Engine",
      "recommended": true,                    // exactly one direction
      "picked": true,                         // set once the user chooses it: green badge, buy list opens by default
      "pitch": "One or two sentences on the plan.",
      "plays_like": "Short phrase for the comparison table",
      "metrics": {"Win conditions": 6, "Spot removal": 9, "Game Changers": 0},   // same keys as stock_metrics
      "win_conditions_note": "Only when Win conditions drops below stock: why that is acceptable.",
      "how_to_play": {                        // collapsible guide under the direction (open when picked)
        "summary": "One line: how this version wins, naming the finishers.",
        "sections": [{"title": "Turns 1–3", "points": ["Short, concrete play tips naming the deck's cards"]}]
      },
      "swaps": [{"in": "Card In", "out": "Card Out", "why": "...", "pending": true}]   // pending: optional, recommended but not bought or applied yet
      // any swap (core, direction, deck_changes, bracket3) may add "dependency_note": "..." — why a cut the dependency check flags is fine: an accepted cost or a change of plan
    }
  ],
  "recommendation": "Which direction and why, in one or two sentences.",
  "played_deck": "decks/mutant-menace.md",    // the deck as played; deck_changes and bracket3 are checked against it
  "deck_changes": [                           // swaps made in the deck file after the picked direction
    {"date": "YYYY-MM-DD", "in": "Card In", "out": "Card Out", "why": "..."}
  ],
  "bracket3": {                               // optional; swaps against played_deck, last section of the page
    "name": "Bracket 3 package", "date": "YYYY-MM-DD", "budget_eur": 30,   // the page adds the rule from tools/brackets.py
    "description": "What the package does for this deck.",
    "notes": ["Caveats: borderline cards, combos left out, what to buy first"],
    "win_conditions": {"now": 6, "after": 10},
    "swaps": [{"in": "Card In", "out": "Card Out", "why": "...", "owned": true}],   // owned: optional
    "premium": [{"in": "Expensive Card", "out": "Card Out", "why": "..."}]
  }
}
```

The build script adds the curve, average MV and costs for each direction. Don't
put those numbers in the spec.

## Viewer

`tools/comparison_template.html` is the single template for every comparison.
Change the look there; don't edit generated `.html` files.

Builds are deterministic: `generated` in the page data comes from the spec's
`date`, and the site footer prints the date of the price snapshot instead of the
build clock, so rebuilding an unchanged tree produces byte-identical files. The
generated page is not committed. The website publishes it only while the spec
has no picked direction. Every page has the
same sections: header with commander, stock analysis (curve and interaction
table), comparison table (avg MV, cost in, value out, metrics), curve per
direction against stock, core package, then each direction as OUT → IN card
pairs, with an expandable buy list for each direction: a price table and a
Cardmarket-ready text box with a Copy button, then a collapsible How to play guide. After the directions come **Later changes** (`deck_changes`) and, last, the **Bracket 3 package** (`bracket3`) with its Game Changer count, buy list, swaps and premium options. Clicking a card opens a large image, showing both faces for
double-faced cards.

## Website

The repo is published at https://mtg.grontved.xyz by GitHub Actions
(`.github/workflows/pages.yml` runs `tools/build_site.py` on every push to
`main`). Pushing a changed deck file, comparison spec or inventory is enough;
there's nothing to deploy by hand.

The site shows only what the user chose. Directions that weren't picked, a
declined `bracket3`, premium options, stock analysis and buy lists stay in the
spec and the local viewer. Each deck page (`decks/<deck>.html`) has three parts:

- **How to play**: the picked direction's `how_to_play` (summary, `pitch`,
  then each section as a numbered step), plus the applied package's `notes`.
  Notes that start with "Changed on" are history and are left out. Card names
  in any text are linked for a hover preview; names no longer in the deck are
  struck through.
- **Swaps**: the deck as it is now against `decks/precon/<deck>.md`, grouped
  by card type. Each card that wasn't in the precon is paired with the precon
  card whose slot it ended up in (`net_swaps` follows A -> B -> C as A -> C,
  and joins slots when a cut precon card comes back), with the `why` of the
  swap that brought it in and a tag for where it came from (core, direction,
  bracket 3 or the date of a deck change). Swaps that were later undone don't
  appear here. Pending swaps and an unapplied package show at the end as
  "Planned", with their cuts marked in the decklist.
- **Decklist**: the current list (cards new since `decks/precon/<deck>.md`
  marked) as text or card images, with a Copy button.
- **History**: git-log style, newest first. Each package and each date of
  `deck_changes` is one entry of + / − lines, down to the stock precon. No
  whys; it is the record, including swaps that were undone.

`inventory.html` is the bulk list: loose cards by default, with chips for each
deck and for everything. While a spec has no picked direction, the deck page
links to the full comparison, published at `comparisons/<deck>.html`. Styles
and scripts live in `tools/build_site.py` (`TOKENS`, `NAV_CSS`, `CSS`, `JS`);
`tools/comparison_template.html` uses the same tokens. To preview locally:
`python3 tools/build_site.py && xdg-open _site/index.html`.
