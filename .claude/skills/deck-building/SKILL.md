---
name: deck-building
description: Change, review or build one of the user's Magic decks in decks/ using the cards they own. Use when the user asks to swap a card, apply swaps they chose, find swaps, review or tune a deck, find what to cut or add, fix a mana base, find cards in the collection for a deck, build a new deck (Commander, Oathbreaker or another format) from the collection or with cards to buy, or rename or take apart a deck. For a precon's three upgrade directions on a comparison page use deck-comparison instead.
---

# Deck building

A deck is a file in `decks/` and the cards in its box. Which part of this
page applies:

| The user… | Go to |
|---|---|
| named the swap ("put X in for Y") | **A swap the user named** |
| wants you to find swaps, review or tune | **Read the deck** → **Find candidates** → **Propose** → **Apply** |
| wants a new deck | **A new deck** |
| renames or takes apart a deck | **Renaming or removing a deck** |

`principles.md` (next to this file) is the judgement: what a plan needs, how
to count win conditions, which cuts hurt the cards that stay, how to word a
card search. Read it before *choosing* cards.

## A swap the user named

1. **Which deck, which way round.** The deck is the one that lists the card
   going out (`python3 tools/storage.py "<card>"` says where every copy is).
   In "swap X for Y" the card on the deck's list is the one going out; if
   both or neither are on it, ask.
2. **Dry run:**
   `python3 tools/swap.py "<Deck>" --in "Card In" --out "Card Out" --why "…" --dry-run`.
   It refuses a card that is banned, outside the deck's colours, already on
   the list, or without a loose copy, and says why. Pass a refusal on to the
   user with the way out (the card is in another deck: cut it there or buy a
   second copy; it isn't owned: add the purchase first). Don't work around
   it.
3. **Read the "second look"** it prints and the rules text of both cards
   (`python3 tools/pool.py --cards "In" --deck "<Deck>"` for where the card
   is, `python3 tools/deck_stats.py "<Deck>" --name 'Out'` and `get_card`
   for the texts). The user decided the swap: what you find **informs your
   report, it doesn't block the swap.** Apply it, and say in one or two
   lines what it costs (a finisher fewer, a card the changelog shows they
   brought back, a payoff from the thin side). Ask first only when the swap
   falls under *What the user decides* in `CLAUDE.md`, or looks like a slip
   (the card does the opposite of what they said they wanted).
4. **Apply** as under **Apply** below.

## Read the deck

```
python3 tools/deck_stats.py "<Deck>"           # rules check, types, curve, colours: symbols against sources
python3 tools/deck_stats.py "<Deck>" --cards   # every card with its whole rules text, by type
```

- `--cards` is how to read the deck: one call, instead of looking up sixty
  cards. `--text 'REGEX'`, `--name`, `--type creature`, `--mv-max 2` narrow
  it. A `--text` count is the cards that *mention* something, not the cards
  that have it ("flying" also matches a card that gives flying to others):
  read the matches before quoting a number.
- Read the deck file's header (`Plan`, `Status`, `Bracket`) and its
  **Changelog**: what was tried, what the user brought back, and why.
- Optional, for a 100-card deck's category counts: `mcp__mtg-search__get_deck`
  with the text `deck_stats.py "<Deck>" --list` prints and the deck's
  `format` gives a role for every card. The roles are fine-grained
  (`repeatable-pure-draw`, `gives-hexproof`, `hatebear`): map them onto the
  table below yourself, and there is no finisher role. For a 60-card deck
  you have read with `--cards` it adds little. It doesn't check deck size or
  copies for Oathbreaker; `deck_stats.py` does.
- No tool counts finishers, protection or card draw for you. Count them from
  the `--cards` text by the rules in `principles.md`, and **name the cards
  you counted** so the user can check the number.
- A Commander deck: `python3 tools/brackets.py decks/<deck>.md` for its
  bracket, Game Changers and combos.

Then say what the deck is short of, against its plan and against the user's
complaint if they made one. Usual numbers at a casual table:

| Category | Commander (100) | Oathbreaker (60) |
|---|---|---|
| Lands | 36–38 | 22–24 |
| Ramp | 8–10 | 3–5 |
| Card draw / advantage | 8–10 | 5–6 |
| Spot removal | 8–10 | 4–6 (the Signature Spell can be one) |
| Board wipes | 2–3 (fewer when going wide) | 0–2 |
| Protection from spells | 2–3 | 2–3 |
| Protection from attackers | as the commander needs | 2–3: the Oathbreaker is attacked directly |
| Win conditions | 5–8 across 2+ routes | 3–5 across 2 routes |

A category that *is* the deck's plan runs far over its row (ramp in a
landfall deck); that is not a fault. The rows count cards, not cover: three
protection cards in sixty are rarely in hand when needed, so when the user
names a weakness, believe them over the row and look for what the deck does
about it *every* game (the command zone, a whole class of cards). Colours: a colour's share of the lands
should be near its share of the mana symbols, and a colour needed on turn
one or two wants the most sources. Also ask what each source of card draw or
mana *depends on*: six draw effects that all need combat damage are no card
draw once the board is behind.

## Find candidates

1. **The collection:** `python3 tools/pool.py "<Deck>" --type … --text '…'
   --mv-max …`. Loose cards cost nothing and are in a box already. Add
   `--brief` when a pattern is broad (`--text draw` is sixty cards), then
   read the likely ones in full with `--name`. A card marked "<Deck>: cut
   <day>" was in the deck before: read that changelog entry (the dry run in
   step 5 quotes it), and when you can't tell whose choice a card was, name
   it to the user instead of deciding.
2. **Every card**, also when the collection has an answer: one
   `mcp__mtg-search__search_cards` call per gap (one or two queries worded
   like rules text, `color_identity` and `format` from the deck) shows
   whether a much better card costs a few cents. `find_similar` on the best
   card you have for the job is often the better search.
3. **Owned? Price?** `python3 tools/pool.py --cards "A" "B" … --deck
   "<Deck>"` on the shortlist.
4. **Choose the cuts** from `deck_stats.py "<Deck>" --cards`, by the rules
   for cuts in `principles.md`.
5. **Dry-run the package** before showing it:
   `python3 tools/swap.py "<Deck>" --in … --out … --why … [repeat] --dry-run`.
   It checks legality, colours and ownership, and prints the deck before and
   after (types, average mana value, mana symbols), what depends on a card
   going out, what an incoming doubler multiplies, and where each card is.
   Fix what it flags or be ready to say why it's fine.

`principles.md` has the patterns, the search advice and when `get_card` is
still needed.

## Propose

Show the user a table: card in, card out, why, and **where it is (box ·
divider) or what it costs**. Group by the gap each swap fills. Then:

- what the package does to the deck, from the dry run's before-and-after
  line (don't do this arithmetic by hand);
- anything that reverses the changelog (a cut card coming back, a card the
  user chose going out), named as such, as the user's call;
- what you are unsure of;
- cards worth buying, if the search found clearly better ones: name and
  price, as an option. That is not a buy list.

Then wait. Nothing is applied on a proposal, and nothing is bought, until
the user chooses.

## Apply

```
python3 tools/swap.py "<Deck>" --in "Card In" --out "Card Out" --why "…"
```

Several swaps decided together go in one call, each with its own `--in
--out --why`, and a `--title` ("Evasion package"). The tool edits the list,
the changelog, the upgrade spec when the deck has one in use, the Tokens
section and the inventory, prints where each card comes from and goes, and
runs `check_inventory.py`. Don't make those edits by hand.

- **`--why` is what the user reads later**, in the changelog and on the
  website. One or two sentences: what the card coming in does for this deck,
  and why the card going out is the one to lose. No "better", "synergy" or
  "value" without saying with what.
- **A card that isn't owned** can't come in. A card the user bought is added
  first (`tools/add_cards.py`, the **collection** skill); a home-printed
  stand-in takes `--proxy`.
- **Afterwards, by hand:**
  - the header lines the swap made untrue: `Plan` if the plan changed,
    `Status` only where it names a card that moved or a count that changed
    (keep its wording otherwise), and for a Commander deck `Game Changers`
    and `Bracket` when the tool says a Game Changer moved;
  - for a deck with an upgrade spec: reword the spec texts the second look
    listed as naming the card that left, where they are no longer true
    (`how_to_play` first: the user plays from it), then
    `python3 tools/verify_comparison.py comparisons/<deck>-upgrades.json`.
- **Report** the swaps, what to do on the table (the tool's "take … from /
  file … behind" lines), and that the check passed. Commit:
  `<Deck>: +In / −Out`.

## A new deck

A deck file lists only owned cards (the check fails otherwise), so a new
deck starts as a **draft outside the repo** and becomes a file in `decks/`
when its cards are in the inventory.

1. **The frame.** Format, colours, the card it is built around, the plan in
   a sentence, and whether it is built only from the collection or with a
   budget. When the user leaves the build-around card to you, look first and
   propose: what the loose pile is good at (`python3 tools/pool.py
   --identity RG --format oathbreaker --compact` is the whole pile as name,
   cost and rules text, about 35 KB for two colours; read it once and note
   the themes), and the candidates for the command zone
   (`python3 tools/pool.py --any --identity RG --exact --format oathbreaker
   --type planeswalker` lists every one there is with its text and price;
   drop `--exact` for a card of fewer colours, which makes the whole deck
   those colours). `get_card` for the one you pick: its rulings and its
   `legality:` block.
   - The format's rules: `python3 tools/decks.py --formats`. In Oathbreaker
     the Oathbreaker is a planeswalker and sets the colour identity, and the
     Signature Spell is an instant or sorcery inside it that can only be
     cast while the Oathbreaker is on the battlefield, so pick a spell the
     plan wants every time the Oathbreaker is out.
2. **Build to the table above**: lands first (count and colours), then the
   plan's enablers, payoffs and finishers, then interaction and card draw.
   Collection first, then search for the gaps, as in **Find candidates**.
   Cards in another deck's box stay there: a card the plan wants that is
   only there (✗) is a second copy to buy, priced as such, with "or move it
   from <Deck>" offered as the cheaper choice for the user to make.
   **Basic lands are counted like any card**: the deck needs loose ones, and
   a green deck with two loose Forests needs eight more.
3. **Write the draft** as a deck file in the scratchpad, in this shape (the
   header lines are free text except `Format`, `Colour identity` and
   `Proxies`):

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
4. **Check the draft with the tools, not by counting:**

   ```
   python3 tools/deck_stats.py <scratchpad>/draft.md             # rules (size, copies, colours, bans, command zone), curve, colours
   python3 tools/pool.py --cards --deck <scratchpad>/draft.md    # every card: loose, in another deck, to buy; the totals
   ```

   Quote section counts, card counts and prices from these outputs. The
   `--cards` totals count cards: "✓ 45 cards" of a 60-card list is 45 from
   the loose pile.
5. **Propose it**: the list by section with ✓ / ✗ / € marks, how it plays
   (engine, finishers and routes, the board it wants), how it stands against
   the table, what it costs in total (cards to buy **and** second copies;
   prices are the cheapest printing, without shipping), what you are unsure
   of, and where the owned cards are. Every choice you made for the user is
   listed as a question they can overturn.
6. **When the user says buy:** give them the list (`pool.py --cards --deck
   <draft> --wants` prints it one card a line, as a shop's wish list or
   deck import takes it). Writing it to a file is only on request.
7. **When they have ordered:** add the cards (`tools/add_cards.py`, the
   **collection** skill; its `pool.py --cards … --deck` check takes the
   draft's path) and commit that on its own: `Inventory: …`.
8. **When every card is in the inventory:**
   - bring the draft up to date (`Status`: assembled or what is still in
     the post; the changelog's first entry) and copy it to
     `decks/<slug>.md`. The name is the user's; when they gave none, pick a
     short one and say it is a placeholder;
   - `python3 tools/sync_inventory.py`: the loose copies move into the new
     box, and it prints the **pull list**: every copy to take, by box and
     divider, with set and number;
   - `python3 tools/tokens.py decks/<slug>.md`, then
     `python3 tools/check_inventory.py`;
   - add the deck to the table in `README.md` and to *State of the decks*
     in `CLAUDE.md`; commit: `<Deck>: new <format> deck around <card>`.

## Renaming or removing a deck

The deck's title is its Location in `inventory.csv`, so both change together.

- **Rename:** rename the file (and `decks/precon/<slug>.md`,
  `comparisons/<slug>-upgrades.json` with its `deck` and `played_deck` paths,
  when they exist), change the `# Title`, then
  `python3 tools/sync_inventory.py --rename "Old Name" "New Name"`. Update
  the table in `README.md` and add a changelog line to the deck.
- **Take a deck apart:** ask first. Delete the file, then
  `python3 tools/sync_inventory.py --rename "Old Name" Loose`, and tell the
  user where the cards go (`python3 tools/storage.py "<card>"` for a few;
  the boxes page of the site for all).

Then `python3 tools/check_inventory.py` and commit.
