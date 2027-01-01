# MTG Collection

Published at **https://mtg.grontved.xyz**: a front page, one page per deck (how to play it, what changed from the precon and why, the current list, where its cards are and a git-style history of every swap) and the bulk list. GitHub Actions (`.github/workflows/pages.yml`) rebuilds it on every push to `main` and weekly for fresh prices.

Tracks the Magic: The Gathering decks and singles I own.

## Decks

| Deck | Format | Built around | Colours | Source |
|------|--------|--------------|---------|--------|
| [World Shaper](decks/world-shaper.md) | Commander | Hearthhull, the Worldseed | BRG | Edge of Eternities precon (2025) |
| [Mutant Menace](decks/mutant-menace.md) | Commander | The Wise Mothman | UBG | Fallout precon (2024) |
| [Counter Blitz](decks/counter-blitz.md) | Commander | Tidus, Yuna's Guardian | WUG | Final Fantasy X precon (2025) |
| [Landing Party](decks/landing-party.md) | Commander | Commander Spock | WUG | Star Trek Commander precon (2026) |
| [Counter Intelligence](decks/counter-intelligence.md) | Oathbreaker | Tamiyo, Field Researcher | WUG | Built from the collection (2026); shares 20 cards with the Commander decks |

## Lists and boxes

A deck file is a **list**: what the deck is meant to hold. A card can be on several lists, so one copy can serve more than one deck. Where each owned copy physically is, is a separate fact, kept in the `Location` column of `inventory.csv`: a deck's box, or `Loose`. One row is one place, so a copy can't be recorded in two.

- `python3 tools/check_inventory.py` is the static check (it also runs on every push, `.github/workflows/check.yml`). It fails when a copy sits in a box whose deck doesn't list it, when a location isn't a deck or `Loose`, when a deck lists a card nobody owns (unless its `Proxies` line names it), or when a deck breaks its format's rules. It prints, per deck, how many of its cards are in its own box and where the rest are.
- `python3 tools/check_inventory.py --pull "<Deck>"` lists what to fetch from which box before playing a deck; `--shared` lists the shared cards.
- `python3 tools/sync_inventory.py --assemble "<Deck>"` records that you did: the deck takes every card it lists, from `Loose` first and then from the other decks' boxes, which are then short of those cards until they are assembled in turn.
- `python3 tools/sync_inventory.py` (no arguments) makes only the moves the lists settle on their own: a card cut from a list goes to `Loose`, and a loose copy goes to a deck that lists it and lacks it. It never takes a shared card out of another deck's box.

## Boxes

The loose cards live in storage boxes with dividers, and [`storage.md`](storage.md) is the map: each box, and its dividers front to back. A loose card's place is not recorded anywhere; it follows from the card, so it can be filed with only the card in hand:

1. a token goes behind **Tokens**, a basic land behind **Basic lands**, a single bought from a shop behind **Singles**;
2. anything else goes behind the divider that names its **set code** (bottom left on the card), by **collector number**;
3. a set without a divider goes behind **Other sets**, by name.

The [Boxes page](https://mtg.grontved.xyz/boxes.html) shows every box, its dividers and the cards behind each in the order they stand, with a search; the bulk list's *Where* column names the box and divider of each loose card; [labels.html](https://mtg.grontved.xyz/labels.html) prints labels for the boxes and dividers.

- `python3 tools/storage.py` prints every box with its dividers and the room left; `python3 tools/storage.py "card name"` says where every copy of a card is; `--box "Box 1"` lists a box in order.
- **New cards:** put them in a text file, one per line (`2 Card Name`, or `1 Card Name (SET) 123` as deck sites and scanner apps export), and run `python3 tools/add_cards.py cards.txt --set <SET>` for packs or `--source <Shop>` for singles. Every line is checked against Scryfall, the cards are added to `inventory.csv`, and it prints the filing list: which box and divider each card goes behind, in order. `--dry-run` shows the list without writing.
- **From the Sorted app:** export the collection as CSV and run `python3 tools/add_cards.py export.csv`. It lists the days the export holds scans from and how many of each are already in the inventory; `--since <day>` (or `--bought <day>`) then adds the newer scans with their set, collector number, foil finish and day. The whole collection can be exported every time: days that are already in are refused, so nothing is added twice. Cards in one of the app's folders are left out unless `--folder <name>` asks for them.
- **A new set** is a new line in `storage.md` (``- Set Name `SET` ``) and a new divider; until then its cards go behind *Other sets*, and the check suggests a divider once there are 20 of them. **A full box** is a new `## Box N (holds 400)` heading with some dividers moved under it. Old cards never have to be re-sorted.
- `check_inventory.py` fails when a loose card has no divider, or when `storage.md` puts one thing behind two dividers.

## Formats

A deck's `- **Format:**` line picks its rules from `tools/decks.py` (`python3 tools/decks.py --formats` prints them): Commander, Oathbreaker, Brawl, Standard Brawl, Pauper Commander, and the 60-card formats (Standard, Pioneer, Modern, Legacy, Vintage, Pauper) with four-ofs and a `## Sideboard`. The command zone is whatever the format calls it: `## Commander`, or `## Oathbreaker` and `## Signature Spell`. A deck with no file in `decks/precon/` didn't start as a precon: its page shows the list, where its cards are and every token it makes, without the swaps-from-the-precon sections.

## Layout

- `decks/` — one file per deck as I play it. Card lines use `<qty> <name>` so each section can be pasted into Moxfield/Archidekt import. The Tokens section lists the tokens the deck makes that the precon didn't come with (every token, for a deck that wasn't a precon); the changelog records every swap.
- `decks/precon/` — stock precon snapshots, for the decks that started as one; upgrade comparisons are computed against these.
- `inventory.csv` — every card I own (decks and loose singles in one list): `Count, Name, Set, Number, Location, Source, Acquired, Notes`. **Set** and **Number** say which printing the copies are: Scryfall's set code and the collector number (bottom left on the card), the number only where the set has the card in more than one version (showcase, borderless, extended art, surge foil). **Location** is the deck box the copies are physically in, or `Loose`; **Source** is where they came from (e.g. `World Shaper precon`, `Cardmarket`). Run `python3 tools/sync_inventory.py` after any deck change and `python3 tools/check_inventory.py` to verify.
- `tools/printings.py` — matches each inventory row to one Scryfall printing, so the site shows the copy I own: on a deck's page the copy in its box, in the bulk list each row's own. `python3 tools/printings.py` lists the rows that aren't pinned to one printing (no set, or a set with several versions and no number); `python3 tools/printings.py "Card Name"` lists a card's printings with their set codes and numbers. A row without a set gets a stock picture. `check_inventory.py` fails when a row's set never had that card, or its number isn't in the set.
- `storage.md` — the storage boxes and their dividers (see Boxes above). `tools/storage.py` places the loose cards behind them; `tools/add_cards.py` adds a purchase and prints where each card goes.
- `tools/decks.py` — the deck file format and the formats' rules; every other tool reads decks through it. `tools/inventory.py` — the location rules shared by `sync_inventory.py` and `check_inventory.py`. `python3 tools/test_inventory.py` runs their tests.
- `comparisons/` — upgrade proposals. `<deck>-upgrades.json` is the spec; `<deck>-upgrades.html` is the generated viewer for choosing a direction (local only, not committed; open it in a browser).
- `tools/build_comparison.py` — builds a comparison page: `python3 tools/build_comparison.py comparisons/<deck>-upgrades.json`. Card images and cheapest paper prices (USD/EUR) come from Scryfall bulk data, cached locally in `.cache/` (not in git) and downloaded automatically when missing or a week old. `python3 tools/build_comparison.py --refresh` downloads it up front.
- `tools/build_buylist.py` — writes a buy list into `buylists/` for a picked direction: `python3 tools/build_buylist.py comparisons/<deck>-upgrades.json:<direction-id> ...`.
- `tools/apply_direction.py` — applies a picked direction to `decks/<deck>.md` (regrouped list + changelog): `python3 tools/apply_direction.py comparisons/<deck>-upgrades.json <direction-id>`.
- `tools/tokens.py` — rewrites the `## Tokens` section of every deck file: `python3 tools/tokens.py` after any deck change (`--check` only reports). A token is new when a card in the deck creates it and no card in `decks/precon/<deck>.md` does; token data comes from Scryfall and is cached in `.cache/tokens.json`. The deck page shows the section under the decklist.
- `tools/brackets.py` — the Commander Brackets rules and the Game Changers list by category, as of the 2026-12-14 update (Scryfall's flag lags, so this file overrides it). `python3 tools/brackets.py` prints them; `python3 tools/brackets.py decks/*.md` checks each deck against the bracket its file declares, with two-card combos from [Commander Spellbook](https://commanderspellbook.com) (`tools/combos.py`, cached in `.cache/combos.json`). `tools/verify_comparison.py` runs the same checks with rules text (extra turns, mass land denial).
- `tools/build_site.py` — builds the website into `_site/`: front page, `decks/<deck>.html`, `inventory.html` (the bulk list), `boxes.html` and `labels.html` (the storage boxes and their printable labels). It shows only what was chosen; `comparisons/<deck>.html` is published only while a deck has no picked direction. Preview locally with `python3 tools/build_site.py && xdg-open _site/index.html`.
- `.claude/skills/deck-comparison/` — the workflow Claude follows for upgrade comparisons, so they all share the same format.
- `.mcp.json` — registers the [mtg-search](https://github.com/kasperg3/mtg-search) MCP server (card search, rules text, deck checks) that the skill uses. Needs [uv](https://docs.astral.sh/uv/); download its card index once (~1.9 GB, into `~/.cache/mtg-search`) with `uvx mtg-search-mcp --download` before starting Claude Code.
