#!/usr/bin/env python3
"""Make a swap in a deck and record it everywhere it has to be recorded.

Usage:
    python3 tools/swap.py "<Deck>" --in "Card In" --out "Card Out" --why "One or two sentences."
    python3 tools/swap.py "<Deck>" --in A --out B --why "…" --in C --out D --why "…" --title "Evasion package"
    python3 tools/swap.py "<Deck>" --in A --out B --why "…" --dry-run      # show what would change, write nothing

One command instead of five edits by hand. For every --in/--out/--why it

  1. checks the swap: the card going out is on the list, the card coming in
     isn't, fits the deck's colour identity and is legal in its format, and a
     loose copy of it is owned (a card is in one place: a copy in another
     deck's box doesn't count);
  2. rewrites decks/<deck>.md: the card comes off its section, the new one goes
     into the section for its type, in mana value order, and the section
     counts are corrected;
  3. appends the swap and its reason to the deck's Changelog, and, when the
     deck has an upgrade spec that is in use (comparisons/<deck>-upgrades.json,
     not shelved), to the spec's deck_changes, which is what the website
     shows as the reason a card is in the deck;
  4. rewrites the deck's Tokens section (tools/tokens.py);
  5. moves the copies in inventory.csv (tools/sync_inventory.py's moves) and
     says which box and divider to take the new card from and where the old
     one goes;
  6. runs tools/check_inventory.py.

It also prints a second look at the swap, which never blocks it:
  - the deck before and after: cards by type, average mana value, mana
    symbols per colour;
  - a card coming in that the deck's changelog already names (it was cut
    before, or weighed and left out: the entry says why);
  - what else in the deck needs a card going out (cards that search for it
    or name its type, an engine left without enablers;
    tools/deck_dependencies.py);
  - what an incoming token, counter or trigger doubler multiplies in this
    deck (tools/multipliers.py);
  - where the upgrade spec's texts name a card going out, to reword.
Run it with --dry-run on a proposal before showing it to the user.

Nothing is written unless every swap passes step 1. --why is about the card
coming in: what it does for the deck, and why the card going out is the one
to lose. Several swaps in one call are one changelog entry (--title names it).

A card that isn't owned yet: add the purchase first (tools/add_cards.py), or
pass --proxy to list it as a stand-in on the deck's Proxies line. The command
zone (a commander, an Oathbreaker, a Signature Spell) is changed by hand.
"""

import argparse
import json
import re
import subprocess
import sys
import tempfile
import urllib.error
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inventory  # noqa: E402
import storage  # noqa: E402
import tokens  # noqa: E402
from build_comparison import fetch_cards, load_index  # noqa: E402
from decks import (COMMAND_SECTIONS, NOT_CARDS, ROOT, SIDEBOARD, all_decks, changelog_mentions, check_deck,  # noqa: E402
                   find_deck, is_basic_name, key, load_deck)
from pool import SECTIONS, fits, section  # noqa: E402

HEADING = re.compile(r"^##\s+(.+?)\s*(?:\((\d+)\))?\s*$")
CARD = re.compile(r"^(\d+)\s+(.+?)\s*$")
PLURAL = {"Sorcery": "Sorceries", "Other": "Other"}


def heading_for(type_line):
    sec = section(type_line)
    return PLURAL.get(sec, sec + "s")


def order(name, cards):
    """Where a card stands in its section: basic lands last, then by mana value, then by name."""
    info = cards.get(key(name)) or {}
    return ("Basic" in info.get("type_line", ""), info.get("cmc") or 0, name.lower())


def blocks(lines):
    """[(heading, first line, end)] for every `## ` section of a deck file, in file order."""
    starts = [i for i, ln in enumerate(lines) if ln.startswith("## ")]
    return [(HEADING.match(lines[a]).group(1), a, b) for a, b in zip(starts, starts[1:] + [len(lines)])]


def is_main(heading):
    return key(heading) not in NOT_CARDS | COMMAND_SECTIONS | {SIDEBOARD}


def rewrite(text, pairs, cards, when, title=""):
    """The deck file with the swaps made: (new text, problems). `pairs` is [(card in, card out, why)].

    A pure function of the file's text, so it can be tested and dry-run. It
    doesn't know what is owned: main() checks that.
    """
    lines, problems = text.rstrip("\n").split("\n"), []
    for name_in, name_out, _ in pairs:
        # --- the card going out
        found = None
        for heading, a, b in blocks(lines):
            for i in range(a + 1, b):
                m = CARD.match(lines[i])
                if m and key(m.group(2)) == key(name_out) and key(heading) not in NOT_CARDS:
                    found = (heading, i, int(m.group(1)), m.group(2))
        if not found:
            problems.append(f"{name_out} is not on the list")
            continue
        heading_out, i, qty, _ = found
        if not is_main(heading_out):
            problems.append(f"{name_out} is under '{heading_out}': change the command zone or the sideboard by hand")
            continue
        listed = {key(CARD.match(ln).group(2)) for h, a, b in blocks(lines) if key(h) not in NOT_CARDS
                  for ln in lines[a + 1:b] if CARD.match(ln)}
        if key(name_in) in listed and not is_basic_name(name_in):
            problems.append(f"{name_in} is already on the list")
            continue
        if qty > 1:
            lines[i] = f"{qty - 1} {found[3]}"
        else:
            del lines[i]
        # --- the card coming in: the section for its type, or the one the other card left when the file
        #     isn't grouped by type
        want = heading_for((cards.get(key(name_in)) or {}).get("type_line", ""))
        mains = [h for h, _, _ in blocks(lines) if is_main(h)]
        by_type = any(h in [PLURAL.get(s, s + "s") for s in SECTIONS] for h in mains)
        target = next((h for h in mains if key(h) == key(want)), None) or (None if by_type else heading_out)
        if target is None:                                       # a type the deck had no section for yet
            canon = [PLURAL.get(s, s + "s") for s in SECTIONS] + ["Other"]
            later = [h for h, _, _ in blocks(lines)
                     if not is_main(h) and key(h) not in COMMAND_SECTIONS or h in canon[canon.index(want) + 1:]]
            at = next((a for h, a, _ in blocks(lines) if h == later[0]), len(lines)) if later else len(lines)
            lines[at:at] = [f"## {want} (0)", ""]
            target = want
        _, a, b = next(x for x in blocks(lines) if x[0] == target)
        rows = [j for j in range(a + 1, b) if CARD.match(lines[j])]
        same = next((j for j in rows if key(CARD.match(lines[j]).group(2)) == key(name_in)), None)
        if same is not None:                                     # another basic land of a kind already there
            m = CARD.match(lines[same])
            lines[same] = f"{int(m.group(1)) + 1} {m.group(2)}"
        else:
            after = next((j for j in rows if order(CARD.match(lines[j]).group(2), cards) > order(name_in, cards)),
                         rows[-1] + 1 if rows else a + 1)
            lines.insert(after, f"1 {name_in}")
    if problems:
        return text, problems
    # --- section counts, and sections that are empty now
    for heading, a, b in reversed(blocks(lines)):
        if key(heading) in NOT_CARDS:
            continue
        n = sum(int(CARD.match(ln).group(1)) for ln in lines[a + 1:b] if CARD.match(ln))
        if n == 0 and is_main(heading):
            del lines[a:b]
        elif HEADING.match(lines[a]).group(2) is not None:
            lines[a] = f"## {heading} ({n})"
    # --- the changelog, which is the last thing in the file
    if not any(h == "Changelog" for h, _, _ in blocks(lines)):
        lines += ["", "## Changelog"]
    _, a, b = next(x for x in blocks(lines) if x[0] == "Changelog")
    end = max((j for j in range(a, b) if lines[j].strip()), default=a) + 1
    if len(pairs) == 1:
        i_, o_, why = pairs[0]
        entry = [f"- {when} — +{i_} / −{o_}" + (f". {why.strip()}" if why.strip() else "")]
    else:
        entry = [f"- {when} — {title.strip() or f'{len(pairs)} swaps'}:"] + \
                [f"  - +{i_} / −{o_}" + (f". {why.strip()}" if why.strip() else "") for i_, o_, why in pairs]
    lines[end:end] = entry
    return "\n".join(lines) + "\n", []


def with_proxies(text, add, drop):
    """The deck file with its Proxies header line updated (`;` between names); the line goes when it is empty."""
    m = re.search(r"^- \*\*Proxies:\*\*\s*(.*)$", text, re.M)
    names = [n.strip() for n in (m.group(1).split(";") if m else []) if n.strip()]
    names = [n for n in names if key(n) not in {key(d) for d in drop}] + [a for a in add if key(a) not in map(key, names)]
    new = f"- **Proxies:** {'; '.join(names)}" if names else None
    if m:
        return text[:m.start()] + (new if new else "") + text[m.end() + (0 if new else 1):]
    if not new:
        return text
    head, sep, rest = text.partition("\n## ")
    return head.rstrip("\n") + "\n" + new + "\n" + sep + rest


def spec_mentions(deck, name):
    """Where the deck's upgrade spec names a card in running text (not as a swap's in or out): ["core.swaps[1].why", …]."""
    spec_path = ROOT / "comparisons" / f"{deck.slug}-upgrades.json"
    if not spec_path.exists():
        return []
    spec = json.loads(spec_path.read_text())
    if spec.get("shelved"):
        return []
    picked = next((d.get("id") for d in spec.get("directions", []) if d.get("picked")), None)
    found = []
    short = name.split(",")[0].split(" // ")[0]            # the texts say "Tannuk", not "Tannuk, Memorial Ensign"
    want = re.compile(r"(?<!\w)" + re.escape(short if len(short) > 3 else name) + r"(?!\w)")

    def walk(node, path):
        if isinstance(node, dict):
            for k, v in node.items():
                if k not in ("in", "out", "name"):
                    walk(v, f"{path}.{k}" if path else k)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                label = v.get("id") if isinstance(v, dict) and v.get("id") else i
                walk(v, f"{path}[{label}]")
        elif isinstance(node, str) and want.search(node):
            found.append(path)
    walk(spec, "")
    # the directions that weren't picked are history: what they say about the card doesn't describe the deck
    return [p for p in found if not p.startswith("directions[") or p.startswith(f"directions[{picked}]")]


def in_numbers(before, after, cards):
    """One line: what the swaps do to the types, the curve and the colours."""
    from deck_stats import COLOURS, stats
    a, b = stats(before, cards), stats(after, cards)
    parts = [f"{sec}s {a['types'][sec]} → {b['types'][sec]}"
             for sec in SECTIONS + ["Other"] if a["types"][sec] != b["types"][sec]]
    parts.append(f"average mana value {a['average']:.2f} → {b['average']:.2f}")
    def made(c):
        return (f"{b['land_sources'][c]} lands" if a["land_sources"][c] == b["land_sources"][c]
                else f"lands {a['land_sources'][c]} → {b['land_sources'][c]}") + " make it"
    colours = [f"{COLOURS[c]} {a['symbols'][c]} → {b['symbols'][c]} ({made(c)})" for c in "WUBRG"
               if a["symbols"][c] != b["symbols"][c] or a["land_sources"][c] != b["land_sources"][c]]
    parts.append("mana symbols " + (", ".join(colours) if colours else "and the lands for them unchanged"))
    return "  the deck: " + " · ".join(parts).replace("Sorcerys", "Sorceries")


def second_look(pairs, deck, after, cards):
    """Lines about what the swaps do to the rest of the deck (`after`: the deck with the swaps made)."""
    from deck_dependencies import check_cut
    from multipliers import report

    def info(n):
        return cards.get(key(n)) or {}
    need, names = after.needs()
    pool = {names[k]: q for k, q in need.items()}
    log = deck.path.read_text()
    lines = [in_numbers(deck, after, cards)]
    quiet = []
    for name_in, name_out, _ in pairs:
        hits = changelog_mentions(log, name_in)
        if hits:
            day, cut, words = next((h for h in reversed(hits) if h[1]), hits[-1])
            lines.append(f"  +{name_in}: " + ("cut from this deck" if cut else "named in the changelog") + f" on {day}: "
                         f"“{words}” Say what is new since then, and ask before reversing a cut the user chose")
        where = spec_mentions(deck, name_out)
        if where:
            lines.append(f"  −{name_out}: the upgrade spec names it in {', '.join(where)}: reword what is no longer true")
        flags, notes = check_cut(name_out, name_in, pool, info)
        lines += [f"  −{name_out}: {m}" for m in flags] + [f"  −{name_out} (smaller): {m}" for m in notes]
        if not (flags or notes):
            quiet.append(name_out)
        mult = report(name_in, list(pool), info)
        if mult:
            lines += [f"  +{name_in} multiplies {mult[0].split(': ', 1)[-1]}"] + ["  " + ln for ln in mult[1:]]
    if quiet:
        lines.append(f"  −{', −'.join(quiet)}: no card in the deck searches for {'it' if len(quiet) == 1 else 'them'} or names "
                     f"{'its' if len(quiet) == 1 else 'their'} type, and no engine loses its last enabler. The check knows "
                     f"landfall, sacrifice, mill and the like, not every theme: count the deck's own (proliferate, counters) yourself")
    return lines


def record_in_spec(deck, pairs, when, dry_run):
    """Append the swaps to the deck_changes of the deck's upgrade spec. Returns a sentence about what happened."""
    path = ROOT / "comparisons" / f"{deck.slug}-upgrades.json"
    if not path.exists():
        return "No upgrade spec for this deck: the changelog is the record."
    raw = path.read_text()
    spec = json.loads(raw)
    if spec.get("shelved"):
        return (f"{path.relative_to(ROOT)} is shelved, so the swap is in the changelog only. The website shows the "
                "card as new since the precon, without a reason.")
    if Path(spec.get("played_deck") or "").name != deck.path.name:
        return f"{path.relative_to(ROOT)} doesn't name this deck as its played_deck: not recorded there."
    spec.setdefault("deck_changes", []).extend({"date": when, "in": i, "out": o, "why": why} for i, o, why in pairs)
    if not dry_run:
        path.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + ("\n" if raw.endswith("\n") else ""))
    return (f"{'Would record' if dry_run else 'Recorded'} in {path.relative_to(ROOT)} (deck_changes): the why is what the "
            f"website shows for the card. Afterwards: python3 tools/verify_comparison.py {path.relative_to(ROOT)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("deck", help="the deck's name or file")
    ap.add_argument("--in", dest="ins", action="append", default=[], metavar="CARD", help="a card coming in")
    ap.add_argument("--out", dest="outs", action="append", default=[], metavar="CARD", help="the card it replaces")
    ap.add_argument("--why", dest="whys", action="append", default=[], metavar="TEXT", help="the reason, one per swap")
    ap.add_argument("--title", default="", help="a name for the changelog entry when there are several swaps")
    ap.add_argument("--date", default=date.today().isoformat())
    ap.add_argument("--proxy", action="store_true", help="a card coming in that isn't owned is a stand-in: list it under Proxies")
    ap.add_argument("--dry-run", action="store_true", help="check and show the swap; write nothing")
    ap.add_argument("--max-age-days", type=float, default=7)
    args = ap.parse_args()
    if not args.ins or not len(args.ins) == len(args.outs) == len(args.whys):
        sys.exit("give --in, --out and --why once for every swap")

    decks = all_decks()
    deck = find_deck(args.deck, decks)
    if deck is None:
        sys.exit(f"no deck called '{args.deck}' (have: {', '.join(d.title for d in decks)})")
    if deck.path.parent != ROOT / "decks":
        sys.exit(f"{deck.path} is a draft, not a deck in decks/: edit it by hand")
    full = load_index(refresh=False, max_age_days=args.max_age_days)
    cards = full["cards"]
    gaps = fetch_cards(args.ins + args.outs + deck.commanders, cards)
    if gaps:
        sys.exit(f"no card called {', '.join(repr(g) for g in gaps)} on Scryfall: check the spelling")
    on_list = deck.needs()[1]
    pairs = []
    for i, o, why in zip(args.ins, args.outs, args.whys):
        name_out = on_list.get(key(o)) or on_list.get(key(cards[key(o)]["name"])) or o      # as the deck file spells it
        pairs.append((cards[key(i)]["name"], name_out, why))

    # --- 1. may these cards come in?
    problems, proxies = [], []
    identity = set().union(*(cards[key(n)].get("color_identity") or [] for n in deck.leaders or deck.commanders)) \
        if deck.commanders else None
    rows = inventory.load()
    loose = inventory.at(rows).get(inventory.LOOSE, {})
    wanted = {}
    for name_in, _, _ in pairs:
        bad = fits(cards[key(name_in)], identity, deck.format.legality if deck.format else None)
        if bad:
            problems.append(f"{name_in}: {bad}")
        wanted[key(name_in)] = wanted.get(key(name_in), 0) + 1
        if loose.get(key(name_in), 0) < wanted[key(name_in)]:
            if args.proxy:
                proxies.append(name_in)
                continue
            spots = sorted({r["Location"] for r in rows if key(r["Name"]) == key(name_in) and r["Location"] != inventory.LOOSE})
            problems.append(f"{name_in}: no loose copy. " + (
                f"The only cop{'ies are' if len(spots) > 1 else 'y is'} in {', '.join(spots)}, and a card is in one place: "
                f"cut it there first, or get another copy" if spots else
                "It isn't owned: add the purchase with tools/add_cards.py first, or pass --proxy for a stand-in"))
    new_text, more = rewrite(deck.path.read_text(), pairs, cards, args.date, args.title)
    problems += more
    if not problems:
        outs = [o for _, o, _ in pairs]
        new_text = with_proxies(new_text, proxies, [o for o in outs if key(o) in deck.proxies])
        with tempfile.TemporaryDirectory() as tmp:               # the deck as it would be, against its format's rules
            trial = Path(tmp) / deck.path.name
            trial.write_text(new_text)
            after = load_deck(trial)
            problems += check_deck(after, cards)
    if problems:
        print("\n".join(f"error: {p}" for p in problems), file=sys.stderr)
        sys.exit("nothing changed")

    boxes, _ = storage.load()
    take = {}
    for name_in, _, _ in pairs:
        row = next((r for r in rows if key(r["Name"]) == key(name_in) and r["Location"] == inventory.LOOSE), None)
        take[name_in] = storage.where(row, boxes, full) if row else "a proxy: nothing to take"

    verb = "Would swap" if args.dry_run else "Swapped"
    print(f"{verb} in {deck.title} ({deck.path.relative_to(ROOT)}):")
    for name_in, name_out, why in pairs:
        print(f"  +{name_in} / −{name_out}" + (f"  ({why})" if why else ""))
    print(record_in_spec(deck, pairs, args.date, args.dry_run))
    print("\nA second look (for you to judge; it doesn't block the swap):")
    print("\n".join(second_look(pairs, deck, after, cards)))
    if args.dry_run:
        print("\nOn the table it would be:")
        for name_in, name_out, _ in pairs:
            row = next((r for r in rows if key(r["Name"]) == key(name_out) and r["Location"] == deck.title), None)
            print(f"  take {name_in} from {take[name_in]}")
            print(f"  file {name_out} behind {storage.where({**row, 'Location': inventory.LOOSE}, boxes, full)}" if row else
                  f"  {name_out} is a proxy: nothing to file")
        print("\nDry run: nothing written.")
        return

    deck.path.write_text(new_text)
    try:
        deck.path.write_text(tokens.with_section(deck.path.read_text(), tokens.section(
            tokens.deck_tokens(deck.path), tokens.has_precon(deck.path))))
    except (urllib.error.URLError, TimeoutError) as e:
        print(f"warning: Tokens section not refreshed ({e}); run python3 tools/tokens.py", file=sys.stderr)
    decks = all_decks()
    inventory.settle(rows, decks)
    rows = inventory.save(rows, decks)
    print("\nOn the table:")
    for name_in, name_out, _ in pairs:
        row = next((r for r in rows if key(r["Name"]) == key(name_out) and r["Location"] == inventory.LOOSE), None)
        print(f"  take {name_in} from {take[name_in]}")
        print(f"  file {name_out} behind {storage.where(row, boxes, full)}" if row else
              f"  {name_out} was a proxy: nothing to file")
    changers = [n for i_, o_, _ in pairs for n in (i_, o_) if (cards.get(key(n)) or {}).get("game_changer")]
    if changers and deck.format and deck.format.brackets:
        print(f"\n{', '.join(changers)}: a Game Changer moved. Run python3 tools/brackets.py {deck.path.relative_to(ROOT)} "
              f"and correct the deck's Game Changers and Bracket lines.")
    print()
    sys.exit(subprocess.run([sys.executable, str(ROOT / "tools" / "check_inventory.py")]).returncode)


if __name__ == "__main__":
    main()
