---
name: deck-building
description: Change, review or build one of the user's Magic decks in decks/ using the cards they own. Use when the user asks to swap a card, apply swaps they chose, review or tune a deck, find what to cut or add, fix a mana base, find cards in the collection for a deck, build a new deck (Commander, Oathbreaker or another format) from the collection or with cards to buy, or rename a deck. For a precon's three-direction upgrade page use deck-comparison instead.
---

# Deck building

A deck is a file in `decks/` and the cards in its box. Every change goes
through the same four stages: **read** the deck, **find** candidates in the
collection and then among all cards, **decide** with the user, **apply** with
`tools/swap.py`. Skip straight to **Apply** when the user already named the
swap.

`principles.md` (next to this file) has the judgement: what a plan needs, how
to count win conditions, which cuts hurt the cards that stay, how to word a
card search. Read it before choosing cards.

## Read the deck

```
python3 tools/deck_stats.py "<Deck>"            # types, curve, colours: symbols against sources
python3 tools/deck_stats.py "<Deck>" --list     # the list as plain text
```

- Read the deck file's header (`Plan`, `Status`, `Bracket`) and its
  **Changelog**: it says what was tried, what the user brought back and why.
  Don't propose a swap the changelog shows was undone.
- Call `mcp__mtg-search__get_deck` with the `--list` text and the deck's
  format. It returns a role for every card (removal, ramp, card draw,
  evasion…), which is how to count categories without guessing, and the rule
  breaks it can see. Deck size and copies for Oathbreaker are checked by
  `tools/check_inventory.py`, not by `get_deck`.
- `python3 tools/deck_stats.py "<Deck>" --text 'REGEX'` counts cards by what
  their text says (`"flying|can't be blocked"` for evasion).
- A Commander deck: `python3 tools/brackets.py decks/<deck>.md` for its
  bracket, Game Changers and combos.

Then say what the deck is short of, against its plan. Targets for a
100-card Commander deck at a casual table, and the same scaled to 60 cards:

| Category | Commander (100) | Oathbreaker (60) |
|---|---|---|
| Lands | 36–38 | 22–24 |
| Ramp | 8–10 | 3–5 |
| Card draw / advantage | 8–10 | 5–6 |
| Spot removal | 8–10 | 4–6 (the Signature Spell can be one) |
| Board wipes | 2–3 (fewer when going wide) | 0–2 |
| Protection | 2–3 | 2–3 (the Oathbreaker is attacked directly) |
| Win conditions | 5–8 across 2+ routes | 3–5 across 2 routes |

Colours: a colour's share of the lands should be near its share of the mana
symbols, and a colour needed on turn one or two wants the most sources.

## Find candidates

In this order, and stop when the need is met:

1. **The collection:** `python3 tools/pool.py "<Deck>" --type … --text '…'
   --mv-max …`. Loose cards cost nothing and are in a box already.
2. **Every card:** `mcp__mtg-search__search_cards`, one need per call, 2–4
   queries worded like rules text, `color_identity` and `format` from the
   deck. `mcp__mtg-search__find_similar` for a better or cheaper version of a
   card already in mind.
3. **Owned? Price?** `python3 tools/pool.py --cards "A" "B" … --deck
   "<Deck>"` on the shortlist.
4. **Read every card you will name**, in and out, with
   `mcp__mtg-search__get_card`. Check a counter, token or trigger doubler
   with `python3 tools/multipliers.py decks/<deck>.md "<card>"` before
   rating it.

`principles.md` has query examples and the rules for choosing cuts. The short
version of the cuts: not a finisher unless one comes in, not a card the
commander or the plan needs, not a card other cards search for or count, and
in a Commander deck check the EDHREC inclusion rate.

## Decide

Show the user a table: card in, card out, why, and **owned (which box) or
price**. Group by the gap each swap fills. Say what the package does to the
curve and the colours, and name anything you are unsure of.

Wait for the user's choice when the swaps are your proposal, and always
before anything is bought. When the user named the swap themselves, check it
(both cards read, legal, owned) and apply it; if the check finds a problem
(the card is in another deck, it breaks the plan), say so instead.

## Apply

```
python3 tools/swap.py "<Deck>" --in "Card In" --out "Card Out" --why "…" --dry-run
python3 tools/swap.py "<Deck>" --in "Card In" --out "Card Out" --why "…"
```

Several swaps decided together go in one call, each with its own `--in
--out --why`, and a `--title` ("Evasion package"). The tool edits the list,
the changelog, the upgrade spec when the deck has one in use, the Tokens
section and the inventory, prints where each card comes from and goes, and
runs the check. Don't make those edits by hand.

- **`--why` is what the user reads later**, in the changelog and on the
  website. One or two sentences: what the card coming in does for this deck,
  and why the card going out is the one to lose. No "better", "synergy" or
  "value" without saying with what.
- **A card that isn't owned** can't come in. A card the user bought is added
  first (`tools/add_cards.py`, see the **collection** skill), a home-printed
  stand-in takes `--proxy`.
- **A card in another deck's box** can't come in either. Say which deck
  holds it and let the user choose: cut it there too (a swap in that deck),
  or a second copy.
- After it: update the header lines a swap can make stale (`Status`, `Plan`,
  for a Commander deck `Game Changers` and `Bracket`; the tool says when a
  Game Changer moved). For a deck with an upgrade spec, run
  `python3 tools/verify_comparison.py comparisons/<deck>-upgrades.json` and
  rewrite a `how_to_play` point that names a card that left.
- Report the swaps, what to do on the table (the tool's "take … from / file …
  behind" lines), and the check's result. Then commit: `<Deck>: +In / −Out`.

## A new deck

1. **Agree the frame** with the user: format, the card it is built around,
   the plan in a sentence, and whether it is built only from the collection
   or with a budget to buy.
2. **What is there:** `python3 tools/pool.py --identity WUG --format
   oathbreaker` (add `--type`, `--text`), then `--everywhere` to see what
   other decks hold. Cards in another deck stay there unless the user says
   otherwise: a card is in one place.
3. **Build to the table above**: lands first (count and colours), then the
   plan's enablers, payoffs and finishers, then interaction and card draw.
   Search for the gaps as in **Find candidates**.
4. **Write `decks/<slug>.md`** by hand, in this shape (the header lines are
   free text except `Format`, `Colour identity` and `Proxies`):

   ```
   # Deck Name

   - **Oathbreaker:** Tamiyo, Field Researcher
   - **Signature Spell:** Swords to Plowshares
   - **Colour identity:** White / Blue / Green (Bant)
   - **Format:** Oathbreaker · 60 cards
   - **Origin:** Built from the collection (YYYY-MM-DD), not a precon
   - **Plan:** Two or three sentences: what the deck does and how it wins.
   - **Status:** …

   ## Oathbreaker (1)
   1 Tamiyo, Field Researcher

   ## Signature Spell (1)
   1 Swords to Plowshares

   ## Creatures (28)
   1 Card Name
   …
   ## Lands (23)
   …
   ## Changelog
   - YYYY-MM-DD — First list: … (what it is built around, what was bought for it)
   ```

   A Commander deck has `## Commander (1)` and `- **Commander:**`,
   `- **Bracket:**` and `- **Game Changers:**` lines instead.
   `python3 tools/decks.py --formats` lists the formats and their rules.
5. **Only owned cards are on a list.** A card still to be bought isn't:
   while a deck is a plan, keep the list in the conversation (or the user's
   notes), price it with `tools/pool.py --cards`, and write the deck file
   once the cards are in the inventory. Don't add a deck file with unowned
   cards, and don't add inventory rows for cards that aren't ordered.
6. `python3 tools/sync_inventory.py` (the loose copies move into the new
   box), `python3 tools/tokens.py`, `python3 tools/check_inventory.py`, add
   the deck to the table in `README.md`, commit. Give the user the list of
   cards to pull, by box and divider: `python3 tools/storage.py "<name>"`
   for a few, or the `Loose → <Deck>` moves `sync_inventory.py --dry-run`
   prints before you run it for real.

## Renaming or removing a deck

The deck's title is its Location in `inventory.csv`, so both change together.

- **Rename:** rename the file (and `decks/precon/<slug>.md`,
  `comparisons/<slug>-upgrades.json` with its `deck` and `played_deck` paths,
  when they exist), change the `# Title`, then
  `python3 tools/sync_inventory.py --rename "Old Name" "New Name"`. Update
  the table in `README.md` and add a changelog line to the deck.
- **Take a deck apart:** ask first. Delete the file, then
  `python3 tools/sync_inventory.py --rename "Old Name" Loose`, and give the
  user where the cards go (`python3 tools/storage.py` per card, or the
  boxes page).

Then `python3 tools/check_inventory.py` and commit.
