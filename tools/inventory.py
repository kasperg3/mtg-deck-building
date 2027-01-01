#!/usr/bin/env python3
"""The inventory: every copy I own and the one place it is in.

inventory.csv has one row per stack of identical copies in one place:

    Count, Name, Set, Number, Location, Source, Acquired, Notes

Set and Number say which printing the copies are (Scryfall's set code and the
collector number; Number only where the set has the card in more than one
version). tools/printings.py matches them to a printing.

Location is `Loose` or the name of a deck. A deck holds the cards on its list
(tools/decks.py) and nothing else, and a copy is in one place: two decks can
list the same card only when there are two copies of it.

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


def settle(rows, decks):
    """Bring the locations in line with the deck lists. Returns the moves as (copies, name, from, to).

      * a copy in a deck's box that the deck doesn't list goes to Loose;
      * a card a deck lists and lacks takes a Loose copy, when there is one
        (first a copy bought "for <Deck>", then one from that deck's precon).

    A copy is never taken out of a deck that lists it: when two lists want the
    one copy, the second is short of it and survey() reports that.
    """
    moves = []
    lists = {d.title: d.needs() for d in decks}
    for d in decks:                                           # 1. strays out
        need, _ = lists[d.title]
        for card, have in list(at(rows).get(d.title, {}).items()):
            extra = have - need.get(card, 0)
            if extra > 0:
                name = next(r["Name"] for r in rows if key(r["Name"]) == card)
                n = _take(rows, card, d.title, extra, LOOSE,
                          prefer=lambda r, t=d.title: (f"for {t}".lower() in r["Notes"].lower(),
                                                       r["Source"].lower().startswith(t.lower())))
                moves.append((n, name, d.title, LOOSE))
    for d in decks:                                           # 2. loose copies go where they are listed
        need, names = lists[d.title]
        for card, want in need.items():
            short = want - at(rows).get(d.title, {}).get(card, 0)
            if short > 0:
                n = _take(rows, card, LOOSE, short, d.title,
                          prefer=lambda r, t=d.title: (f"for {t}".lower() not in r["Notes"].lower(),
                                                       not r["Source"].lower().startswith(t.lower())))
                if n:
                    moves.append((n, names[card], LOOSE, d.title))
    return moves


def survey(rows, decks):
    """Each deck's list against its box: {title: {...}} with

    need / names   the list ({key: copies}, {key: name})
    here           copies of listed cards that are in the deck's box
    missing        [(name, copies short, {location: copies there})] listed cards the box is short of,
                   with where other copies are (nowhere: not owned); proxies left out
    proxies        [name] listed cards the deck file marks as stand-ins
    """
    where = at(rows)
    out = {}
    for d in decks:
        need, names = d.needs()
        box = where.get(d.title, Counter())
        info = {"need": need, "names": names, "here": 0, "missing": [],
                "proxies": sorted(names[k] for k in need if k in d.proxies)}
        for card, want in need.items():
            have = min(box.get(card, 0), want)
            info["here"] += have
            if have < want and card not in d.proxies:
                spots = {loc: c[card] for loc, c in where.items() if loc != d.title and c.get(card)}
                info["missing"].append((names[card], want - have, spots))
        out[d.title] = info
    return out


__all__ = ["INV", "FIELDS", "LOOSE", "load", "save", "at", "owned", "settle", "survey", "unknown_locations", "all_decks"]
