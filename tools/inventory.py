#!/usr/bin/env python3
"""The inventory: every copy I own and where it physically is.

inventory.csv has one row per stack of identical copies in one place:

    Count, Name, Set, Number, Location, Source, Acquired, Notes

Set and Number say which printing the copies are (Scryfall's set code and the
collector number; Number only where the set has the card in more than one
version). tools/printings.py matches them to a printing.

Location is `Loose` or the name of a deck: the box that stack is in right
now. A row is in one place, so a copy can't be recorded in two. Decks are
lists (tools/decks.py) and several of them may list the same card; the one
owned copy is then in one of their boxes and the others are short of it until
it is moved.

This module is the shared logic: sync_inventory.py changes the file,
check_inventory.py only reads it.
"""

import csv
from collections import Counter
from pathlib import Path

from decks import ROOT, all_decks, key

INV = ROOT / "inventory.csv"
FIELDS = ["Count", "Name", "Set", "Number", "Location", "Source", "Acquired", "Notes"]
LOOSE = "Loose"
IDENTITY = ("Set", "Number", "Source", "Acquired", "Notes")     # with the name: what makes two rows the same stack


def load(path=INV):
    """The rows of inventory.csv. A file from before Location existed (a `Deck` column) is read as is."""
    with Path(path).open(newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        if "Location" not in r:
            r["Location"] = r.pop("Deck", "") or LOOSE
        r["Location"] = (r["Location"] or LOOSE).strip()
        r["Count"] = int(r["Count"])
    return [{f: r.get(f) or "" for f in FIELDS} | {"Count": r["Count"]} for r in rows]


def save(rows, decks, path=INV):
    """Write the rows: one line per stack and place, a stack's places in deck order with Loose last."""
    order = {d.title: i for i, d in enumerate(decks)}
    stacks = {}
    for r in rows:
        ident = (key(r["Name"]), *(r.get(f) or "" for f in IDENTITY))
        stack = stacks.setdefault(ident, {"row": r, "at": Counter()})
        stack["at"][r["Location"]] += r["Count"]
    out = []
    for stack in stacks.values():
        for loc in sorted(stack["at"], key=lambda x: (x == LOOSE, order.get(x, len(order)), x)):
            if stack["at"][loc] > 0:
                out.append({**stack["row"], "Count": stack["at"][loc], "Location": loc})
    with Path(path).open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(out)
    return out


def at(rows):
    """{location: {card key: copies there}}."""
    out = {}
    for r in rows:
        out.setdefault(r["Location"], Counter())[key(r["Name"])] += r["Count"]
    return out


def owned(rows):
    total = Counter()
    for r in rows:
        total[key(r["Name"])] += r["Count"]
    return total


def unknown_locations(rows, decks):
    known = {d.title for d in decks} | {LOOSE}
    return sorted({r["Location"] for r in rows if r["Location"] not in known})


def _take(rows, card, source, n, to, prefer=None):
    """Move up to `n` copies of `card` from `source` to `to`, splitting rows as needed. Returns how many moved."""
    cands = [r for r in rows if key(r["Name"]) == card and r["Location"] == source and r["Count"] > 0]
    if prefer:
        cands.sort(key=prefer)
    moved = 0
    for r in cands:
        take = min(n - moved, r["Count"])
        if take <= 0:
            break
        r["Count"] -= take
        rows.insert(rows.index(r) + 1, {**r, "Count": take, "Location": to})
        moved += take
    rows[:] = [r for r in rows if r["Count"] > 0]
    return moved


def settle(rows, decks, assemble=None):
    """Bring the locations in line with the deck lists. Returns the moves as (copies, name, from, to).

    Two moves follow from the lists alone, and a deck that shares no card
    behaves exactly as a deck with its own copy of everything:

      * a copy in a deck's box that the deck no longer lists goes to Loose;
      * a card a deck lists and lacks takes a Loose copy, when there is one
        (first a copy bought "for <Deck>", then one from that deck's precon).

    A copy in the box of another deck that lists it is never moved by that:
    which of the decks holds a shared card is a fact about the table, not
    about the lists. `assemble` names the deck that was physically put
    together: it takes every card it lists, from Loose first and then from
    the other decks' boxes.
    """
    moves = []
    lists = {d.title: d.needs() for d in decks}
    for d in decks:                                           # 1. strays out
        need, names = lists[d.title]
        for card, have in list(at(rows).get(d.title, {}).items()):
            extra = have - need.get(card, 0)
            if extra > 0:
                name = next(r["Name"] for r in rows if key(r["Name"]) == card)
                n = _take(rows, card, d.title, extra, LOOSE,
                          prefer=lambda r, t=d.title: f"for {t}".lower() in r["Notes"].lower())
                moves.append((n, name, d.title, LOOSE))

    def fill(d, sources):
        need, names = lists[d.title]
        for card, want in need.items():
            for source in sources:
                short = want - at(rows).get(d.title, {}).get(card, 0)
                if short <= 0:
                    break
                n = _take(rows, card, source, short, d.title,
                          prefer=lambda r, t=d.title: (f"for {t}".lower() not in r["Notes"].lower(),
                                                       not r["Source"].lower().startswith(t.lower())))
                if n:
                    moves.append((n, names[card], source, d.title))

    first = [d for d in decks if assemble and d.title == assemble.title]
    for d in first:                                           # 2. the assembled deck takes what it lists
        fill(d, [LOOSE] + [o.title for o in decks if o.title != d.title])
    for d in decks:                                           # 3. loose copies go where they are listed
        if d not in first:
            fill(d, [LOOSE])
    return moves


def survey(rows, decks):
    """Each deck's list against the boxes: {title: {...}} with

    need / names   the list ({key: copies}, {key: name})
    here           copies of listed cards that are in the deck's own box
    away           [(name, copies short, {location: copies there})] listed cards that are in other places
    unowned        [(name, copies short)] listed cards with too few owned copies anywhere, proxies left out
    proxies        [name] listed cards the deck file marks as stand-ins
    strays         [(name, copies)] copies in the deck's box that its list doesn't have
    """
    where, total = at(rows), owned(rows)
    out = {}
    for d in decks:
        need, names = d.needs()
        box = where.get(d.title, Counter())
        info = {"need": need, "names": names, "here": 0, "away": [], "unowned": [], "strays": [],
                "proxies": sorted(names[k] for k in need if k in d.proxies)}
        for card, want in need.items():
            have = min(box.get(card, 0), want)
            info["here"] += have
            if card in d.proxies:
                continue
            if total.get(card, 0) < want:
                info["unowned"].append((names[card], want - total.get(card, 0)))
            if have < want:
                spots = {loc: c[card] for loc, c in where.items() if loc != d.title and c.get(card)}
                if spots:
                    info["away"].append((names[card], want - have, spots))
        for card, have in box.items():
            if have > need.get(card, 0):
                name = next(r["Name"] for r in rows if key(r["Name"]) == card)
                info["strays"].append((name, have - need.get(card, 0)))
        out[d.title] = info
    return out


def fetch_from(info):
    """[(name, copies, location)] for a surveyed deck's listed cards that aren't in its own box.

    A card with copies in several places counts where it would be fetched
    from: another deck's box in name order, Loose last.
    """
    out = []
    for name, short, spots in info["away"]:
        for loc, n in sorted(spots.items(), key=lambda x: (x[0] == LOOSE, x[0])):
            take = min(short, n)
            out.append((name, take, loc))
            short -= take
            if not short:
                break
    return out


def spread(info):
    """{location: copies} for a surveyed deck's listed cards that aren't in its own box."""
    out = Counter()
    for _, n, loc in fetch_from(info):
        out[loc] += n
    return out


def lends(state):
    """{deck title: {other deck: copies}}: cards in a deck's box that another deck lists and lacks."""
    out = {}
    for title, info in state.items():
        for _, n, loc in fetch_from(info):
            if loc != LOOSE:
                out.setdefault(loc, Counter())[title] += n
    return out


def shared(decks, rows):
    """[(name, owned copies, [decks that list it])] for cards more decks list than there are copies."""
    total, lists, names = owned(rows), {}, {}
    for d in decks:
        need, nm = d.needs()
        for card, q in need.items():
            if card not in d.proxies:
                lists.setdefault(card, []).append((d.title, q))
                names.setdefault(card, nm[card])
    out = []
    for card, users in lists.items():
        if len(users) > 1 and sum(q for _, q in users) > total.get(card, 0):
            out.append((names[card], total.get(card, 0), [t for t, _ in users]))
    return sorted(out)


__all__ = ["INV", "FIELDS", "LOOSE", "load", "save", "at", "owned", "settle", "survey", "fetch_from", "spread", "lends", "shared",
           "unknown_locations", "all_decks"]
