#!/usr/bin/env python3
"""Storage: which box and which divider every loose card is behind.

storage.md lists the boxes and, in each, the dividers front to back. A loose
card (Location `Loose` in inventory.csv) is not recorded behind a divider: its
place follows from the card itself, so a new purchase needs no filing by hand
in the records, and the rule works with only the card in your hand:

    tokens           a token
    basics           a basic land
    from <Source>    a copy whose Source column is <Source> (a shop: bought singles)
    <SET>            a card of that set, by collector number
    other            whatever no divider above takes, by name

tried in that order, so a single bought from a shop goes with the singles even
when its set has a divider. Inside a divider the cards are in the order the
divider lists what it holds: each set by collector number, the rest by name.

Usage:
    python3 tools/storage.py                      # every box: its dividers, what is behind them, room left
    python3 tools/storage.py "Card Name"          # where every copy of a card is (part of a name is enough)
    python3 tools/storage.py --acquired 2027-01-03   # where the cards acquired that day go, in filing order
    python3 tools/storage.py --box "Box 1"        # a box's cards in the order they stand

tools/add_cards.py adds a purchase to the inventory and prints the same filing
list; tools/check_inventory.py fails when a loose card has no divider.
"""

import argparse
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inventory  # noqa: E402
import printings  # noqa: E402
from decks import ROOT, is_basic_name, key  # noqa: E402

STORAGE = ROOT / "storage.md"
CAPACITY = 400                    # cards a box holds when its heading doesn't say
TOKENS, BASICS, OTHER = "tokens", "basics", "other"
OWN_DIVIDER = 20                  # a set with this many cards behind `other` is worth a divider of its own
BOX = re.compile(r"^##\s+(.+?)(?:\s*\(holds\s+(\d+)\))?\s*$")
DIVIDER = re.compile(r"^[-*]\s+(.+?)\s*`([^`]*)`\s*$")
SET_CODE = re.compile(r"^[A-Za-z0-9]{2,6}$")


@dataclass
class Divider:
    box: str
    name: str
    holds: list                   # in order: "tokens", "basics", "other", ("from", source) or a set code

    @property
    def label(self):
        return ", ".join(f"from {h[1]}" if isinstance(h, tuple) else h for h in self.holds)

    @property
    def sets(self):
        return [h for h in self.holds if isinstance(h, str) and h not in (TOKENS, BASICS, OTHER)]


@dataclass
class Box:
    name: str
    capacity: int = CAPACITY
    dividers: list = field(default_factory=list)


def parse(text):
    """(boxes, problems) from the text of storage.md."""
    boxes, problems = [], []
    for no, line in enumerate(text.splitlines(), 1):
        line = line.rstrip()
        m = BOX.match(line)
        if m:
            boxes.append(Box(m.group(1).strip(), int(m.group(2) or CAPACITY)))
            continue
        if not line.startswith(("-", "*")) or not boxes:
            continue
        m = DIVIDER.match(line)
        if not m:
            problems.append(f"storage.md line {no}: a divider is `- Name` and then what it holds in backticks")
            continue
        holds = []
        for item in (x.strip() for x in m.group(2).split(",")):
            if item.lower() in (TOKENS, BASICS, OTHER):
                holds.append(item.lower())
            elif item.lower().startswith("from ") and item[5:].strip():
                holds.append(("from", item[5:].strip()))
            elif SET_CODE.match(item):
                holds.append(item.upper())
            else:
                problems.append(f"storage.md line {no}: '{item}' is not a set code, tokens, basics, other or "
                                f"`from <Source>`")
        boxes[-1].dividers.append(Divider(boxes[-1].name, m.group(1).strip(), holds))
    seen = {}
    for b in boxes:
        if sum(1 for x in boxes if x.name == b.name) > 1 and b is next(x for x in boxes if x.name == b.name):
            problems.append(f"storage.md: two boxes are called '{b.name}'")
        for d in b.dividers:
            if not d.holds:
                problems.append(f"storage.md: the divider '{d.name}' in {b.name} holds nothing")
            for h in d.holds:
                shown = f"from {h[1]}" if isinstance(h, tuple) else h
                if h in seen:
                    problems.append(f"storage.md: {shown} is behind two dividers ({seen[h]} and {d.name})")
                seen.setdefault(h, d.name)
    return boxes, problems


def load(path=STORAGE):
    """(boxes, problems). No file means no boxes: the loose cards are then just loose."""
    path = Path(path)
    return parse(path.read_text()) if path.exists() else ([], [])


def is_token(row, index=None):
    """A token or an emblem: by card data when there is some, by its name otherwise."""
    if index:
        return key(row["Name"]) not in (index.get("cards") or {}) and printings.entry_for(row, index) is not None
    return bool(re.search(r"\s(token|emblem)$", row["Name"], re.I))


def slot(row, boxes, index=None):
    """(divider, sort key) for a loose row, or (None, None) when no divider takes it."""
    want = {}
    for b in boxes:
        for d in b.dividers:
            for i, h in enumerate(d.holds):
                want[h] = (d, i)
    by_name = (key(row["Name"]),)
    if is_token(row, index):
        kinds = [TOKENS]
    elif is_basic_name(row["Name"]):
        kinds = [BASICS]
    else:
        kinds = []
    code = (row.get("Set") or "").strip().upper()
    for h in kinds + [("from", row.get("Source", ""))]:
        if h in want:
            d, i = want[h]
            return d, (i, *by_name)
    if code in want:
        d, i = want[code]
        print_ = printings.resolve(row, index)[0] if index else None
        return d, (i, *printings.number_key(print_["n"] if print_ else row.get("Number") or ""), *by_name)
    if OTHER in want:
        d, i = want[OTHER]
        return d, (i, *by_name)
    return None, None


def layout(rows, boxes, index=None):
    """Where the loose rows stand. Returns (placed, unplaced): placed is {id(divider): [(row, printing)]} in the
    order the cards stand behind that divider; unplaced is the loose rows no divider takes."""
    placed, unplaced = {id(d): [] for b in boxes for d in b.dividers}, []
    for r in rows:
        if r["Location"] != inventory.LOOSE:
            continue
        d, order = slot(r, boxes, index)
        if d is None:
            unplaced.append(r)
            continue
        placed[id(d)].append((order, r, printings.resolve(r, index)[0] if index else None))
    return {k: [(r, p) for _, r, p in sorted(v, key=lambda x: x[0])] for k, v in placed.items()}, unplaced


def where(row, boxes, index=None):
    """"Box 1 · The Hobbit" for a loose row, its deck for a row in a deck's box."""
    if row["Location"] != inventory.LOOSE:
        return row["Location"]
    d, _ = slot(row, boxes, index)
    return f"{d.box} · {d.name}" if d else inventory.LOOSE


def number_of(row, print_):
    """What to look for on the card: "HOB 123" when the printing is known, the set alone otherwise."""
    if print_:
        return f"{print_['set']} {print_['n']}"
    return " ".join(x for x in (row.get("Set"), row.get("Number")) if x)


def check(boxes, rows, index=None, known_sets=None):
    """(errors, notes) about the layout: every loose card needs a divider; a full box and a set that has
    outgrown `other` are worth a note."""
    errors, notes = [], []
    if not boxes:
        return errors, notes
    placed, unplaced = layout(rows, boxes, index)
    if unplaced:
        sets = Counter()
        for r in unplaced:
            sets[r["Set"] or "no set"] += r["Count"]
        errors.append(f"{sum(sets.values())} loose card{'s have' if sum(sets.values()) != 1 else ' has'} no divider "
                      f"({', '.join(f'{n} {s}' for s, n in sets.most_common(8))}): name the set behind a divider "
                      f"in storage.md, or add a divider that holds `other`")
    if known_sets is not None:
        for b in boxes:
            for d in b.dividers:
                for s in d.sets:
                    if s not in known_sets:
                        errors.append(f"storage.md: '{s}' (behind {d.name}) is not a set code Scryfall knows")
    for b in boxes:
        n = sum(r["Count"] for d in b.dividers for r, _ in placed[id(d)])
        if n > b.capacity:
            notes.append(f"{b.name} holds {n} cards and has room for {b.capacity}: move a divider to another box "
                         f"in storage.md, or add a box")
        for d in b.dividers:
            if OTHER not in d.holds:
                continue
            sets = Counter()
            for r, _ in placed[id(d)]:
                if r["Set"]:
                    sets[r["Set"]] += r["Count"]
            for s, c in sets.most_common():
                if c >= OWN_DIVIDER:
                    notes.append(f"{c} {s} cards are behind '{d.name}': give {s} a divider of its own in storage.md")
    return errors, notes


def summary(boxes, rows, index=None):
    """[(box, cards in it, [(divider, cards, {set: cards}, (first, last) number or None)])]."""
    placed, _ = layout(rows, boxes, index)
    out = []
    for b in boxes:
        ds = []
        for d in b.dividers:
            stack = placed[id(d)]
            sets = Counter()
            for r, _ in stack:
                sets[r["Set"] or "no set"] += r["Count"]
            numbered = [p["n"] for r, p in stack if p and r["Set"] in d.sets]
            span = (numbered[0], numbered[-1]) if len(d.sets) == 1 and len(sets) == 1 and numbered else None
            ds.append((d, sum(sets.values()), sets, span))
        out.append((b, sum(n for _, n, _, _ in ds), ds))
    return out


def filing(rows, boxes, index=None, only=None):
    """Lines that say where `rows` go: the loose ones by box and divider in the order they stand, then the
    ones that went into a deck's box. `only` keeps it to one box."""
    placed, unplaced = layout(rows, boxes, index)
    lines = []
    for b in boxes:
        if only is not None and b is not only:
            continue
        for d in b.dividers:
            stack = placed[id(d)]
            if not stack:
                continue
            lines.append(f"{b.name} › {d.name} ({sum(r['Count'] for r, _ in stack)})")
            lines += [f"  {r['Count']:>2}  {number_of(r, p):<10} {r['Name']}" for r, p in stack]
    if only is not None:
        return lines
    if unplaced:
        lines.append(f"No divider ({sum(r['Count'] for r in unplaced)})")
        lines += [f"  {r['Count']:>2}  {number_of(r, None):<10} {r['Name']}" for r in sorted(unplaced, key=lambda r: key(r["Name"]))]
    decks = {}
    for r in rows:
        if r["Location"] != inventory.LOOSE:
            decks.setdefault(r["Location"], []).append(r)
    for title, rs in sorted(decks.items()):
        lines.append(f"The {title} box ({sum(r['Count'] for r in rs)})")
        lines += [f"  {r['Count']:>2}  {number_of(r, None):<10} {r['Name']}" for r in sorted(rs, key=lambda r: key(r["Name"]))]
    return lines


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("card", nargs="*", help="find a card: where every copy is")
    ap.add_argument("--acquired", metavar="DATE", help="where the cards acquired that day go (YYYY-MM-DD)")
    ap.add_argument("--box", metavar="NAME", help="list a box's cards in the order they stand")
    args = ap.parse_args()
    boxes, problems = load()
    for p in problems:
        print(f"error: {p}", file=sys.stderr)
    if not boxes:
        sys.exit("storage.md has no boxes (a box is a `## Box 1 (holds 400)` heading with `- Divider `SET`` lines)")
    rows = inventory.load()
    index = printings.load_index()

    if args.card:
        q = key(" ".join(args.card))
        hits = [r for r in rows if q in key(r["Name"])]
        if not hits:
            sys.exit(f"no owned card has '{' '.join(args.card)}' in its name")
        for r in sorted(hits, key=lambda r: (key(r["Name"]), r["Location"])):
            place = where(r, boxes, index)
            print(f"{r['Count']:>2}  {r['Name']:<34} {number_of(r, printings.resolve(r, index)[0]):<10} "
                  + (place if r["Location"] == inventory.LOOSE else f"the {place} box"))
        return
    if args.acquired:
        new = [r for r in rows if r["Acquired"] == args.acquired]
        if not new:
            sys.exit(f"no row was acquired on {args.acquired}")
        print("\n".join(filing(new, boxes, index)))
        return
    if args.box:
        box = next((b for b in boxes if key(b.name) == key(args.box)), None)
        if box is None:
            sys.exit(f"no box called '{args.box}' (have: {', '.join(b.name for b in boxes)})")
        print("\n".join(filing(rows, boxes, index, only=box)))
        return

    for b, n, ds in summary(boxes, rows, index):
        print(f"{b.name}: {n} of {b.capacity} cards, room for {max(b.capacity - n, 0)}")
        for d, count, sets, span in ds:
            detail = f"{span[0]}–{span[1]}" if span else ", ".join(f"{c} {s}" for s, c in sets.most_common(6))
            print(f"  {d.name:<28} {count:>4}  {d.label}" + (f"  ({detail})" if detail and (span or len(sets) > 1) else ""))
    loose = sum(r["Count"] for r in rows if r["Location"] == inventory.LOOSE)
    in_decks = Counter()
    for r in rows:
        if r["Location"] != inventory.LOOSE:
            in_decks[r["Location"]] += r["Count"]
    print(f"Deck boxes: " + " · ".join(f"{t} {n}" for t, n in sorted(in_decks.items())))
    errors, notes = check(boxes, rows, index)
    for n in notes:
        print(f"note: {n}")
    for e in errors + problems:
        print(f"error: {e}", file=sys.stderr)
    print(f"{loose} loose cards in {len(boxes)} boxes, {sum(len(b.dividers) for b in boxes)} dividers")
    if errors or problems:
        sys.exit(1)


if __name__ == "__main__":
    main()
