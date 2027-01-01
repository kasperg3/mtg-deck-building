#!/usr/bin/env python3
"""Static check: the deck lists, the formats' rules and where every copy physically is.

Usage:
    python3 tools/check_inventory.py                    # check everything, exit 1 on a problem
    python3 tools/check_inventory.py --pull "<Deck>"    # what to fetch, and from where, to play that deck
    python3 tools/check_inventory.py --shared           # the cards more decks list than there are copies
    python3 tools/check_inventory.py --offline          # skip what needs card data (colours, legality)

Decks are lists and may share cards; inventory.csv says where each owned copy
is (Location: a deck's box or Loose). One row is one place, so a copy can't be
recorded twice. This fails when the records can't all be true:

  * a copy is somewhere that is neither Loose nor a deck;
  * a copy is in the box of a deck that doesn't list it (or more copies than it lists);
  * a deck lists a card that is short in its box while a copy lies Loose
    (both of these: run tools/sync_inventory.py);
  * a deck lists more copies of a card than are owned anywhere, unless its
    `Proxies` line names the card;
  * a deck breaks its format's rules (tools/decks.py): size, copies, the
    command zone, and with card data colour identity and legality;
  * a row's Set never had that card, or its Number isn't in that set
    (tools/printings.py): the site would show a printing I don't own;
  * a loose card has no divider to stand behind, or storage.md names one
    thing behind two dividers (tools/storage.py).

A deck whose cards are in another deck's box is not a problem: that is what
sharing a card looks like. It is reported, with where the cards are.
"""

import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inventory  # noqa: E402
import printings  # noqa: E402
import storage  # noqa: E402
from decks import ROOT, all_decks, check_deck, find_deck  # noqa: E402


def card_index(max_age_days):
    """The Scryfall index, with the cards the bulk file doesn't know yet looked up by name."""
    from build_comparison import fetch_cards, load_index
    cards = load_index(refresh=False, max_age_days=max_age_days)["cards"]
    return cards, fetch_cards


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pull", metavar="DECK", help="list what to fetch to play that deck, by where it is")
    ap.add_argument("--shared", action="store_true", help="list the shared cards and the decks that list them")
    ap.add_argument("--offline", action="store_true", help="don't use card data: skip colour identity and legality")
    ap.add_argument("--max-age-days", type=float, default=7, help="re-download Scryfall bulk data older than this")
    args = ap.parse_args()

    decks = all_decks()
    rows = inventory.load()
    errors = []

    titles = Counter(d.title for d in decks)
    for t, n in titles.items():
        if n > 1:
            errors.append(f"{n} decks are called '{t}'")
        if t == inventory.LOOSE:
            errors.append(f"a deck can't be called '{inventory.LOOSE}'")
    for i, r in enumerate(rows, 2):
        if r["Count"] < 1 or not r["Name"].strip():
            errors.append(f"inventory.csv line {i}: needs a card name and a count of 1 or more")
    for loc in inventory.unknown_locations(rows, decks):
        n = sum(r["Count"] for r in rows if r["Location"] == loc)
        errors.append(f"{n} cop{'y is' if n == 1 else 'ies are'} in '{loc}', which is neither Loose nor a deck")

    cards = None
    if not args.offline:
        cards, fetch_cards = card_index(args.max_age_days)
        gaps = fetch_cards([n for d in decks for n in d.needs()[1].values()], cards)
        if gaps:
            print(f"note: not on Scryfall, so not checked: {', '.join(gaps)}", file=sys.stderr)
    for d in decks:
        errors += [f"{d.title}: {p}" for p in check_deck(d, cards)]

    # which printing each row is: Set (and Number) must name a real printing of the card
    versions = Counter()
    index = printings.load_index() if cards is not None else None
    if index:
        for r in rows:
            print_, status, others = printings.resolve(r, index)
            versions[status] += 1
            where = f"{r['Count']}x {r['Name']} ({r['Location']})"
            if status == printings.NOT_IN_SET:
                entry = printings.entry_for(r, index)
                sets = sorted({p["set"] for p in entry["prints"] if p["paper"]})
                errors.append(f"{where}: Set {r['Set']} has no such card; it is printed in "
                              f"{', '.join(sets[:12])}{' …' if len(sets) > 12 else ''}")
            elif status == printings.NO_NUMBER:
                errors.append(f"{where}: {r['Set']} has no number {r['Number']} for it; it has "
                              f"{', '.join(printings.describe(p).split(' ', 1)[1] for p in others[:8])}")
            elif status == printings.UNKNOWN:
                errors.append(f"{where}: Scryfall has no card or token with that name")

    # where the loose cards stand: every one of them behind one divider of storage.md
    boxes, layout_problems = storage.load()
    errors += layout_problems
    known_sets = {p["set"] for part in ("cards", "tokens") for e in index[part].values() for p in e["prints"]} if index else None
    storage_errors, storage_notes = storage.check(boxes, rows, index, known_sets)
    errors += storage_errors

    pending = inventory.settle([dict(r) for r in rows], decks)
    strays = {name: src for _, name, src, dst in pending if dst == inventory.LOOSE}
    fix = "run python3 tools/sync_inventory.py"
    lines = []
    for n, name, src, dst in pending:
        if dst == inventory.LOOSE:
            wanted = [d for _, nm, s, d in pending if nm == name and s == inventory.LOOSE]
            lines.append(f"{n}x {name} is in the {src} box, but {src} doesn't list it"
                         + (f" ({wanted[0]} does)" if wanted else "") + f": {fix}")
        elif name not in strays:
            lines.append(f"{n}x {name} is loose while {dst} lists it and lacks it: {fix}")
    errors += lines[:12]
    if len(lines) > 12:
        errors.append(f"…and {len(lines) - 12} more moves that tools/sync_inventory.py would make")

    state = inventory.survey(rows, decks)
    for d in decks:
        for name, short in state[d.title]["unowned"]:
            errors.append(f"{d.title}: lists {short}x {name} more than are owned (buy it, or name it in the "
                          f"deck's Proxies line)")

    if args.pull:
        d = find_deck(args.pull, decks)
        if d is None:
            sys.exit(f"no deck called '{args.pull}' (have: {', '.join(x.title for x in decks)})")
        s = state[d.title]
        by_loc = {}
        for name, n, loc in inventory.fetch_from(s):
            by_loc.setdefault(loc, []).append(f"{n} {name}")
        total = sum(s["need"].values())
        print(f"{d.title}: {s['here']} of {total} cards are in its box"
              + ("." if not by_loc else f"; fetch the other {sum(len(v) for v in by_loc.values())}:"))
        for loc, items in sorted(by_loc.items()):
            print(f"\nfrom {loc} ({len(items)}):")
            print("\n".join(f"  {i}" for i in sorted(items, key=lambda x: x.split(" ", 1)[1])))
        if s["proxies"]:
            print(f"\nproxies (not owned copies): {', '.join(s['proxies'])}")
        if by_loc:
            print(f'\nThen record it: python3 tools/sync_inventory.py --assemble "{d.title}"')
        return

    sharing = inventory.shared(decks, rows)
    if args.shared:
        where = inventory.at(rows)
        for name, copies, users in sharing:
            k = name.strip().lower()
            spots = [f"{loc} {c[k]}" if c[k] > 1 else loc for loc, c in sorted(where.items()) if c.get(k)]
            print(f"{name}: {copies} cop{'y' if copies == 1 else 'ies'}, in {', '.join(spots) or 'no place'}; "
                  f"listed by {', '.join(users)}")
        return

    width = max(len(d.title) for d in decks)
    print("Decks")
    for d in decks:
        s = state[d.title]
        total = sum(s["need"].values())
        bits = [f"{s['here']} in its box" if s["here"] != total or s["proxies"] else "all in its box"]
        bits += [f"{n} in {loc}" for loc, n in inventory.spread(s).most_common()]
        if s["proxies"]:
            bits.append(f"{len(s['proxies'])} prox{'y' if len(s['proxies']) == 1 else 'ies'}")
        print(f"  {d.title:<{width}}  {d.format_name:<12} {d.size:>3} cards  " + " · ".join(bits))
    by_loc = Counter()
    for r in rows:
        by_loc[r["Location"]] += r["Count"]
    print(f"Inventory: {sum(by_loc.values())} copies · {by_loc.get(inventory.LOOSE, 0)} loose · "
          f"{sum(n for loc, n in by_loc.items() if loc != inventory.LOOSE)} in deck boxes")
    if sharing:
        print(f"Shared: {len(sharing)} cards are on more lists than there are copies (--shared lists them)")
    if versions:
        print(f"Printings: {versions[printings.EXACT]} rows match one printing · {versions[printings.REGULAR]} take the regular "
              f"version of their set · {versions[printings.NO_SET]} have no set (python3 tools/printings.py lists them)")
    if boxes:
        room = sum(max(b.capacity - n, 0) for b, n, _ in storage.summary(boxes, rows, index))
        print(f"Storage: {len(boxes)} boxes · {sum(len(b.dividers) for b in boxes)} dividers · room for {room} more "
              f"cards (python3 tools/storage.py lists them)")
        for n in storage_notes:
            print(f"  note: {n}")
    if cards is None:
        print("Card data skipped (--offline): colour identity, legality and printings were not checked")

    if errors:
        print(f"\nFAILED: {len(errors)} problem{'s' if len(errors) != 1 else ''}", file=sys.stderr)
        for e in errors:
            print(f"  error: {e}", file=sys.stderr)
        sys.exit(1)
    print("OK: every copy is in one place, every loose card has a divider, and every list is legal and covered.")


if __name__ == "__main__":
    main()
