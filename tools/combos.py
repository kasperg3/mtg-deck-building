#!/usr/bin/env python3
"""Combos in a deck, from Commander Spellbook (https://commanderspellbook.com).

Usage:
    python3 tools/combos.py decks/<deck>.md [--offline]

Bracket 3 allows no two-card combos since the 2026-12-14 update (the old
"before turn six" exception is gone), so the verifier needs to know which
combos a list contains. find() asks Spellbook's find-my-combos endpoint for
the combos fully in the deck and returns them with a piece count: named
cards plus generic requirements ("a sacrifice outlet"), so two named cards
that also need a third card of some kind count as three pieces.

Results are cached in .cache/combos.json by the deck's card list for a week,
so repeat runs work offline. Spellbook only knows combos someone has
submitted: an empty result is not proof, so still read the cards.
"""

import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache" / "combos.json"
URL = "https://backend.commanderspellbook.com/find-my-combos"
HEADERS = {"User-Agent": "mtg-deck-building/1.0", "Accept": "application/json",
           "Content-Type": "application/json"}
MAX_AGE = 7 * 86400


def _simplify(v):
    return {
        "id": v["id"],
        "cards": [u["card"]["name"] for u in v["uses"]],
        "requires": [r["template"]["name"] for r in v.get("requires") or []],
        "pieces": sum(u.get("quantity", 1) for u in v["uses"])
        + sum(r.get("quantity", 1) for r in v.get("requires") or []),
        "produces": [p["feature"]["name"] for p in v.get("produces") or []],
        "url": f"https://commanderspellbook.com/combo/{v['id']}/",
    }


def find(commanders, cards, offline=False):
    """Combos fully contained in the deck, or None when Spellbook can't be reached and
    nothing is cached. `cards` is [(qty, name)] or [name]."""
    main = {}
    for c in cards:
        q, n = c if isinstance(c, tuple) else (1, c)
        main[n] = main.get(n, 0) + q
    body = {"commanders": [{"card": c, "quantity": 1} for c in sorted(commanders)],
            "main": [{"card": n, "quantity": q} for n, q in sorted(main.items())]}
    raw = json.dumps(body, sort_keys=True).encode()
    k = hashlib.sha1(raw).hexdigest()
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    hit = cache.get(k)
    if hit and (offline or time.time() - hit["fetched"] < MAX_AGE):
        return hit["combos"]
    if offline:
        return None
    try:
        with urllib.request.urlopen(urllib.request.Request(URL, data=raw, headers=HEADERS), timeout=60) as r:
            data = json.load(r)
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError) as e:
        print(f"warning: Commander Spellbook unavailable ({e}); "
              + ("using a cached result older than a week" if hit else "combos not checked"), file=sys.stderr)
        return hit["combos"] if hit else None
    combos = [_simplify(v) for v in (data.get("results") or {}).get("included") or []]
    combos.sort(key=lambda c: (c["pieces"], c["cards"]))
    cache[k] = {"fetched": time.time(), "combos": combos}
    CACHE.parent.mkdir(exist_ok=True)
    CACHE.write_text(json.dumps(cache))
    return combos


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from build_comparison import parse_deck  # noqa: E402
    args = [a for a in sys.argv[1:] if a != "--offline"]
    if not args:
        sys.exit(__doc__)
    for path in args:
        commanders, cards = parse_deck(path)
        combos = find(commanders, cards, offline="--offline" in sys.argv)
        if combos is None:
            print(f"{path}: combos not checked (Spellbook unreachable, nothing cached)")
            continue
        print(f"{path}: {len(combos)} combo(s) on Commander Spellbook")
        for c in combos:
            req = f" + {', '.join(c['requires'])}" if c["requires"] else ""
            print(f"  {c['pieces']} pieces: {' + '.join(c['cards'])}{req} -> {', '.join(c['produces'][:3])}  {c['url']}")


if __name__ == "__main__":
    main()
