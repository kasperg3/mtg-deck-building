# MTG Collection

Published at **https://mtg.grontved.xyz**: a front page, one page per deck (how to play it, what changed from the precon and why, the current list and a git-style history of every swap) and the bulk list. GitHub Actions (`.github/workflows/pages.yml`) rebuilds it on every push to `main` and weekly for fresh prices.

Tracks the Magic: The Gathering decks and singles I own.

## Decks

| Deck | Commander | Colours | Source |
|------|-----------|---------|--------|
| [World Shaper](decks/world-shaper.md) | Hearthhull, the Worldseed | BRG | Edge of Eternities precon (2025) |
| [Mutant Menace](decks/mutant-menace.md) | The Wise Mothman | UBG | Fallout precon (2024) |
| [Counter Blitz](decks/counter-blitz.md) | Tidus, Yuna's Guardian | WUG | Final Fantasy X precon (2025) |
| [Landing Party](decks/landing-party.md) | Commander Spock | WUG | Star Trek Commander precon (2026) |

## Layout

- `decks/` — one file per deck as I play it. Card lines use `<qty> <name>` so each section can be pasted into Moxfield/Archidekt import. The Tokens section lists the tokens the deck makes that the precon didn't come with; the changelog records every swap.
- `decks/precon/` — stock precon snapshots; upgrade comparisons are computed against these.
- `inventory.csv` — every card I own (decks and loose singles in one list): `Count, Name, Set, Deck, Source, Acquired, Notes`. **Deck** is the deck the card is in, or `Loose`; **Source** is where it came from (e.g. `World Shaper precon`, `Cardmarket`). Keep Deck in sync with `python3 tools/sync_inventory.py` after any deck change.
- `comparisons/` — upgrade proposals. `<deck>-upgrades.json` is the spec; `<deck>-upgrades.html` is the generated viewer for choosing a direction (local only, not committed; open it in a browser).
- `tools/build_comparison.py` — builds a comparison page: `python3 tools/build_comparison.py comparisons/<deck>-upgrades.json`. Card images and cheapest paper prices (USD/EUR) come from Scryfall bulk data, cached locally in `.cache/` (not in git) and downloaded automatically when missing or a week old. `python3 tools/build_comparison.py --refresh` downloads it up front.
- `tools/build_buylist.py` — writes a buy list into `buylists/` for a picked direction: `python3 tools/build_buylist.py comparisons/<deck>-upgrades.json:<direction-id> ...`.
- `tools/apply_direction.py` — applies a picked direction to `decks/<deck>.md` (regrouped list + changelog): `python3 tools/apply_direction.py comparisons/<deck>-upgrades.json <direction-id>`.
- `tools/tokens.py` — rewrites the `## Tokens` section of every deck file: `python3 tools/tokens.py` after any deck change (`--check` only reports). A token is new when a card in the deck creates it and no card in `decks/precon/<deck>.md` does; token data comes from Scryfall and is cached in `.cache/tokens.json`. The deck page shows the section under the decklist.
- `tools/brackets.py` — the Commander Brackets rules and the Game Changers list by category, as of the 2026-12-14 update (Scryfall's flag lags, so this file overrides it). `python3 tools/brackets.py` prints them; `python3 tools/brackets.py decks/*.md` checks each deck against the bracket its file declares, with two-card combos from [Commander Spellbook](https://commanderspellbook.com) (`tools/combos.py`, cached in `.cache/combos.json`). `tools/verify_comparison.py` runs the same checks with rules text (extra turns, mass land denial).
- `tools/build_site.py` — builds the website into `_site/`: front page, `decks/<deck>.html` and `inventory.html` (the bulk list). It shows only what was chosen; `comparisons/<deck>.html` is published only while a deck has no picked direction. Preview locally with `python3 tools/build_site.py && xdg-open _site/index.html`.
- `.claude/skills/deck-comparison/` — the workflow Claude follows for upgrade comparisons, so they all share the same format.
- `.mcp.json` — registers the [mtg-search](https://github.com/kasperg3/mtg-search) MCP server (card search, rules text, deck checks) that the skill uses. Needs [uv](https://docs.astral.sh/uv/); download its card index once (~1.9 GB, into `~/.cache/mtg-search`) with `uvx mtg-search-mcp --download` before starting Claude Code.
