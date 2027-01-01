#!/usr/bin/env python3
"""Write each deck's "## Tokens" section: the new tokens its swaps need.

Usage:
    python3 tools/tokens.py              # rewrite the section in every decks/*.md
    python3 tools/tokens.py --check      # change nothing; exit 1 if a section is out of date
    python3 tools/tokens.py --refresh    # ask Scryfall again instead of using the cache

A precon ships with the tokens its own cards make. This lists what the deck as
played makes on top of that: every token a card in decks/<deck>.md creates that
no card in decks/precon/<deck>.md creates. Two tokens are the same when name,
types, power/toughness, colours and rules text match (a 3/3 Beast and a 4/4
Beast are different tokens). Marker cards that aren't tokens (the city's
blessing, the monarch) are listed last and labelled.

The section sits between the card list and the changelog, one "- " line per
token: "- <name>, <what it is> — <card>; <card>". Lines never start with a
number, so the section is not read as part of the decklist. Run this after
any deck change, like tools/sync_inventory.py.

Tokens come from Scryfall's related-card data (`all_parts`): one
/cards/collection call per 75 card names, one more for the tokens themselves,
cached in .cache/tokens.json.
"""

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from build_comparison import key, parse_deck  # noqa: E402

CACHE = ROOT / ".cache" / "tokens.json"
COLLECTION = "https://api.scryfall.com/cards/collection"
UA = {"User-Agent": "mtg-deck-building/1.0", "Accept": "application/json",
      "Content-Type": "application/json"}
COLOURS = {"W": "white", "U": "blue", "B": "black", "R": "red", "G": "green"}
COPY = {"name": "Copy", "type_line": "Token", "power": None, "toughness": None, "colors": [],
        "oracle_text": ""}
INTRO = "New tokens the swaps need, on top of the ones that came with the precon:"
NONE = "No new tokens: every token this deck makes came with the precon."
INTRO_ALL = "Tokens this deck makes:"       # a deck that didn't start as a precon came with none
NONE_ALL = "This deck makes no tokens."


def _collection(identifiers):
    """Scryfall cards for a list of identifiers; names it doesn't know are skipped."""
    out = []
    for i in range(0, len(identifiers), 75):
        body = json.dumps({"identifiers": identifiers[i:i + 75]}).encode()
        with urllib.request.urlopen(urllib.request.Request(COLLECTION, data=body, headers=UA),
                                    timeout=90) as r:
            out += json.load(r)["data"]
        time.sleep(0.15)
    return out


def _text(card):
    return card.get("oracle_text") or "\n".join(f.get("oracle_text", "") for f in card.get("card_faces") or [])


def load_tokens(names, refresh=False):
    """{card key: [token, ...]} for `names`, from the cache or Scryfall.
    A token is {name, type_line, power, toughness, colors, oracle_text}."""
    cache = {} if refresh or not CACHE.exists() else json.loads(CACHE.read_text())
    todo = sorted({n for n in names if key(n) not in cache})
    if not todo:
        return cache
    # "Find // Finality" is looked up by its front face
    found = _collection([{"name": n.split(" // ")[0]} for n in todo])
    by_name = {}
    for c in found:
        by_name[key(c["name"])] = c
        for f in c.get("card_faces") or []:
            by_name.setdefault(key(f.get("name", "")), c)
    want = {}                                   # token id -> None, filled below
    for c in found:
        for p in c.get("all_parts") or []:
            if p["id"] != c["id"] and (p["component"] == "token" or p["type_line"].split()[0] in ("Card", "Emblem", "Dungeon")):
                want[p["id"]] = None
    for t in _collection([{"id": i} for i in sorted(want)]):
        front = (t.get("card_faces") or [t])[0]
        want[t["id"]] = {"name": front.get("name") or t["name"],
                         "type_line": front.get("type_line") or t["type_line"],
                         "power": front.get("power"), "toughness": front.get("toughness"),
                         "colors": front.get("colors") or t.get("colors") or [],
                         "oracle_text": (front.get("oracle_text") or "").strip()}
    for n in todo:
        c = by_name.get(key(n.split(" // ")[0]))
        if not c:
            print(f"warning: {n} not found on Scryfall; its tokens are not listed", file=sys.stderr)
            continue
        toks = [want[p["id"]] for p in c.get("all_parts") or [] if want.get(p["id"])]
        # a copy needs a token too, and not every printing links one
        if re.search(r"tokens? that('s| are) (a )?cop(y|ies)", _text(c)) and not any(t["name"] == "Copy" for t in toks):
            toks.append(COPY)
        cache[key(n)] = toks
    CACHE.parent.mkdir(exist_ok=True)
    CACHE.write_text(json.dumps(cache))
    return cache


def is_marker(tok):
    return not tok["type_line"].startswith("Token")


def signature(tok):
    """What makes two tokens the same card on the table."""
    if tok["name"] == "Copy":
        return ("Copy",)
    text = re.sub(r"\([^)]*\)", "", tok["oracle_text"].lower())
    text = re.sub(r"this (artifact|creature|land|enchantment|permanent)", "this token", text)
    return (tok["name"], tok["type_line"], tok["power"], tok["toughness"],
            "".join(sorted(tok["colors"])), " ".join(text.split()))


def describe(tok):
    """"4/4 green creature", "Planet land", "artifact": the token without its name."""
    if is_marker(tok):
        return "marker card, not a token"
    if tok["name"] == "Copy":
        return "a copy of another permanent"
    types, _, subs = tok["type_line"].removeprefix("Token").partition("—")
    types, subs = types.split(), subs.strip()
    words = []
    if tok["power"] is not None:
        words.append(f"{tok['power']}/{tok['toughness']}")
    if tok["colors"]:
        words.append(" and ".join(COLOURS[c] for c in "WUBRG" if c in tok["colors"]))
    elif "Creature" in types:
        words.append("colourless")
    if subs and subs != tok["name"]:
        words.append(subs)
    words += [t.lower() for t in types]
    out = " ".join(words)
    # predefined tokens (Treasure, Food, Clue) are known by name; the rest carry their text
    text = " ".join(re.sub(r"\([^)]*\)", "", tok["oracle_text"]).split())
    if text and not (subs == tok["name"] and "Creature" not in types):
        out += f': "{text}"'
    return out


def deck_tokens(deck_path, refresh=False):
    """[(token, [cards that make it])] for tokens the deck makes and its precon didn't."""
    def names(path):
        commanders, cards = parse_deck(path)
        return list(dict.fromkeys(commanders + [n for _, n in cards]))

    precon = ROOT / "decks" / "precon" / deck_path.name
    cur, pre = names(deck_path), names(precon) if precon.exists() else []
    toks = load_tokens(cur + pre, refresh)
    had = {signature(t) for n in pre for t in toks.get(key(n), [])}
    new = {}
    for n in cur:
        for t in toks.get(key(n), []):
            if signature(t) not in had:
                new.setdefault(signature(t), (t, []))[1].append(n)
    return sorted(new.values(), key=lambda x: (is_marker(x[0]), x[0]["name"], str(x[0]["power"])))


def has_precon(deck_path):
    return (ROOT / "decks" / "precon" / Path(deck_path).name).exists()


def section(tokens, precon=True):
    """The Tokens section. `precon` False: the deck has no stock list, so every token is listed."""
    lines = ["## Tokens"]
    if not tokens:
        return "\n".join(lines + [NONE if precon else NONE_ALL])
    lines.append(INTRO if precon else INTRO_ALL)
    lines += [f"- {t['name']}, {describe(t)} — {'; '.join(makers)}" for t, makers in tokens]
    return "\n".join(lines)


def parse_section(text):
    """[(name, description, [cards])] from a deck file's Tokens section (for the site)."""
    m = re.search(r"^## Tokens[^\n]*\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    out = []
    for line in (m.group(1) if m else "").splitlines():
        b = re.match(r"- (.+? Emblem|.+?), (.+) — (.+)$", line)      # an emblem's name has the card's comma in it
        if b:
            out.append((b.group(1), b.group(2), b.group(3).split("; ")))
    return out


def with_section(text, sec):
    """`text` with its Tokens section replaced, or added before the changelog."""
    if re.search(r"^## Tokens", text, re.M):
        return re.sub(r"^## Tokens[^\n]*\n.*?(?=^## |\Z)", lambda _: sec + "\n\n", text, flags=re.S | re.M)
    if "\n## Changelog" in text:
        return text.replace("\n## Changelog", f"\n{sec}\n\n## Changelog", 1)
    return text.rstrip("\n") + f"\n\n{sec}\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("decks", nargs="*", type=Path, help="deck files (default: decks/*.md)")
    ap.add_argument("--check", action="store_true", help="report only; exit 1 if a section is out of date")
    ap.add_argument("--refresh", action="store_true", help="ignore .cache/tokens.json")
    args = ap.parse_args()

    stale = 0
    for path in args.decks or sorted((ROOT / "decks").glob("*.md")):
        path = path.resolve()
        try:
            tokens = deck_tokens(path, args.refresh)
        except (urllib.error.URLError, TimeoutError) as e:
            sys.exit(f"scryfall unavailable ({e}); nothing written")
        old = path.read_text()
        new = with_section(old, section(tokens, has_precon(path)))
        state = "up to date" if new == old else "out of date" if args.check else "updated"
        stale += new != old
        if new != old and not args.check:
            path.write_text(new)
        print(f"{path.relative_to(ROOT)}: Tokens section {state}, "
              + (f"{len(tokens)} token(s) the precon didn't come with" if has_precon(path) else f"{len(tokens)} token(s)"))
        for t, makers in tokens:
            print(f"  {t['name']}, {describe(t)} — {'; '.join(makers)}")
    if args.check and stale:
        sys.exit(1)


if __name__ == "__main__":
    main()
