#!/usr/bin/env python3
"""Bring inventory.csv's Location column in line with the deck lists.

Usage:
    python3 tools/sync_inventory.py                        # after a deck list changed
    python3 tools/sync_inventory.py --assemble "<Deck>"    # after physically putting that deck together
    python3 tools/sync_inventory.py --dry-run              # show the moves, write nothing

Location is where a stack of copies physically is: a deck's box or `Loose`.
Decks are lists and may share cards, so the lists alone don't say where a
shared copy is. Without arguments this makes only the moves the lists do
settle: a copy in a box whose deck no longer lists it goes to Loose, and a
card a deck lists and lacks takes a Loose copy when there is one (first one
bought "for <Deck>", then one from that deck's precon). It never takes a copy
out of another deck that lists the card.

--assemble records that a deck was built on the table: it takes every card it
lists, from Loose first and then out of the other decks' boxes, which are then
short of those cards until they are assembled in turn. tools/check_inventory.py
shows where every deck's cards are (and `--pull "<Deck>"` what to fetch).

Rows are split when a stack is in more than one place (8 of 10 Forests in a
deck) and merged again when the copies come back together.
"""

import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inventory  # noqa: E402
from decks import all_decks, find_deck  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--assemble", metavar="DECK", help="the deck that was physically put together (name or file)")
    ap.add_argument("--dry-run", action="store_true", help="print the moves without writing inventory.csv")
    args = ap.parse_args()

    decks = all_decks()
    rows = inventory.load()
    bad = inventory.unknown_locations(rows, decks)
    if bad:
        sys.exit(f"inventory.csv has copies in {', '.join(repr(b) for b in bad)}, which is neither Loose nor a deck "
                 f"({', '.join(d.title for d in decks)}). Fix the Location column first.")
    target = None
    if args.assemble:
        target = find_deck(args.assemble, decks)
        if target is None:
            sys.exit(f"no deck called '{args.assemble}' (have: {', '.join(d.title for d in decks)})")

    moves = inventory.settle(rows, decks, assemble=target)
    if not args.dry_run:
        rows = inventory.save(rows, decks)

    routes = Counter()
    for n, _, src, dst in moves:
        routes[(src, dst)] += n
    for (src, dst), n in sorted(routes.items()):
        names = [name for _, name, s, d in moves if (s, d) == (src, dst)]
        shown = ", ".join(names[:6]) + (f" and {len(names) - 6} more" if len(names) > 6 else "")
        print(f"{'would move' if args.dry_run else 'moved'} {n} from {src} to {dst}: {shown}")
    if not moves:
        print("nothing to move: the locations already match the lists")

    by_loc = Counter()
    for r in rows:
        by_loc[r["Location"]] += r["Count"]
    print("inventory:", ", ".join(f"{loc} {n}" for loc, n in sorted(by_loc.items())), f"(total {sum(by_loc.values())})")
    state = inventory.survey(rows, decks)
    for d in decks:
        s = state[d.title]
        away = inventory.spread(s)
        if away:
            print(f"{d.title}: {s['here']} of {sum(s['need'].values())} in its box; "
                  + ", ".join(f"{n} in {loc}" for loc, n in away.most_common()))
        for name, short in s["unowned"]:
            print(f"warning: not in inventory — {d.title}: {short}× {name}", file=sys.stderr)


if __name__ == "__main__":
    main()
