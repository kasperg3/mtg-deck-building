#!/usr/bin/env python3
"""The cards I own that a deck could play, and whether I own the cards a search found.

Usage:
    python3 tools/pool.py "<Deck>" [filters]                  # loose cards that fit the deck and aren't in it
    python3 tools/pool.py --identity WUG --format oathbreaker [filters]    # the same for a deck that isn't written yet
    python3 tools/pool.py --cards "Card A" "2 Card B" [--deck "<Deck>"]    # owned? where? what does it cost?
    python3 tools/pool.py --cards - --deck "<Deck>" < names.txt            # one name per line ("10 Forest" works too)
    python3 tools/pool.py --cards --deck path/to/draft.md [--wants]        # a draft's whole list: what is loose, what to buy
    python3 tools/pool.py --any --identity RG --exact --format oathbreaker --type planeswalker    # every card there is

Filters, all optional and combined:
    --type creature        a word on the type line (repeat: --type legendary --type creature)
    --text 'REGEX'         the rules text matches, case ignored ("flying|can't be blocked", '\\+1/\\+1 counter')
    --name 'REGEX'         the name matches
    --mv-max 3 --mv-min 1  mana value
    --everywhere           also the copies in other decks' boxes (marked; they are not free to take)
    --any                  every card there is, owned or not, the cheapest first (give --type, --text or --name)
    --exact                with --identity: exactly those colours, not every card that fits inside them
    --limit 40             with --any: how many to print
    --brief                one line a card, without rules text
    --compact              name, cost, size and rules text only: for reading a whole pile to see what it is good at

The first form is how to look in the collection before buying: the loose
cards inside the deck's colour identity, legal in its format, that the deck
doesn't list yet, with their rules text, price and the box and divider they
stand behind. Card search (mtg-search) covers every card ever printed and
doesn't know what I own; --cards takes the names it returns and says which
are loose (free to use), which are in another deck (not free: a card is in
one place) and which would have to be bought, with the cheapest price. A
number before a name is how many copies are wanted: "10 Forest" with two
loose Forests means eight to buy. --wants adds the cards to buy as a plain
list to paste into a shop.

--any looks through every card instead of the collection. It is for what
card search can't do: an exact colour identity (a red-green planeswalker to
build around, not every green one), an exact wording, and "the cheapest".
Colour identity counts the mana symbols in the rules text too, so a card
that costs only green can be black-green.

A card marked "<Deck>: cut <day>" or "<Deck>: named in its changelog <day>"
was in that deck before, or was weighed and left out. Read the entry before
proposing it; tools/swap.py --dry-run quotes it.

Card data is the local Scryfall index (.cache/card-index.json), downloaded
when missing or a week old. The rules text printed is the whole current
text; mtg-search get_card adds the rulings and every format's legality.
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
from decks import FORMATS, all_decks, find_deck, is_basic_name, key, was_in  # noqa: E402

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


def line(info, count, where, brief, compact=False):
    """A card on one line, and under it the whole rules text unless `brief`. `where`: price and place, or "".

    `compact`: name, cost, size and text on one line, with reminder text (the brackets) left out."""
    cost = info.get("mana_cost") or ""
    if compact:
        text = " / ".join(x.strip() for x in re.sub(r" ?\([^)]*\)", "", info.get("oracle_text") or "").split("\n") if x.strip())
        return f"{info['name']} {cost}" + (f" {info['stats']}" if info.get("stats") else "") + (f": {text}" if text else "")
    head = (f"{count}  {info['name']}  {cost}  ·  {info.get('type_line', '')}"
            + (f"  ·  {info['stats']}" if info.get("stats") else "") + (f"  ·  {where}" if where else ""))
    if brief:
        return head
    text = " / ".join(x.strip() for x in (info.get("oracle_text") or "").split("\n") if x.strip())
    return head + ("\n       " + text if text else "")


def price(info):
    return f"€{info['eur']:.2f}" if info.get("eur") is not None else "no price"


def candidates(rows, cards, boxes, full, identity, legality, listed, args, deck=None):
    """[(section, sort key, name, text)] for the cards that pass the deck's rules and the filters.

    The owned cards (the loose ones, or with --everywhere every copy); with --any every card there is."""
    log = deck.path.read_text() if deck and not args.any else ""
    stacks = {}                                   # card -> {where: copies}
    for r in rows:
        if r["Location"] != inventory.LOOSE and not (args.everywhere or args.any):
            continue
        spot = storage.where(r, boxes, full) if r["Location"] == inventory.LOOSE else f"in the {r['Location']} box (not free)"
        stacks.setdefault(key(r["Name"]), Counter())[spot] += r["Count"]
    out, seen = [], set()
    for k in (cards if args.any else stacks):
        info, spots = cards.get(k), stacks.get(k, {})
        if not info or k in listed and not is_basic_name(k) or fits(info, identity, legality):
            continue
        if info["name"] in seen:                   # the index has a two-faced card under each face's name too
            continue
        seen.add(info["name"])
        spots = spots or stacks.get(key(info["name"]), {})
        if args.exact and set(info.get("color_identity") or []) != set(identity or []):
            continue
        type_line, text = info.get("type_line", ""), info.get("oracle_text") or ""
        front = type_line.split("//")[0] if args.any else type_line     # to buy a planeswalker, its front face is one
        if any(t.lower() not in front.lower() for t in args.type or []):
            continue
        if args.text and not re.search(args.text, text, re.I) or args.name and not re.search(args.name, info["name"], re.I):
            continue
        mv = info.get("cmc") or 0
        if args.mv_max is not None and mv > args.mv_max or args.mv_min is not None and mv < args.mv_min:
            continue
        if args.any and (info.get("eur") is None and not spots or "Token" in type_line):
            continue                               # no paper price: not a card to go and buy
        where = price(info) + "  ·  " + ("; ".join(f"{loc} ×{n}" if n > 1 else loc for loc, n in sorted(spots.items()))
                                         or "not owned")
        before = was_in(log, info["name"]) if log and not is_basic_name(k) else ""
        if before:
            where += f"  ·  {deck.title}: {before}"
        rank = (info.get("eur") if info.get("eur") is not None else 1e9) if args.any else mv
        shown = line(info, sum(spots.values()) or "–", where, args.brief, args.compact)
        if args.compact and args.any:              # what it costs is the point of looking through every card
            shown = f"{price(info)}{'' if not spots else ' (owned)'}  {shown}"
        out.append((section(type_line), rank, info["name"], shown))
    order = {s: i for i, s in enumerate(SECTIONS + ["Other"])}
    if args.any:                                   # the cheapest first, whatever the type
        return sorted(out, key=lambda x: (x[1], x[2]))
    return sorted(out, key=lambda x: (order[x[0]], x[1], x[2]))


HEADINGS = {"commander", "oathbreaker", "signature spell", "companion", "deck", "main", "mainboard", "sideboard"}


def wanted(names):
    """[(copies, name)] from names as typed or pasted: "Card", "2 Card", "2x Card"; a deck site's headings are skipped."""
    out = {}
    for raw in names:
        raw = raw.strip()
        if not raw or raw.startswith("#") or key(raw) in HEADINGS:
            continue
        m = re.match(r"(\d+)\s*x?\s+(.+)", raw)
        q, name = (int(m.group(1)), m.group(2).strip()) if m else (1, raw)
        if key(name) in out:
            out[key(name)][0] += q
        else:
            out[key(name)] = [q, name]
    return [(q, n) for q, n in out.values()]


def lookup(names, rows, cards, boxes, full, deck, identity, legality, own_list=False, wants=False):
    """Print, for each name, whether it is owned and where, and what the copies that aren't loose cost.

    `own_list`: the names are the deck's own list (a draft), so being on it is no objection."""
    by_card = {}
    for r in rows:
        by_card.setdefault(key(r["Name"]), []).append(r)
    listed = deck.needs()[0] if deck and not own_list else {}
    log = deck.path.read_text() if deck and not own_list else ""
    fetch_cards([n for _, n in names], cards)
    free, barred, buy, second, have = [], [], [], [], 0     # buy, second: [(copies, name, price each)]
    if deck or identity is not None:
        colours = (''.join(sorted(identity, key='WUBRG'.index)) or 'colourless') if identity is not None else "any colours"
        print(f"Against {deck.title} ({deck.format_name}, {colours}):\n" if deck else
              f"Against {colours}{', ' + legality if legality else ''}:\n")
    for q, name in names:
        info = cards.get(key(name))
        if not info:
            close = difflib.get_close_matches(key(name), cards, n=1, cutoff=0.8)
            print(f"?  {name}: no card with that name" + (f" (did you mean {cards[close[0]]['name']}?)" if close else ""))
            continue
        k = key(info["name"]) if key(info["name"]) in by_card else key(name)
        notes = [fits(info, identity, legality)] if deck or identity is not None else []
        if listed.get(key(info["name"])) and not is_basic_name(info["name"]):
            notes.append(f"already on the {deck.title} list")
        spots, loose = Counter(), 0
        for r in by_card.get(k, []):
            if r["Location"] == inventory.LOOSE:
                loose += r["Count"]
                spots["loose: " + storage.where(r, boxes, full)] += r["Count"]
            elif not (own_list and deck and r["Location"] == deck.title) and not is_basic_name(info["name"]):
                spots[f"in the {r['Location']} box"] += r["Count"]       # every deck has basics: only the loose ones matter
        each = info.get("eur")
        cost = f"€{each:.2f} ({info.get('eur_set')})" if each is not None else "no price on Scryfall"
        where = "; ".join(f"{s} ×{n}" if n > 1 else s for s, n in spots.items())
        label = f"{q} {info['name']}" if q > 1 else info["name"]
        short = max(0, q - loose)
        have += 0 if any(notes) else q - short
        if any(notes):
            mark, text = "⊘", where or f"not owned, cheapest {cost}"      # whoever owns it, this deck can't take it
            barred.append(info["name"])
        elif not short:
            mark, text = "✓", where
            free.append(info["name"])
        elif loose:                                    # some of the copies wanted are loose, not all
            mark, text = "€", f"{loose} of {q} {where}; {short} more at {cost} each"
            buy.append((short, info["name"], each))
        elif spots:                                    # owned, but every copy is in a deck: a card is in one place
            mark, text = "✗", f"{where}, so another copy costs {cost}"
            second.append((short, info["name"], each))
        else:
            mark, text = "€", f"not owned, cheapest {cost}"
            buy.append((short, info["name"], each))
        before = was_in(log, info["name"]) if log and not any(notes) else ""
        print(f"{mark}  {label}: " + "".join(f"{n.upper()} — " for n in notes if n) + text
              + (f" — {deck.title}: {before}" if before else ""))

    def total(lines):
        return sum(n * (p or 0) for n, _, p in lines)
    print(f"\n✓ loose, free to use: {have} cards   € to buy: {sum(n for n, _, _ in buy)} cards, about €{total(buy):.2f}   "
          f"✗ only in another deck's box: {len(second)}"
          + (f", second copies about €{total(second):.2f}" if second else "")
          + (f"   ⊘ can't go in: {len(barred)}" if barred else ""))
    if buy and second:
        print(f"Everything that isn't loose: about €{total(buy) + total(second):.2f}.")
    if buy or second:
        print("Prices are Scryfall's cheapest printing (Cardmarket trend), without shipping; an odd printing can be far off: "
              "check the basket.")
    if wants and (buy or second):
        print("\nTo buy, one card a line as a shop's wish list or deck import takes it:")
        print("\n".join(f"{n} {name}" for n, name, _ in buy))
        if second:
            print("Second copies, if the other decks keep theirs:")
            print("\n".join(f"{n} {name}" for n, name, _ in second))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("deck", nargs="?", help="a deck's name or file: its colour identity, format and list are used")
    ap.add_argument("--identity", help="colour identity instead of a deck's, e.g. WUG (C: colourless only)")
    ap.add_argument("--format", help="format instead of a deck's, e.g. oathbreaker")
    ap.add_argument("--cards", nargs="*", metavar="NAME",
                    help="look these cards up instead of listing the pool (- reads stdin; none: the --deck's own list)")
    ap.add_argument("--wants", action="store_true", help="with --cards: also print the cards to buy as a list for Cardmarket")
    ap.add_argument("--any", action="store_true", help="every card there is, not only the ones owned")
    ap.add_argument("--exact", action="store_true", help="with --identity: exactly these colours")
    ap.add_argument("--limit", type=int, default=40, help="with --any: how many cards to print (default 40)")
    ap.add_argument("--deck", dest="for_deck", metavar="DECK", help="with --cards: also check the cards against this deck")
    ap.add_argument("--type", action="append")
    ap.add_argument("--text")
    ap.add_argument("--name")
    ap.add_argument("--mv-max", type=float)
    ap.add_argument("--mv-min", type=float)
    ap.add_argument("--everywhere", action="store_true")
    ap.add_argument("--brief", action="store_true")
    ap.add_argument("--compact", action="store_true")
    ap.add_argument("--max-age-days", type=float, default=7)
    args = ap.parse_args()

    decks = all_decks()
    name = args.for_deck or args.deck
    deck = find_deck(name, decks) if name else None
    if name and deck is None:
        sys.exit(f"no deck called '{name}' (have: {', '.join(d.title for d in decks)})")
    if not (deck or args.identity or args.cards):
        sys.exit("name a deck, or give --identity (and --format), or --cards; see --help")
    if args.any and not (args.type or args.text or args.name):
        sys.exit("--any looks through every card there is: narrow it with --type, --text or --name")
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

    if args.cards is not None:
        names, own = args.cards, False
        if names == ["-"]:
            names = list(sys.stdin)
        elif not names:
            if deck is None:
                sys.exit("--cards without names checks a deck's own list: give --deck")
            names, own = [f"{q} {n}" for q, n in [(1, c) for c in deck.commanders] + deck.main + deck.side], True
        lookup(wanted(names), rows, cards, boxes, full, deck, identity, legality, own, args.wants)
        return

    listed = set(deck.needs()[0]) if deck else set()
    found = candidates(rows, cards, boxes, full, identity, legality, listed, args, deck)
    what = f"{deck.title} ({deck.format_name}, {''.join(sorted(identity, key='WUBRG'.index)) or 'colourless'})" if deck else \
        f"{''.join(sorted(identity or [], key='WUBRG'.index)) or 'any colours'}" + (f", {fmt.name}" if fmt else "")
    if args.any:
        print(f"{len(found)} cards fit {what}" + (" and aren't on its list" if deck else "")
              + (f"; the {args.limit} cheapest:" if len(found) > args.limit else ":" if found else "."))
        print("\n".join("  " + text for _, _, _, text in found[:args.limit]))
        return
    print(f"{len(found)} {'owned' if args.everywhere else 'loose'} cards fit {what}"
          + (" and aren't on its list" if deck else "") + (":" if found else "."))
    last = None
    for sec, _, _, text in found:
        if sec != last:
            print("\n" + {"Sorcery": "Sorceries", "Other": "Other"}.get(sec, sec + "s"))
            last = sec
        print("  " + text)


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:          # piped into head: the reader has what it wanted
        sys.stderr.close()
