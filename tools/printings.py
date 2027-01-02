#!/usr/bin/env python3
"""Which printing of a card an inventory row is, so the site shows the copy I own.

A row of inventory.csv names its printing with **Set** (Scryfall's set code)
and, when the set has the card in more than one version, **Number** (the
collector number, bottom left on the card). This module turns that into one
Scryfall printing and says how sure the match is:

    exact      Set and Number name a printing, or the set has the card once
    regular    the set has several versions and the row doesn't say which:
               the regular one is assumed (words in Notes such as
               "showcase", "borderless", "extended art", "surge foil" are
               followed first)
    no set     no Set recorded: a stock picture is shown
    not in set the card was never printed in that set: a mistake in the row
    no number  the set doesn't have that collector number for the card: a mistake in the row
    unknown    Scryfall doesn't know the card name

Usage:
    python3 tools/printings.py                 # every row that isn't an exact match
    python3 tools/printings.py "Card Name"     # the printings of a card: set, number, what it is
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from decks import ROOT, key  # noqa: E402

IMAGE_HOST = "https://cards.scryfall.io"
EXACT, REGULAR, NO_SET, NOT_IN_SET, NO_NUMBER, UNKNOWN = "exact", "regular", "no set", "not in set", "no number", "unknown"
UNVERIFIED = "unverified"
MISTAKES = (NOT_IN_SET, NO_NUMBER, UNKNOWN)

# Words in a row's Notes -> what the printing must be (a trait or promo type from the index).
HINTS = [(r"\bshowcase\b", "showcase"), (r"\bborderless\b", "borderless"), (r"\bextended[ -]?art\b", "extendedart"),
         (r"\bfull[ -]?art\b", "full art"), (r"\bsurge foil\b", "surgefoil"), (r"\bgalaxy foil\b", "galaxyfoil"),
         (r"\bretro\b", "retro frame"), (r"\betched\b", "etched")]


def image(print_, size="normal", face="front"):
    """The picture of a printing. size: normal, large, art_crop, small."""
    i = print_.get("id") or ""
    return f"{IMAGE_HOST}/{size}/{face}/{i[0]}/{i[1]}/{i}.jpg" if len(i) > 2 and print_.get("img") else ""


def images(print_):
    """[{normal, large, art_crop}] for the printing's faces, the shape the index uses for its stock picture."""
    faces = ["front", "back"] if print_.get("back") else ["front"]
    return [{s: image(print_, s, f) for s in ("normal", "large", "art_crop")} for f in faces if image(print_, "normal", f)]


def number_key(n):
    m = re.match(r"\d+", n or "")
    return (int(m.group()) if m else 10 ** 6, n or "")


def describe(print_):
    """"LCI 304, showcase" for a printing."""
    extra = [t for t in print_.get("traits", []) if t != "inverted"]
    if print_.get("finishes") == ["foil"]:      # a set-wide foil treatment is only this printing's when it has no other finish
        extra += [t for t in ("surgefoil", "galaxyfoil", "ripplefoil") if t in print_.get("promo_types", [])]
        extra.append("foil only")
    return f"{print_['set']} {print_['n']}" + (f", {', '.join(dict.fromkeys(extra))}" if extra else "")


def what(print_):
    """Everything a printing is, for matching the hints: traits and promo types."""
    return set(print_.get("traits", [])) | set(print_.get("promo_types", []))


def plainness(print_):
    """Sort key: the regular version of a card in a set comes first."""
    special = {"surgefoil", "galaxyfoil", "ripplefoil", "bundle", "prerelease", "promopack", "serialized"}
    foil_only = print_.get("finishes") == ["foil"]
    # a foil treatment tagged on a printing that also comes non-foil is the whole set's tag, not a special version
    tagged = special & set(print_.get("promo_types", [])) if foil_only else set()
    return (len([t for t in print_.get("traits", []) if t != "inverted"]) + len(tagged), foil_only,
            number_key(print_.get("n")))


def entry_for(row, index):
    """The index entry for a row's card: a card, or a token for "Blood Token" in a T-set."""
    name = row["Name"]
    cards, tokens = index.get("cards") or {}, index.get("tokens") or {}
    if key(name) in cards:
        return cards[key(name)]
    bare = re.sub(r"\s+token$", "", name, flags=re.I)
    return tokens.get(key(bare)) or tokens.get(key(name))


def resolve(row, index):
    """(printing or None, status, the other versions it could be) for one inventory row."""
    entry = entry_for(row, index)
    if not entry:
        return None, UNKNOWN, []
    prints = [p for p in entry.get("prints", []) if p.get("paper")]
    code, number = (row.get("Set") or "").strip().upper(), (row.get("Number") or "").strip()
    if not code:
        return None, NO_SET, []
    here = sorted((p for p in prints if p["set"] == code), key=plainness)
    if not here:
        # a card looked up by name, newer than the bulk data: its other printings aren't known yet
        return None, (UNVERIFIED if entry.get("partial") else NOT_IN_SET), []
    if number:
        hit = [p for p in here if p["n"].lower() == number.lower()]
        return (hit[0], EXACT, []) if hit else (None, NO_NUMBER, here)
    if len(here) == 1:
        return here[0], EXACT, []
    wanted = {trait for rx, trait in HINTS if re.search(rx, row.get("Notes") or "", re.I)}
    if wanted:
        match = [p for p in here if wanted <= what(p)]
        if len(match) == 1:
            return match[0], EXACT, []
        if match:
            return match[0], REGULAR, match[1:]
    # the same card twice under one frame (a foil-only reprint of the regular one) is still the regular one
    return here[0], REGULAR, here[1:]


def chosen(rows, index, location=None, source=None):
    """{card key: printing} to show for each owned card: the copy in `location` first (a deck's box),
    then one from `source` (a precon), then any copy.

    When the copy that ranks first has no known printing, the card is left out
    (a stock picture is shown): another copy's printing would be the wrong one.
    """
    best = {}
    for r in rows:
        print_, status, _ = resolve(r, index)
        rank = (r.get("Location") == location, bool(source) and r.get("Source") == source,
                print_ is not None, status == EXACT, r.get("Count", 0))
        k = key(r["Name"])
        if k not in best or rank > best[k][0]:
            best[k] = (rank, print_)
    return {k: p for k, (_, p) in best.items() if p}


def load_index():
    """The card index; downloaded first when this checkout has none yet."""
    path = ROOT / ".cache" / "card-index.json"
    if not path.exists():
        from build_comparison import load_index as build
        return build(refresh=False, max_age_days=7)
    return json.loads(path.read_text())


def main():
    import inventory
    index = load_index()
    if len(sys.argv) > 1:
        name = " ".join(sys.argv[1:])
        entry = entry_for({"Name": name}, index)
        if not entry:
            sys.exit(f"Scryfall has no card called '{name}'")
        for p in sorted((p for p in entry["prints"] if p["paper"]), key=lambda p: (p["released"], p["set"], number_key(p["n"]))):
            print(f"{p['set']:<6}{p['n']:>6}  {p['released']}  {p['set_name']}"
                  + (f"  ({describe(p).split(', ', 1)[1]})" if ", " in describe(p) else ""))
        return
    for r in inventory.load():
        print_, status, others = resolve(r, index)
        if status == EXACT:
            continue
        line = f"{status:<11}{r['Count']} {r['Name']} [{r['Set'] or '-'}{' ' + r['Number'] if r['Number'] else ''}] in {r['Location']}"
        if status == REGULAR:
            line += f": took {describe(print_)}; also {', '.join(describe(p) for p in others[:5])}"
        print(line)


if __name__ == "__main__":
    main()
