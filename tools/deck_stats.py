#!/usr/bin/env python3
"""A deck in numbers: types, mana curve, and coloured mana symbols against the sources for them.

Usage:
    python3 tools/deck_stats.py "<Deck>"              # the numbers
    python3 tools/deck_stats.py "<Deck>" --cards      # every card with its whole rules text, by type
    python3 tools/deck_stats.py "<Deck>" --text 'flying|can.t be blocked'    # only the cards whose rules text matches
    python3 tools/deck_stats.py "<Deck>" --type creature --mv-max 2          # only that type, that mana value
    python3 tools/deck_stats.py "<Deck>" --name 'tamiyo|deification'         # only those cards
    python3 tools/deck_stats.py "<Deck>" --list       # the list as plain text, to paste into a deck site or get_deck
    python3 tools/deck_stats.py path/to/draft.md      # a deck that isn't built yet: a file in the decks/ format, anywhere

The numbers are the ones a review starts from and that are tedious to count
by hand: cards by type, nonland cards by mana value and their average, lands,
and for each colour how many mana symbols the deck's costs ask for against
how many lands (and other permanents) make that colour.

--cards is how to read a deck before changing it: one call instead of a card
lookup for each of its cards. --text counts the cards whose text mentions
something, which is not the same as the cards that have it: "flying" also
matches a card that gives flying to others or blocks fliers, so read the
matches before quoting the number.

What each card is for is not here: mtg-search's get_deck gives roles
(removal, ramp, card draw…) for the list that --list prints.

Card data is the local Scryfall index (.cache/card-index.json).
"""

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_comparison import fetch_cards, load_index  # noqa: E402
from decks import all_decks, check_deck, find_deck, key  # noqa: E402
from pool import SECTIONS, line, section  # noqa: E402

COLOURS = {"W": "White", "U": "Blue", "B": "Black", "R": "Red", "G": "Green"}
BUCKETS = ["0", "1", "2", "3", "4", "5", "6", "7+"]


def plain_list(deck):
    """The deck as a deck site reads it: the command zone, then the main deck, then the sideboard.

    The command zone is headed Commander whatever the format calls it: that is the heading get_deck knows."""
    out = ["Commander", *[f"1 {n}" for n in deck.commanders], ""] if deck.commanders else []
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
    mv_total = nonland = fetchers = 0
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
        if sec == "Land" and re.search(r"search your library for [^.]*\b(basic|land|forest|island|swamp|mountain|plains)\b",
                                       info.get("oracle_text") or "", re.I):
            fetchers += q
    return {"fetchers": fetchers, "types": types, "curve": curve, "average": mv_total / nonland if nonland else 0, "nonland": nonland,
            "lands": types["Land"], "symbols": symbols, "land_sources": land_sources, "other_sources": other_sources,
            "identity": identity}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("deck", help="a deck's name or file")
    ap.add_argument("--list", action="store_true", help="print the list as plain text and nothing else")
    ap.add_argument("--cards", action="store_true", help="list every card with its rules text")
    ap.add_argument("--text", help="list the cards whose rules text matches this regex (case ignored)")
    ap.add_argument("--name", help="list the cards whose name matches this regex")
    ap.add_argument("--type", action="append", help="list the cards with this word on the type line")
    ap.add_argument("--mv-max", type=float, help="list the cards of this mana value or less")
    ap.add_argument("--mv-min", type=float, help="list the cards of this mana value or more")
    ap.add_argument("--brief", action="store_true", help="with a listing: one line a card, without rules text")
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
    if args.cards or args.text or args.name or args.type or args.mv_max is not None or args.mv_min is not None:
        zone = dict((n, sec) for sec, n in deck.command)
        order = [n for _, n in deck.command]
        hits = []
        for q, n in [(1, c) for c in deck.commanders] + deck.main:
            info = cards.get(key(n)) or {"name": n}
            mv = info.get("cmc") or 0
            if args.text and not re.search(args.text, info.get("oracle_text") or "", re.I) \
                    or args.name and not re.search(args.name, n, re.I) \
                    or any(t.lower() not in info.get("type_line", "").lower() for t in args.type or []) \
                    or args.mv_max is not None and mv > args.mv_max or args.mv_min is not None and mv < args.mv_min:
                continue
            sec = zone.get(n) if n in zone else section(info.get("type_line", ""))
            rank = (-1, order.index(n)) if n in zone else ((SECTIONS + ["Other"]).index(sec), mv)
            hits.append((rank, n, sec, line(info, q, "", args.brief), q))
        asked = ", ".join(x for x in [f"text matches /{args.text}/" if args.text else "",
                                      f"name matches /{args.name}/" if args.name else "",
                                      f"type {' '.join(args.type)}" if args.type else "",
                                      f"mana value {args.mv_max:g} or less" if args.mv_max is not None else "",
                                      f"mana value {args.mv_min:g} or more" if args.mv_min is not None else ""] if x)
        print(f"{sum(h[4] for h in hits)} cards in {deck.title}" + (f" ({asked})" if asked else "") + ":")
        last = None
        for _, _, sec, text, _ in sorted(hits):
            if sec != last:
                print("\n" + (sec if sec in zone.values() else {"Sorcery": "Sorceries", "Other": "Other"}.get(sec, sec + "s")))
                last = sec
            print("  " + text)
        return

    s = stats(deck, cards)
    size = f"{deck.size} cards" + (f" of {deck.format.size}" if deck.format and deck.size != deck.format.size else "")
    zone = {}
    for sec, name in deck.command:
        zone.setdefault(sec, []).append(name)
    print(" · ".join([deck.title, deck.format_name, size] + [f"{sec}: {' & '.join(names)}" for sec, names in zone.items()]))
    wrong = check_deck(deck, cards)
    print("\nRules: " + ("the list is legal in its format" if not wrong else "".join(f"\n  ✗ {w}" for w in wrong)))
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
    if s["fetchers"]:
        print(f"  and {s['fetchers']} land{'s' if s['fetchers'] > 1 else ''} that fetch{'' if s['fetchers'] > 1 else 'es'} "
              f"a land of the colour needed, counted under no colour")
    print(f"\nThe cards with their rules text: python3 tools/deck_stats.py \"{deck.title}\" --cards (or --text, --type, --mv-max).")
    print(f"Each card's role: the output of --list into mtg-search get_deck with "
          f"format=\"{deck.format.legality if deck.format and deck.format.legality else 'commander'}\".")


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:          # piped into head: the reader has what it wanted
        sys.stderr.close()
