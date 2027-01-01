# Storage

Where the loose cards live: the boxes, and the dividers in each, front to back. Every card that isn't in a deck's box (`Loose` in `inventory.csv`) goes behind exactly one divider, and the rule needs only the card in your hand:

1. A token goes behind **Tokens**, a basic land behind **Basic lands**, a single bought from a shop behind **Singles**.
2. Anything else goes behind the divider that names its **set code** (bottom left on the card), in **collector number** order (the number next to it).
3. A set with no divider goes behind **Other sets**, in alphabetical order.

New cards never move old ones: a new set is a new line here (and a new divider), and a box that fills up is a new `## Box`. `python3 tools/storage.py` prints what is where and how much room is left.

Each divider is a line `- Name` followed by what it holds in backticks: set codes, `tokens`, `basics`, `from <Source>` (the Source column of the inventory) or `other`, separated by commas. Inside a divider the cards are in the order of that list, each set by collector number and everything else by name.

## Box 1 (holds 400)
- The Hobbit `HOB`
- Crimson Vow `VOW, PVOW`
- Avatar: The Last Airbender `TLA, TLE`

## Box 2 (holds 400)
- Star Trek `TRK`
- Marvel Super Heroes `MSH, MAR`
- Tokens `tokens`

## Box 3 (holds 400)
- Singles `from CardTrader`
- Commander precon leftovers `TRC, PIP, FIC, EOC, EOE, MSC`
- Other sets `other`
- Basic lands `basics`
