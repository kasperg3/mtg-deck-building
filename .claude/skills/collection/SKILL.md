---
name: collection
description: Keep the user's Magic card inventory (inventory.csv) and storage boxes (storage.md) right. Use when the user adds cards (booster packs, a precon, singles ordered from a shop, a CSV export from the Sorted or Dragon Shield scanner app), says an order arrived, corrects a printing, count or set, asks where a card is or what they own, or changes the storage boxes and dividers.
---

# The collection

`inventory.csv` is every card owned, one row per stack of identical copies in
one place:

```
Count, Name, Set, Number, Location, Source, Acquired, Notes
```

- **Set, Number**: the printing. Scryfall's set code and the collector
  number (bottom left on the card); Number only where the set has the card in
  several versions. The site shows this printing's picture.
- **Location**: a deck's name or `Loose`. Never typed by hand: the tools move
  copies when a list changes.
- **Source**: `Bulk` for packs, `<Deck> precon`, or the shop (`CardTrader`).
  It decides the divider: singles from a shop stand behind **Singles**.
- **Acquired**: the day. **Notes**: free text (`foil`, what it was bought
  for, price, condition).

## Adding cards

Always `tools/add_cards.py`, never rows typed into the file. It checks every
line against Scryfall (name, that the set has the card, that the number is in
the set), writes nothing when one line is wrong, and prints the **filing
list**: which box and divider each card goes behind, in order. Run with
`--dry-run` first, fix what it reports, run again without it, and give the
user the filing list.

| What arrived | Command |
|---|---|
| Packs of one set | `python3 tools/add_cards.py cards.txt --set TDM` |
| Singles from a shop | `python3 tools/add_cards.py cards.txt --source CardTrader --notes "for <Deck>"` |
| A Sorted / Dragon Shield export | `python3 tools/add_cards.py export.csv`, which lists the scan days; then `--since <day>` or `--bought <day>` |

The list is one card per line: `2 Card Name`, `1 Card Name (TDM) 123`,
`1 Card Name (TDM) 123 *F*` for a foil. Write what the user gave you to a
file in the scratchpad, not in the repo.

- **Only cards the user named or scanned.** Don't fill in a product's
  contents from a published list: what is in the box is what was opened.
- **The printing comes from the user** (the order confirmation, the card's
  bottom-left corner, the scan). When they don't know, leave the set off for
  that line and ask: `python3 tools/printings.py "<Card>"` lists the
  candidates to ask about. The one exception: a card that list shows in a
  single printing gets that printing, since there is nothing to guess.
  `python3 tools/printings.py` alone lists every row not pinned to one
  printing.
- **Singles bought for a deck:** before adding them, run
  `python3 tools/pool.py --cards "A" "B" … --deck "<Deck>"` (for a deck
  that is still a draft, the draft file's path). A ⊘ line is a
  card that deck can't play (banned in its format, outside its colours,
  already on its list). Add it anyway, it is owned, and tell the user.
- `--notes` puts the same note on every row of the run. A note for one card
  (a price, "ships in January") is a hand edit of that row's Notes
  afterwards.
- **Singles count as owned from the day they are ordered**, so a deck can
  list them. Put what is known in the notes (`for Counter Intelligence;
  €0.58; SP; ships in January`) and update the note when they arrive.
- A copy a deck lists and lacks goes straight into that deck's box; the
  rest are `Loose`. To put a bought card into a deck, add it first, then
  `tools/swap.py` (the **deck-building** skill).
- A Sorted export can be the whole collection every time: days already in
  the inventory are refused, so nothing is added twice.

## Corrections

- **Wrong set, number, count, source or note**: edit that row's fields in
  `inventory.csv`. That is the only hand edit; don't touch Location.
- **A card recorded that was never owned**, or the same scan entered twice:
  delete the row (or lower its count), and say in the commit which scan or
  order it came from.
- **A card that is owned but missing**: add it with `add_cards.py` and the
  day it was found.
- **A count or a copy in doubt** ("is that a second copy or the same one?"):
  show the rows (`python3 tools/storage.py "<name>"`) and ask. Don't commit a
  guess.
- **Cards that left the collection** (sold, traded, given away): delete the
  rows only when the user says so.

## Where things are

```
python3 tools/storage.py "card name"      # every copy: which deck box, or which box and divider
python3 tools/storage.py                  # every box, its dividers, the room left
python3 tools/storage.py --box "Box 1"    # a box in the order the cards stand
python3 tools/storage.py --acquired DAY   # where that day's cards go
python3 tools/pool.py "<Deck>" …          # the loose cards a deck could play
python3 tools/pool.py --cards "A" "B"     # owned or not, where, and the price
```

`storage.md` is the map: each `## Box N (holds 400)` and under it the
dividers, front to back, as `- Name` followed by what it holds in backticks
(set codes, `tokens`, `basics`, `from <Source>`, `other`). A loose card's
place follows from the card, so nothing is recorded per card:

1. tokens behind **Tokens**, basic lands behind **Basic lands**, singles
   bought from a shop behind **Singles**;
2. anything else behind the divider that names its set code, by collector
   number;
3. a set without a divider behind **Other sets**, by name.

A new set is a new divider line (the check suggests one at 20 cards); a full
box is a new `## Box` heading with some dividers moved under it. Changing
the layout moves cards on the table: tell the user which.

## After any change

```
python3 tools/check_inventory.py
```

It must pass: every deck holds its whole list, every loose card has a
divider, every row's set and number name a real printing. (`add_cards.py`
doesn't run it for you. `tools/test_inventory.py` tests the tools, not the
data: run it when `tools/` changed.) Then commit with what came in and from
where: `Inventory: five singles from CardTrader (2027-01-01)`.

Tell the user where the cards go (the filing list) and what you still need
from them (printings, a count you couldn't settle).
