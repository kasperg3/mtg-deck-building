#!/usr/bin/env python3
"""The cards I own that a deck could play, and whether I own the cards a search found.

Usage:
    python3 tools/pool.py "<Deck>" [filters]                  # loose cards that fit the deck and aren't in it
    python3 tools/pool.py --identity WUG --format oathbreaker [filters]    # the same for a deck that isn't written yet
    python3 tools/pool.py --cards "Card A" "Card B" [--deck "<Deck>"]      # owned? where? what does it cost?
    python3 tools/pool.py --cards - --deck "<Deck>" < names.txt            # one name per line ("1 Name" works too)

Filters, all optional and combined:
    --type creature        a word on the type line (repeat: --type legendary --type creature)
    --text 'REGEX'         the rules text matches, case ignored ("flying|can't be blocked", '\\+1/\\+1 counter')
    --name 'REGEX'         the name matches
    --mv-max 3 --mv-min 1  mana value
    --everywhere           also the copies in other decks' boxes (marked; they are not free to take)
    --brief                one line a card, without rules text

The first form is how to look in the collection before buying: the loose
cards inside the deck's colour identity, legal in its format, that the deck
doesn't list yet, with their rules text, price and the box and divider they
stand behind. Card search (mtg-search) covers every card ever printed and
doesn't know what I own; --cards takes the names it returns and says which
are loose (free to use), which are in another deck (not free: a card is in
one place) and which would have to be bought, with the cheapest price.

Card data is the local Scryfall index (.cache/card-index.json), downloaded
when missing or a week old. Rules text here is for choosing candidates; read
the full card (mtg-search get_card) before a swap is final.
"""

import argparse
import difflib
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inventory  # noqa: E402
import storage  # noqa: E402
from build_comparison import fetch_cards, load_index  # noqa: E402
from decks import FORMATS, all_decks, find_deck, is_basic_name, key  # noqa: E402

SECTIONS = ["Creature", "Planeswalker", "Instant", "Sorcery", "Artifact", "Enchantment", "Battle", "Land"]


def section(type_line):
    """The card type a card is filed under, the way a deck file groups its list (a land creature is a land)."""
    front = type_line.split("//")[0]
    return next((s for s in ["Land"] + SECTIONS if s in front), "Other")


def fits(info, identity, legality):
    """Why a card can't go in a deck of that identity and format, or "" when it can."""
    extra = set(info.get("color_identity") or []) - set(identity) if identity is not None else set()
    if extra:
        return f"{''.join(sorted(extra, key='WUBRG'.index))} is outside the identity"
    status = (info.get("legalities") or {}).get(legality) if legality else "legal"
    if status not in (None, "legal", "restricted"):
        return f"{status.replace('_', ' ')} in the format"
    return ""


def line(info, count, where, brief, width=170):
    cost = info.get("mana_cost") or ""
    price = f"€{info['eur']:.2f}" if info.get("eur") is not None else "no price"
    head = (f"{count}  {info['name']}  {cost}  ·  {info.get('type_line', '')}"
            + (f"  ·  {info['stats']}" if info.get("stats") else "") + f"  ·  {price}  ·  {where}")
    if brief:
        return head
    text = " / ".join(x.strip() for x in (info.get("oracle_text") or "").split("\n") if x.strip())
    return head + ("\n       " + (text if len(text) <= width * 2 else text[:width * 2 - 1] + "…") if text else "")


def candidates(rows, cards, boxes, full, identity, legality, listed, args):
    """[(section, mana value, name, text)] for the owned cards that pass the deck's rules and the filters."""
    stacks = {}                                   # card -> {where: copies}
    for r in rows:
        if r["Location"] != inventory.LOOSE and not args.everywhere:
            continue
        spot = storage.where(r, boxes, full) if r["Location"] == inventory.LOOSE else f"in the {r['Location']} box (not free)"
        stacks.setdefault(key(r["Name"]), Counter())[spot] += r["Count"]
    out = []
    for k, spots in stacks.items():
        info = cards.get(k)
        if not info or k in listed and not is_basic_name(k) or fits(info, identity, legality):
            continue
        type_line, text = info.get("type_line", ""), info.get("oracle_text") or ""
        if any(t.lower() not in type_line.lower() for t in args.type or []):
            continue
        if args.text and not re.search(args.text, text, re.I) or args.name and not re.search(args.name, info["name"], re.I):
            continue
        mv = info.get("cmc") or 0
        if args.mv_max is not None and mv > args.mv_max or args.mv_min is not None and mv < args.mv_min:
            continue
        where = "; ".join(f"{loc} ×{n}" if n > 1 else loc for loc, n in sorted(spots.items()))
        out.append((section(type_line), mv, info["name"], line(info, sum(spots.values()), where, args.brief)))
    order = {s: i for i, s in enumerate(SECTIONS + ["Other"])}
    return sorted(out, key=lambda x: (order[x[0]], x[1], x[2]))


def lookup(names, rows, cards, boxes, full, deck, identity, legality):
    """Print, for each name, whether it is owned and where, and what the unowned ones cost."""
    by_card = {}
    for r in rows:
        by_card.setdefault(key(r["Name"]), []).append(r)
    listed = deck.needs()[0] if deck else {}
    fetch_cards(names, cards)
    to_buy, free, taken, total = [], [], [], 0.0
    for name in names:
        info = cards.get(key(name))
        if not info:
            close = difflib.get_close_matches(key(name), cards, n=1, cutoff=0.8)
            print(f"?  {name}: no card with that name" + (f" (did you mean {cards[close[0]]['name']}?)" if close else ""))
            continue
        k = key(info["name"]) if key(info["name"]) in by_card else key(name)
        notes = [fits(info, identity, legality)] if deck or identity is not None else []
        if deck and listed.get(key(info["name"])) and not is_basic_name(info["name"]):
            notes.append(f"already on the {deck.title} list")
        spots = Counter()
        for r in by_card.get(k, []):
            loose = r["Location"] == inventory.LOOSE
            spots[("loose: " + storage.where(r, boxes, full)) if loose else f"in the {r['Location']} box"] += r["Count"]
        has_loose = any(s.startswith("loose") for s in spots)
        if has_loose:
            mark, free = "✓", free + [info["name"]]
        elif spots:
            mark = "✗"                                 # owned, but every copy is in a deck: a card is in one place
            taken.append(info["name"])
        else:
            mark = "€"
            to_buy.append(info["name"])
            total += info.get("eur") or 0
        price = f"€{info['eur']:.2f} ({info.get('eur_set')})" if info.get("eur") is not None else "no price on Scryfall"
        where = "; ".join(f"{s} ×{n}" if n > 1 else s for s, n in spots.items()) or f"not owned, cheapest {price}"
        if spots and not has_loose:
            where += f", so another copy costs {price}"
        print(f"{mark}  {info['name']}: {where}" + "".join(f" — {n}" for n in notes if n))
    print(f"\n✓ loose, free to use: {len(free)}   ✗ only in a deck's box: {len(taken)}   "
          f"€ not owned: {len(to_buy)}, about €{total:.2f} at the cheapest printings")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("deck", nargs="?", help="a deck's name or file: its colour identity, format and list are used")
    ap.add_argument("--identity", help="colour identity instead of a deck's, e.g. WUG (C: colourless only)")
    ap.add_argument("--format", help="format instead of a deck's, e.g. oathbreaker")
    ap.add_argument("--cards", nargs="+", metavar="NAME", help="look these cards up instead of listing the pool (- reads stdin)")
    ap.add_argument("--deck", dest="for_deck", metavar="DECK", help="with --cards: also check the cards against this deck")
    ap.add_argument("--type", action="append")
    ap.add_argument("--text")
    ap.add_argument("--name")
    ap.add_argument("--mv-max", type=float)
    ap.add_argument("--mv-min", type=float)
    ap.add_argument("--everywhere", action="store_true")
    ap.add_argument("--brief", action="store_true")
    ap.add_argument("--max-age-days", type=float, default=7)
    args = ap.parse_args()

    decks = all_decks()
    name = args.for_deck or args.deck
    deck = find_deck(name, decks) if name else None
    if name and deck is None:
        sys.exit(f"no deck called '{name}' (have: {', '.join(d.title for d in decks)})")
    if not (deck or args.identity or args.cards):
        sys.exit("name a deck, or give --identity (and --format), or --cards; see --help")
    fmt = FORMATS.get(key(args.format)) if args.format else deck.format if deck else None
    if args.format and fmt is None:
        sys.exit(f"no format called '{args.format}' (have: {', '.join(f.name for f in FORMATS.values())})")

    full = load_index(refresh=False, max_age_days=args.max_age_days)
    cards = full["cards"]
    identity = None
    if args.identity:
        identity = set() if args.identity.upper() == "C" else set(args.identity.upper())
    elif deck:
        fetch_cards(deck.leaders or deck.commanders, cards)
        identity = set().union(*(cards.get(key(n), {}).get("color_identity") or [] for n in deck.leaders or deck.commanders)) \
            if (deck.leaders or deck.commanders) else None
    legality = fmt.legality if fmt else None
    rows = inventory.load()
    boxes, _ = storage.load()

    if args.cards:
        names = args.cards
        if names == ["-"]:
            names = [re.sub(r"^\d+\s*x?\s+", "", x.strip()) for x in sys.stdin if x.strip() and not x.startswith("#")]
        lookup(names, rows, cards, boxes, full, deck, identity, legality)
        return

    listed = set(deck.needs()[0]) if deck else set()
    found = candidates(rows, cards, boxes, full, identity, legality, listed, args)
    what = f"{deck.title} ({deck.format_name}, {''.join(sorted(identity, key='WUBRG'.index)) or 'colourless'})" if deck else \
        f"{''.join(sorted(identity or [], key='WUBRG'.index)) or 'any colours'}" + (f", {fmt.name}" if fmt else "")
    print(f"{len(found)} {'owned' if args.everywhere else 'loose'} cards fit {what}"
          + (" and aren't on its list" if deck else "") + (":" if found else "."))
    last = None
    for sec, _, _, text in found:
        if sec != last:
            print("\n" + {"Sorcery": "Sorceries", "Other": "Other"}.get(sec, sec + "s"))
            last = sec
        print("  " + text)


if __name__ == "__main__":
    main()
