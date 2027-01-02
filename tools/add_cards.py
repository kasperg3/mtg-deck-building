#!/usr/bin/env python3
"""Add a purchase to the inventory and say where each card goes.

Usage:
    python3 tools/add_cards.py cards.txt --set TDM                 # packs of one set
    python3 tools/add_cards.py cards.txt --source CardTrader       # singles from a shop
    python3 tools/add_cards.py - --set TDM --dry-run < cards.txt   # check the list, write nothing
    python3 tools/add_cards.py export.csv                          # a Sorted export: which days it holds
    python3 tools/add_cards.py export.csv --since 2027-01-01       # ...add what was scanned from that day on

A text list has one card per line, in the form deck sites and scanner apps export:

    2 Card Name
    1 Card Name (TDM) 123
    1 Card Name (TDM) 123 *F*

A line without a count is one copy. A line without a set takes --set, and
without that it is recorded with no printing (the site shows a stock picture
until the set is filled in): right for a card whose printing isn't known yet.
A number is needed only when the set has the card in several versions (the
regular one is assumed otherwise). `*F*` marks a foil. Blank lines and lines
starting with # are skipped.

A CSV exported from the Sorted app (or Dragon Shield Scanner) is read as it
is: the whole collection can be exported every time, and --since or --bought
picks the scans to add by their "Date Bought" (the day they were scanned).
Each card keeps that day as its Acquired date, its set and collector number,
and "foil" or "surge foil" in Notes. Cards in one of the app's folders are
left out unless --folder names it. Days that are already in the inventory are
refused, so the same scans aren't added twice (--again overrides).

Every line is checked against Scryfall first (the name, that the set has the
card, that the number is in the set); one mistake and nothing is written. The
cards are then added as Loose, a copy a deck lists and lacks goes into that
deck's box (the same move tools/sync_inventory.py makes), and the filing list
says which box and divider each card goes behind, in the order they stand
(storage.md; tools/storage.py).
"""

import argparse
import csv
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


FINISHES = {"foil": "foil", "surge foil": "surge foil", "etched": "etched foil"}      # a CSV's Printing column -> Notes


def parse(text, default_set=""):
    """[{no, count, name, set, number, note}] from a pasted list; `no` is the line number."""
    out = []
    for no, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith(("#", "//")):
            continue
        m = LINE.match(line)
        out.append({"no": no, "count": int(m.group(1) or 1), "name": m.group(2).strip(),
                    "set": (m.group(3) or default_set).upper(), "number": m.group(4) or "", "note": "foil" if m.group(5) else ""})
    return out


def is_export(text):
    """A CSV from Sorted or Dragon Shield Scanner: a `"sep=,"` line, then a header with these columns."""
    head = text.lstrip("\ufeff")[:600]
    return "Card Name" in head and "Set Code" in head and "Quantity" in head


def parse_export(text):
    """[{no, count, name, set, number, note, date, folder}] from a Sorted export, every row of it."""
    lines = text.lstrip("\ufeff").splitlines()
    skip = 1 if lines and lines[0].strip().strip('"').lower().startswith("sep=") else 0
    out = []
    for no, r in enumerate(csv.DictReader(lines[skip:]), skip + 2):
        if not (r.get("Card Name") or "").strip():
            continue
        if (r.get("Collection") or "mtg").lower() not in ("mtg", "magic", ""):
            continue                                    # the app holds other games too
        out.append({"no": no, "count": int(r.get("Quantity") or 1), "name": r["Card Name"].strip(),
                    "set": (r.get("Set Code") or "").strip().upper(), "number": (r.get("Card Number") or "").strip(),
                    "note": FINISHES.get((r.get("Printing") or "").strip().lower(), ""),
                    "date": (r.get("Date Bought") or "").strip(), "folder": (r.get("List Name") or r.get("Folder Name") or "").strip()})
    return out


def days(lines, rows, source):
    """[(day, cards in the export, cards in the inventory from `source` acquired that day)] for an export's rows."""
    have = {}
    for r in rows:
        if r["Source"] == source:
            have[r["Acquired"]] = have.get(r["Acquired"], 0) + r["Count"]
    out = {}
    for x in lines:
        out[x["date"]] = out.get(x["date"], 0) + x["count"]
    return [(d, n, have.get(d, 0)) for d, n in sorted(out.items())]


def rows_for(lines, index, source, acquired, notes=""):
    """(inventory rows, problems, remarks) for parsed lines, each checked against the card index."""
    rows, problems, remarks = [], [], []
    names = {k: e["name"] for k, e in index["cards"].items()}
    for x in lines:
        no, count, name, code, number = x["no"], x["count"], x["name"], x["set"], x["number"]
        row = {"Count": count, "Name": name, "Set": code, "Number": number, "Location": inventory.LOOSE,
               "Source": source, "Acquired": x.get("date") or acquired,
               "Notes": "; ".join(n for n in (notes, x.get("note")) if n)}
        entry = printings.entry_for(row, index)
        if entry is None:
            close = difflib.get_close_matches(key(name), names, n=3, cutoff=0.75)
            problems.append(f"line {no}: no card is called '{name}'"
                            + (f" (did you mean {', '.join(names[c] for c in close)}?)" if close else ""))
            continue
        if key(name) in names:
            row["Name"] = names[key(name)]                # Scryfall's spelling, and both faces of a two-faced card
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
    ap.add_argument("--date", default=datetime.date.today().isoformat(),
                    help="day acquired (default today; a Sorted export's rows keep their own day)")
    ap.add_argument("--since", metavar="DAY", help="a Sorted export: only what was scanned on or after this day")
    ap.add_argument("--bought", metavar="DAY", help="a Sorted export: only what was scanned on this day")
    ap.add_argument("--folder", metavar="NAME", help="a Sorted export: the cards in this folder (default: those in none)")
    ap.add_argument("--again", action="store_true", help="a Sorted export: add days the inventory already has cards from")
    ap.add_argument("--notes", default="", help="a note for every row")
    ap.add_argument("--dry-run", action="store_true", help="check the list and show the filing list; write nothing")
    args = ap.parse_args()

    text = sys.stdin.read() if args.file == "-" else Path(args.file).read_text(encoding="utf-8-sig")
    if is_export(text):
        lines = [x for x in parse_export(text) if x["folder"] == (args.folder or "")]
        table = days(lines, inventory.load(), args.source)
        if not (args.since or args.bought):
            print(f"A Sorted export with {sum(n for _, n, _ in table)} cards"
                  + (f" in the folder {args.folder}" if args.folder else " outside folders") + ", by the day they were scanned:\n")
            for d, n, have in table:
                print(f"  {d or '(no day)':<12}{n:>5} cards   " + (f"{have} already in the inventory from {args.source}" if have else "new"))
            sys.exit("\nPick the scans to add with --since DAY or --bought DAY.")
        lines = [x for x in lines if (x["date"] == args.bought if args.bought else x["date"] >= args.since)]
        known = [(d, have) for d, n, have in table if have and any(x["date"] == d for x in lines)]
        if known and not args.again:
            sys.exit("nothing added: the inventory already has cards from " + args.source + " acquired "
                     + ", ".join(f"{d} ({have})" for d, have in known) + ". Pick later days, or pass --again to add these on top.")
    else:
        lines = parse(text, args.set)
    if not lines:
        sys.exit("the list has no cards" + (" for those days" if is_export(text) else ""))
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
    when = sorted({r["Acquired"] for r in added})
    print(f"{'Would add' if args.dry_run else 'Added'} {copies} card{'s' if copies != 1 else ''} from {args.source}, "
          f"acquired {when[0] if len(when) == 1 else when[0] + ' to ' + when[-1]}. Where they go:\n")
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
