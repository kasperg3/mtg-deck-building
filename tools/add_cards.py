#!/usr/bin/env python3
"""Add a purchase to the inventory and say where each card goes.

Usage:
    python3 tools/add_cards.py cards.txt --set TDM                 # packs of one set
    python3 tools/add_cards.py cards.txt --source CardTrader       # singles from a shop
    python3 tools/add_cards.py - --set TDM --dry-run < cards.txt   # check the list, write nothing

The list has one card per line, in the form deck sites and scanner apps export:

    2 Card Name
    1 Card Name (TDM) 123
    1 Card Name (TDM) 123 *F*

A line without a count is one copy; a line without a set takes --set; a
number is needed only when the set has the card in several versions (the
regular one is assumed otherwise). `*F*` marks a foil. Blank lines and lines
starting with # are skipped.

Every line is checked against Scryfall first (the name, that the set has the
card, that the number is in the set); one mistake and nothing is written. The
cards are then added as Loose, a copy a deck lists and lacks goes into that
deck's box (the same move tools/sync_inventory.py makes), and the filing list
says which box and divider each card goes behind, in the order they stand
(storage.md; tools/storage.py).
"""

import argparse
import datetime
import difflib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inventory  # noqa: E402
import printings  # noqa: E402
import storage  # noqa: E402
from decks import all_decks, key  # noqa: E402

LINE = re.compile(r"^(?:(\d+)\s*x?\s+)?(.+?)(?:\s+[(\[]([A-Za-z0-9]{2,6})[)\]](?:\s+([A-Za-z0-9★†-]+))?)?(\s+\*[FE]\*)?$")


def parse(text, default_set=""):
    """[(line number, count, name, set, number, foil)] from a pasted list."""
    out = []
    for no, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith(("#", "//")):
            continue
        m = LINE.match(line)
        out.append((no, int(m.group(1) or 1), m.group(2).strip(), (m.group(3) or default_set).upper(), m.group(4) or "",
                    bool(m.group(5))))
    return out


def rows_for(lines, index, source, acquired, notes=""):
    """(inventory rows, problems, remarks) for parsed lines, each checked against the card index."""
    rows, problems, remarks = [], [], []
    names = {k: e["name"] for k, e in index["cards"].items()}
    for no, count, name, code, number, foil in lines:
        row = {"Count": count, "Name": name, "Set": code, "Number": number, "Location": inventory.LOOSE,
               "Source": source, "Acquired": acquired, "Notes": "; ".join(x for x in (notes, "foil" if foil else "") if x)}
        entry = printings.entry_for(row, index)
        if entry is None:
            close = difflib.get_close_matches(key(name), names, n=3, cutoff=0.75)
            problems.append(f"line {no}: no card is called '{name}'"
                            + (f" (did you mean {', '.join(names[c] for c in close)}?)" if close else ""))
            continue
        if key(name) in names and key(names[key(name)]) == key(name):
            row["Name"] = names[key(name)]                # Scryfall's spelling and capitals
        print_, status, others = printings.resolve(row, index)
        if status == printings.NOT_IN_SET:
            sets = sorted({p["set"] for p in entry["prints"] if p["paper"]})
            problems.append(f"line {no}: {code} has no {row['Name']}; it is printed in {', '.join(sets[:12])}"
                            + (" …" if len(sets) > 12 else ""))
        elif status == printings.NO_NUMBER:
            problems.append(f"line {no}: {code} has no number {number} for {row['Name']}; it has "
                            f"{', '.join(printings.describe(p).split(' ', 1)[1] for p in others[:8])}")
        elif status == printings.NO_SET:
            remarks.append(f"line {no}: {row['Name']} has no set, so it gets a stock picture (add `(SET)` or use --set)")
        elif status == printings.REGULAR:
            remarks.append(f"line {no}: {row['Name']} has {len(others) + 1} versions in {code}; took the regular one, "
                           f"{printings.describe(print_)} (add the number for {', '.join(printings.describe(p) for p in others[:3])})")
        rows.append(row)
    return rows, problems, remarks


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", help="the list of cards, or - to read it from standard input")
    ap.add_argument("--set", default="", help="set code for the lines that don't name one")
    ap.add_argument("--source", default="Bulk", help="where they came from: Bulk for packs (default), or the shop")
    ap.add_argument("--date", default=datetime.date.today().isoformat(), help="day acquired (default today)")
    ap.add_argument("--notes", default="", help="a note for every row")
    ap.add_argument("--dry-run", action="store_true", help="check the list and show the filing list; write nothing")
    args = ap.parse_args()

    text = sys.stdin.read() if args.file == "-" else Path(args.file).read_text()
    lines = parse(text, args.set)
    if not lines:
        sys.exit("the list has no cards")
    index = printings.load_index()
    new, problems, remarks = rows_for(lines, index, args.source, args.date, args.notes)
    if problems:
        print("\n".join(f"error: {p}" for p in problems), file=sys.stderr)
        sys.exit(f"nothing added: fix the {len(problems)} line{'s' if len(problems) != 1 else ''} above")
    for r in remarks:
        print(f"note: {r}")

    decks = all_decks()
    rows = inventory.load()
    for r in new:
        r["new"] = True                                   # follows the copies through the moves below
    rows += new
    inventory.settle(rows, decks)
    added = [r for r in rows if r.get("new")]
    boxes, _ = storage.load()
    copies = sum(r["Count"] for r in added)
    print(f"{'Would add' if args.dry_run else 'Added'} {copies} card{'s' if copies != 1 else ''} from {args.source}, "
          f"acquired {args.date}. Where they go:\n")
    print("\n".join(storage.filing(added, boxes, index)) if boxes else "  (no storage.md: they are Loose)")
    errors, notes = storage.check(boxes, rows, index)
    for n in notes + errors:
        print(f"\nnote: {n}")
    if args.dry_run:
        return
    for r in rows:
        r.pop("new", None)
    inventory.save(rows, decks)
    print("\nRecorded in inventory.csv. Check it with python3 tools/check_inventory.py, then commit.")


if __name__ == "__main__":
    main()
