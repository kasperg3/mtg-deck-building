#!/usr/bin/env python3
"""A deck in numbers: types, mana curve, and coloured mana symbols against the sources for them.

Usage:
    python3 tools/deck_stats.py "<Deck>"              # the numbers
    python3 tools/deck_stats.py "<Deck>" --list       # the list as plain text, to paste into a deck site or get_deck
    python3 tools/deck_stats.py "<Deck>" --text 'flying|can.t be blocked'    # which cards' rules text matches

The numbers are the ones a review starts from and that are tedious to count
by hand: cards by type, nonland cards by mana value and their average, lands,
and for each colour how many mana symbols the deck's costs ask for against
how many lands (and other permanents) make that colour. What each card is
for (removal, ramp, card draw, a finisher) is not here: mtg-search's get_deck
gives roles for the list that --list prints.

Card data is the local Scryfall index (.cache/card-index.json).
"""

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_comparison import fetch_cards, load_index  # noqa: E402
from decks import all_decks, find_deck, key  # noqa: E402
from pool import SECTIONS, section  # noqa: E402

COLOURS = {"W": "White", "U": "Blue", "B": "Black", "R": "Red", "G": "Green"}
BUCKETS = ["0", "1", "2", "3", "4", "5", "6", "7+"]


def plain_list(deck):
    """The deck as a deck site reads it: the command zone, then the main deck, then the sideboard."""
    zone = {}
    for sec, name in deck.command:
        zone.setdefault(sec, []).append(name)
    out = [ln for sec, names in zone.items() for ln in [sec, *[f"1 {n}" for n in names], ""]]
    out += ["Deck", *[f"{q} {n}" for q, n in deck.main]]
    if deck.side:
        out += ["", "Sideboard", *[f"{q} {n}" for q, n in deck.side]]
    return "\n".join(out)


def stats(deck, cards):
    """The numbers, as a dict: types, curve, average, lands, symbols and sources per colour."""
    zone = [(1, n) for n in deck.commanders]
    everything = zone + deck.main
    identity = set().union(*(cards.get(key(n), {}).get("color_identity") or [] for n in deck.leaders or deck.commanders)) \
        if deck.commanders else set("WUBRG")
    types, curve, symbols = Counter(), Counter(), Counter()
    land_sources, other_sources = Counter(), Counter()
    mv_total = nonland = 0
    for q, name in everything:
        info = cards.get(key(name)) or {}
        sec = section(info.get("type_line", ""))
        in_zone = (q, name) in zone
        if not in_zone:
            types[sec] += q
        if sec != "Land":
            mv = info.get("cmc") or 0
            if not in_zone:
                curve[BUCKETS[min(int(mv), 7)]] += q
                mv_total += mv * q
                nonland += q
            for sym in re.findall(r"\{([^}]+)\}", (info.get("mana_cost") or "").split(" // ")[0]):
                for c in COLOURS:
                    if c in sym.split("/"):
                        symbols[c] += q
        made = set(info.get("produced_mana") or []) & (identity or set("WUBRG"))
        for c in made:
            (land_sources if sec == "Land" else other_sources)[c] += q
    return {"types": types, "curve": curve, "average": mv_total / nonland if nonland else 0, "nonland": nonland,
            "lands": types["Land"], "symbols": symbols, "land_sources": land_sources, "other_sources": other_sources,
            "identity": identity}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("deck", help="a deck's name or file")
    ap.add_argument("--list", action="store_true", help="print the list as plain text and nothing else")
    ap.add_argument("--text", help="list the cards whose rules text matches this regex (case ignored)")
    ap.add_argument("--max-age-days", type=float, default=7)
    args = ap.parse_args()

    decks = all_decks()
    deck = find_deck(args.deck, decks)
    if deck is None:
        sys.exit(f"no deck called '{args.deck}' (have: {', '.join(d.title for d in decks)})")
    if args.list:
        print(plain_list(deck))
        return
    cards = load_index(refresh=False, max_age_days=args.max_age_days)["cards"]
    gaps = fetch_cards(list(deck.needs()[1].values()), cards)
    if gaps:
        print(f"note: not on Scryfall, so not counted: {', '.join(gaps)}", file=sys.stderr)
    if args.text:
        hits = [(q, n) for q, n in [(1, c) for c in deck.commanders] + deck.main
                if re.search(args.text, (cards.get(key(n)) or {}).get("oracle_text") or "", re.I)]
        print(f"{sum(q for q, _ in hits)} cards in {deck.title} match /{args.text}/:")
        for q, n in hits:
            info = cards[key(n)]
            print(f"  {q} {n}  {info.get('mana_cost') or ''}  ·  {info.get('type_line', '')}")
        return

    s = stats(deck, cards)
    size = f"{deck.size} cards" + (f" of {deck.format.size}" if deck.format and deck.size != deck.format.size else "")
    zone = {}
    for sec, name in deck.command:
        zone.setdefault(sec, []).append(name)
    print(" · ".join([deck.title, deck.format_name, size] + [f"{sec}: {' & '.join(names)}" for sec, names in zone.items()]))
    print("\nTypes (without the command zone)")
    print("  " + " · ".join(f"{sec} {s['types'][sec]}" for sec in SECTIONS + ["Other"] if s["types"][sec]))
    print(f"\nMana curve: {s['nonland']} nonland cards, average mana value {s['average']:.2f}")
    top = max(s["curve"].values(), default=1)
    for b in BUCKETS:
        n = s["curve"][b]
        print(f"  {b:>2}  {'█' * round(n * 30 / top):<30} {n}")
    total = sum(s["symbols"].values())
    print(f"\nColours: {s['lands']} lands. Mana symbols in costs (command zone included) against the cards that make that colour")
    for c in "WUBRG":
        if c in s["identity"] or s["symbols"][c]:
            share = f"{s['symbols'][c] * 100 / total:.0f}%" if total else "—"
            print(f"  {COLOURS[c]:<6} {s['symbols'][c]:>3} symbols ({share:>3})   {s['land_sources'][c]:>2} lands"
                  + (f" + {s['other_sources'][c]} other" if s["other_sources"][c] else ""))
    print(f"\nRoles (removal, ramp, card draw, finishers): paste `python3 tools/deck_stats.py \"{deck.title}\" --list` "
          f"into mtg-search get_deck with format=\"{deck.format.legality if deck.format and deck.format.legality else 'commander'}\".")


if __name__ == "__main__":
    main()
