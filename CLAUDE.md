# MTG collection and decks

A Magic: The Gathering collection: the decks in `decks/`, every owned card in `inventory.csv`, the storage boxes in `storage.md`, and the site built from them (https://mtg.grontved.xyz, rebuilt on every push to `main`). `README.md` describes the files; this page is how to work in the repo.

## The one rule

**A card is in one place.** Every owned copy is one row of `inventory.csv` with a Location: a deck's box, or `Loose`. A deck holds exactly the cards on its list. Two decks list the same card only when two copies are owned. `python3 tools/check_inventory.py` enforces this and runs on every push.

## Which task, which way

| The user asks to… | Do this |
|---|---|
| swap a card, apply a swap they decided on | `python3 tools/swap.py "<Deck>" --in … --out … --why …` (skill: **deck-building**) |
| review or tune a deck, find swaps, "what should I cut" | skill **deck-building** |
| build a new deck, from the collection or with a buy list | skill **deck-building** |
| upgrade a precon: three directions to compare on a page | skill **deck-comparison** |
| add cards: packs, an order of singles, a Sorted export | `python3 tools/add_cards.py …` (skill: **collection**) |
| fix the inventory, a printing, "where is card X", boxes and dividers | skill **collection** |
| change how the site or a tool works | edit `tools/`, run `python3 tools/test_inventory.py`, build the site and look at the page |

## Cards: look them up, never recall them

Card names, rules text, colour identity, legality and prices from memory are the usual source of mistakes here. Use the tools in this order:

1. **What do I already own?** `python3 tools/pool.py "<Deck>" --type … --text '…'` lists the loose cards that fit a deck with their rules text and where they stand. Look here before proposing a buy.
2. **What exists?** `mcp__mtg-search__search_cards`: one need per call, one or two queries worded like rules text ("Creatures you control with +1/+1 counters on them can't be blocked."), with `color_identity` and `format` set from the deck. It ranks by how well the text matches, not by how good, popular or cheap a card is, and more queries in a call dilute each other. `mcp__mtg-search__find_similar` on the best card already known for the job is often the better search.
3. **Do I own what the search found, and what does it cost?** `python3 tools/pool.py --cards "A" "2 B" … --deck "<Deck>"`: ✓ loose, ✗ only in another deck's box (not available), € to buy with the cheapest price, ⊘ the deck can't play it (banned, outside its colours).
4. **The deck itself:** `python3 tools/deck_stats.py "<Deck>"` for the rules check, curve, types and colours, and `--cards` for every card's whole rules text in one call; `mcp__mtg-search__get_deck` with the output of `deck_stats.py "<Deck>" --list` for each card's role.
5. **Read the whole card before it goes in or comes out.** `pool.py` and `deck_stats.py --cards` print the whole rules text. Search results shorten it: use `mcp__mtg-search__get_card` for a card you only saw there, and whenever rulings or legality decide the answer (read its `legality:` block; the short `legal:` line leaves formats out).

`python3 tools/pool.py --any …` looks through every card by exact colours, wording and price, which the search can't. A deck that isn't built yet is a draft file outside the repo; `deck_stats.py` and `pool.py --cards --deck` take its path.

If the mtg-search tools aren't connected, say so and use the Scryfall API (`https://api.scryfall.com/cards/named?exact=…`, `/cards/search?q=…`); don't fall back to memory.

## Changing things

- **A deck list changes only through `tools/swap.py`** (or `tools/apply_direction.py` for a whole picked direction). It edits the list, the section counts, the changelog, the upgrade spec, the tokens and the inventory together. Edit a deck file by hand only for its header lines, the command zone, or a brand new deck.
- **Never edit the Location column by hand.** `tools/sync_inventory.py` moves copies after a list changed; `swap.py` and `add_cards.py` run the same moves.
- **Rows are never deleted for cards that are still owned.** A cut card goes `Loose`. A row goes only when the card was never owned (a scan mistake) or has left the collection, and the user says so.
- **Don't guess a printing.** Set and Number say which copy is owned and which picture the site shows. Ask, or leave Set empty.
- **Before every commit:** `python3 tools/check_inventory.py` passes (the data), and `python3 tools/test_inventory.py` when anything in `tools/` changed (the tools). After a change to a deck with an upgrade spec, also `python3 tools/verify_comparison.py comparisons/<deck>-upgrades.json`.
- **Numbers come from tool output**, not from counting in your head: section counts, totals, prices, what a swap does to the curve. A count no tool gives (finishers, protection) is stated with the cards named.
- Tell the user what to do on the table: `swap.py` and `add_cards.py` print which box and divider each card comes from or goes behind. Pass that on.

## What the user decides

Ask before: buying anything or writing a buy list to a file, cutting a card the user brought back or named as a favourite, bringing back a card the changelog shows they cut, moving a card out of another deck, raising a deck's bracket, deleting a deck or inventory rows. Otherwise proceed and report.

A swap the user names themselves is their decision, including a cut of a card they once brought back: check it, apply it, and say what it costs. Swaps you propose wait for their choice.

When a count or a fact about the collection is in doubt (two copies or three?), say what the inventory shows and ask; don't commit a guess and revert it.

## State of the decks (2027-01-01)

- **World Shaper** is the only upgraded precon. **Counter Blitz, Landing Party, Mutant Menace** are their stock lists; their specs in `comparisons/` are `"shelved"` and the singles bought for them are loose.
- **Counter Intelligence** is an Oathbreaker deck built from the collection, with no precon and no spec: its changelog is the record.
- Brackets, Game Changers: `python3 tools/brackets.py` (rules of 2026-12-14). Never from memory.

## Git

Work on the session's branch; commit with a subject like `Counter Intelligence: +Hardened Scales / −Primal Vigor` or `Inventory: five singles from CardTrader (2027-01-01)`. Open a PR or merge only when the user asks. `.cache/`, `_site/` and `comparisons/*.html` are generated and ignored.
