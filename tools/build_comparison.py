#!/usr/bin/env python3
"""Build a deck-upgrade comparison page from a spec JSON file.

Usage:
    python3 tools/build_comparison.py comparisons/<name>.json [--refresh] [--max-age-days 7]
    python3 tools/build_comparison.py --refresh        # only (re)download the Scryfall data

Reads the spec, loads the deck list it points at, looks up every card in a
local index built from Scryfall's `default_cards` bulk file (images, mana
value, type, cheapest paper price in USD and EUR), computes the mana curve
for the stock deck and each upgrade direction, and writes
comparisons/<name>.html next to the spec.

Only the standard library is used. The bulk file (~80 MB gzipped) is
streamed once and reduced to .cache/card-index.json; it is re-downloaded
when the index is older than --max-age-days, or with --refresh. Prices are
therefore up to a week old, which is fine for deck planning.
"""

import argparse
import gzip
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import brackets  # noqa: E402
from decks import LEGALITIES, is_basic_name, key, load_deck  # noqa: E402,F401

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "tools" / "comparison_template.html"
INDEX_FILE = ROOT / ".cache" / "card-index.json"
BULK_META = "https://api.scryfall.com/bulk-data/default_cards"
CARD_COLLECTION = "https://api.scryfall.com/cards/collection"
HEADERS = {"User-Agent": "mtg-deck-building/0.1", "Accept": "application/json"}
CURVE_BUCKETS = ["0", "1", "2", "3", "4", "5", "6", "7+"]
SKIP_LAYOUTS = {"token", "double_faced_token", "art_series", "emblem", "vanguard", "scheme", "planar"}
TOKEN_LAYOUTS = {"token", "double_faced_token", "emblem"}
GOOD_SET_TYPES = {"core", "expansion", "commander", "masters", "draft_innovation", "starter"}


# ---------------------------------------------------------------- card index

INDEX_SCHEMA = 5      # 2: colour identity and format legalities (tools/decks.py). 3: every printing (tools/printings.py)
#                       5: rules text and the mana a card makes (tools/pool.py, tools/deck_stats.py)
IMAGE_HOST = "https://cards.scryfall.io"


def print_entry(card):
    """One printing, compact: what tools/printings.py needs to find the copy I own and show its picture."""
    faces = card.get("card_faces") or []
    p = card.get("prices") or {}
    eur = [float(p[f]) for f in ("eur", "eur_foil") if p.get(f)]
    traits = [t for t, on in (("promo", card.get("promo")), ("full art", card.get("full_art")),
                              ("textless", card.get("textless")),
                              ("borderless", card.get("border_color") == "borderless")) if on]
    traits += [e for e in card.get("frame_effects") or [] if e in ("showcase", "extendedart", "etched", "inverted")]
    if card.get("frame") in ("1993", "1997") and card.get("released_at", "") > "2010":
        traits.append("retro frame")
    return {"set": card.get("set", "").upper(), "n": card.get("collector_number", ""), "id": card.get("id", ""),
            "back": int("image_uris" not in card and len([f for f in faces if "image_uris" in f]) > 1),
            "img": int("image_uris" in card or any("image_uris" in f for f in faces)),
            "eur": min(eur) if eur else None, "set_name": card.get("set_name", ""),
            "released": card.get("released_at", ""), "traits": traits,
            "paper": int("paper" in card.get("games", [])),
            "finishes": card.get("finishes") or [], "promo_types": card.get("promo_types") or [],
            "uri": card.get("scryfall_uri", "").split("?")[0]}


def rules(card):
    """What a card says and makes: its rules text (both faces, " // " between them), power/toughness or
    loyalty, and the colours of mana it can produce."""
    faces = card.get("card_faces") or []
    text = card.get("oracle_text") or " // ".join(f.get("oracle_text", "") for f in faces)
    first = card if "power" in card or "loyalty" in card else (faces[0] if faces else {})
    stats = f"{first['power']}/{first['toughness']}" if "power" in first else first.get("loyalty") or ""
    return {"oracle_text": text, "stats": stats, "produced_mana": card.get("produced_mana") or []}


def legalities(card):
    """A Scryfall card's status in the formats tools/decks.py knows, e.g. {"oathbreaker": "banned"}."""
    return {f: (card.get("legalities") or {}).get(f) for f in LEGALITIES if (card.get("legalities") or {}).get(f)}


def image_score(card):
    """Prefer a normal, recent, high-res printing for the picture."""
    return (card.get("set_type") in GOOD_SET_TYPES, not card.get("promo", False),
            card.get("highres_image", False), card.get("released_at", ""))


def build_index():
    """Stream Scryfall's default_cards bulk file into a compact name -> card index."""
    with urllib.request.urlopen(urllib.request.Request(BULK_META, headers=HEADERS), timeout=30) as r:
        meta = json.load(r)
    url = meta.get("jsonl_download_uri") or meta["download_uri"]
    print(f"downloading Scryfall bulk data ({meta.get('updated_at', '?')}) …", file=sys.stderr)
    index, best, real, tokens = {}, {}, set(), {}
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=300) as r:
        stream = gzip.GzipFile(fileobj=r) if url.endswith(".gz") else r
        for raw in stream:
            line = raw.strip().rstrip(b",")
            if not line.startswith(b"{"):
                continue
            card = json.loads(line)
            if card.get("layout") in TOKEN_LAYOUTS and card.get("lang", "en") == "en":
                # tokens are not cards a deck lists, but the inventory holds some: keep their printings
                for nm in {card["name"], *card["name"].split(" // ")}:
                    tokens.setdefault(key(nm), {"name": card["name"], "type_line": card.get("type_line", ""),
                                                "prints": []})["prints"].append(print_entry(card))
            if card.get("layout") in SKIP_LAYOUTS or card.get("lang", "en") != "en":
                continue
            k = key(card["name"])
            entry = index.get(k)
            # The card's own facts come from a printing that is a playable card: a name can also be on
            # a substitute or art card ("Card" type line, legal nowhere), which the bulk file may list first.
            playable = any(v != "not_legal" for v in (card.get("legalities") or {}).values())
            if entry is None or (playable and k not in real):
                faces = card.get("card_faces") or []
                entry = index[k] = {
                    **(entry or {"usd": None, "eur": None, "usd_set": None, "eur_set": None}),
                    "name": card["name"],
                    "cmc": card.get("cmc", 0),
                    "type_line": card.get("type_line") or (faces[0].get("type_line", "") if faces else ""),
                    "mana_cost": card.get("mana_cost") or (faces[0].get("mana_cost", "") if faces else ""),
                    "game_changer": card.get("game_changer", False),
                    "color_identity": card.get("color_identity") or [],
                    "legalities": legalities(card),
                    **rules(card),
                }
                if playable:
                    real.add(k)
            entry.setdefault("prints", []).append(print_entry(card))
            # Picture and Scryfall link from the best-looking printing
            score = image_score(card)
            if k not in best or score > best[k]:
                faces = card.get("card_faces") or []
                imgs = [card["image_uris"]] if "image_uris" in card else \
                    [f["image_uris"] for f in faces if "image_uris" in f]
                if imgs:
                    best[k] = score
                    entry["images"] = [{"normal": i.get("normal"), "large": i.get("large"), "art_crop": i.get("art_crop")} for i in imgs]
                    entry["scryfall_uri"] = card.get("scryfall_uri", "").split("?")[0]
            # Cheapest paper price in each currency, across all printings and finishes
            if "paper" in card.get("games", []):
                p = card.get("prices") or {}
                for cur, fields in (("usd", ("usd", "usd_foil", "usd_etched")), ("eur", ("eur", "eur_foil"))):
                    vals = [float(p[f]) for f in fields if p.get(f)]
                    if vals and (entry[cur] is None or min(vals) < entry[cur]):
                        entry[cur] = min(vals)
                        entry[cur + "_set"] = card.get("set_name")
    # Face-name aliases ("Find" -> "Find // Finality")
    for k, entry in list(index.items()):
        if " // " in entry["name"]:
            for face in entry["name"].split(" // "):
                index.setdefault(key(face), entry)
    INDEX_FILE.parent.mkdir(parents=True, exist_ok=True)
    INDEX_FILE.write_text(json.dumps({"schema": INDEX_SCHEMA, "bulk_updated": meta.get("updated_at"), "cards": index,
                                      "tokens": tokens}))
    print(f"indexed {len(index)} cards -> {INDEX_FILE.relative_to(ROOT)}", file=sys.stderr)


def load_index(refresh, max_age_days):
    """The cached index, with Game Changer flags and categories from tools/brackets.py
    (Scryfall's own flag is kept as `scryfall_game_changer`)."""
    stale = not INDEX_FILE.exists() or time.time() - INDEX_FILE.stat().st_mtime > max_age_days * 86400
    if not (refresh or stale) and json.loads(INDEX_FILE.read_text()).get("schema") != INDEX_SCHEMA:
        stale = True        # written before the index carried what the tools now read from it
    if refresh or stale:
        build_index()
    index = json.loads(INDEX_FILE.read_text())
    brackets.overlay(index["cards"])
    return index


def api_entry(card):
    """Turn one Scryfall API card into the same shape as a bulk-index entry."""
    faces = card.get("card_faces") or []
    imgs = [card["image_uris"]] if "image_uris" in card else \
        [f["image_uris"] for f in faces if "image_uris" in f]
    prices = card.get("prices") or {}

    def cheapest(fields):
        vals = [float(prices[f]) for f in fields if prices.get(f)]
        return min(vals) if vals else None

    usd, eur = cheapest(("usd", "usd_foil", "usd_etched")), cheapest(("eur", "eur_foil"))
    return {
        "name": card["name"],
        "cmc": card.get("cmc", 0),
        "type_line": card.get("type_line") or (faces[0].get("type_line", "") if faces else ""),
        "mana_cost": card.get("mana_cost") or (faces[0].get("mana_cost", "") if faces else ""),
        "game_changer": bool(card.get("game_changer", False)),
        "color_identity": card.get("color_identity") or [],
        "legalities": legalities(card),
        **rules(card),
        "usd": usd, "eur": eur,
        "usd_set": card.get("set_name") if usd is not None else None,
        "eur_set": card.get("set_name") if eur is not None else None,
        "images": [{"normal": i.get("normal"), "large": i.get("large"),
                    "art_crop": i.get("art_crop")} for i in imgs] or None,
        "scryfall_uri": (card.get("scryfall_uri") or "").split("?")[0],
        # one printing only: the bulk index, which has them all, doesn't know this card yet
        "prints": [print_entry(card)], "partial": True,
    }


def fetch_cards(names, cards):
    """Look up cards the cached bulk index does not know, and add them to `cards`.

    The weekly CI cache can be days behind Scryfall, which used to mean a card
    spoiled since the last bulk refresh rendered as an empty slot. Ask the API
    for just those names instead. Returns the names still missing afterwards.
    """
    want = [n for n in dict.fromkeys(names) if key(n) not in cards]
    if not want:
        return []
    for i in range(0, len(want), 75):
        batch = want[i:i + 75]
        body = json.dumps({"identifiers": [{"name": n} for n in batch]}).encode()
        req = urllib.request.Request(CARD_COLLECTION, data=body, headers={**HEADERS,
                                                                        "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                data = json.load(r)
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as e:
            print(f"warning: Scryfall card lookup failed ({e}); "
                  f"{len(want)} card(s) missing from the index stay blank", file=sys.stderr)
            break
        for card in data.get("data", []):
            entry = api_entry(card)
            brackets.overlay({key(card["name"]): entry})
            cards[key(card["name"])] = entry
            for face in card.get("card_faces") or []:
                cards.setdefault(key(face.get("name", "")), entry)
        got = len(want) - len(data.get("not_found", []))
        if got:
            print(f"fetched {got} card(s) missing from the bulk index via the Scryfall API "
                  f"(cache is behind)", file=sys.stderr)
    return [n for n in want if key(n) not in cards]


# ---------------------------------------------------------------- deck

def parse_deck(path):
    """Return (command_zone_names, [(qty, name)]) from a decks/*.md file.

    The first list is the command zone whatever the format calls it: the
    commander, or an Oathbreaker and its Signature Spell. tools/decks.py has
    the full picture (format, sections, sideboard).
    """
    deck = load_deck(path)
    return deck.commanders, deck.main


def curve(cards, cards_by_name):
    """Mana curve of nonland cards plus average mana value."""
    buckets = dict.fromkeys(CURVE_BUCKETS, 0)
    total = count = 0
    for qty, name in cards:
        info = cards_by_name.get(key(name))
        if not info or "Land" in info["type_line"].split("//")[0]:
            continue
        cmc = int(info["cmc"])
        buckets["7+" if cmc >= 7 else str(cmc)] += qty
        total += cmc * qty
        count += qty
    return {"buckets": buckets, "average": round(total / count, 2) if count else 0,
            "nonland": count}


def apply_swaps(cards, swaps):
    result = {key(n): [q, n] for q, n in cards}
    problems = []
    for s in swaps:
        out_k = key(s["out"])
        if out_k not in result:
            problems.append(f"'{s['out']}' is not in the deck")
        else:
            result[out_k][0] -= 1
            if result[out_k][0] <= 0:
                del result[out_k]
        if key(s["in"]) in result and not is_basic_name(s["in"]):  # extra basics are allowed
            problems.append(f"'{s['in']}' is already in the deck")
        result.setdefault(key(s["in"]), [0, s["in"]])[0] += 1
    return [(q, n) for q, n in result.values()], problems


# ---------------------------------------------------------------- build

def total(names, cards, cur):
    return round(sum((cards.get(key(n)) or {}).get(cur) or 0 for n in names), 2)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", nargs="?", help="comparison spec JSON (omit with --refresh to only update Scryfall data)")
    ap.add_argument("--refresh", action="store_true", help="re-download Scryfall bulk data now")
    ap.add_argument("--max-age-days", type=float, default=7, help="re-download bulk data older than this")
    ap.add_argument("-o", "--output", help="output HTML (default: spec path with .html)")
    ap.add_argument("--after", metavar="DIRECTION_ID",
                    help="print the deck list after that direction's swaps (core included) instead of building; "
                         "paste it into mcp__mtg-search__get_deck for a legality check")
    args = ap.parse_args()
    if not args.spec:
        if not args.refresh:
            ap.error("give a spec file, or --refresh to only download Scryfall data")
        build_index()
        return

    spec_path = Path(args.spec)
    spec = json.loads(spec_path.read_text())
    if spec.get("shelved"):
        # the upgrade was taken out of the deck again: the later changes and the bracket 3 package were
        # written against a list that isn't built, so only the directions (against the stock list) are shown
        spec = {k: v for k, v in spec.items() if k not in ("played_deck", "deck_changes", "bracket3")}
    commanders, stock = parse_deck(ROOT / spec["deck"])

    if args.after:
        d = next((x for x in spec["directions"] if x["id"] == args.after), None)
        if d is None:
            sys.exit(f"no direction '{args.after}' (have: {', '.join(x['id'] for x in spec['directions'])})")
        deck_after, probs = apply_swaps(stock, (spec.get("core") or {"swaps": []})["swaps"] + d["swaps"])
        for p in probs:
            print(f"warning: {p}", file=sys.stderr)
        print("Commander\n" + "".join(f"1 {c}\n" for c in commanders) + "\nDeck\n"
              + "".join(f"{q} {n}\n" for q, n in sorted(deck_after, key=lambda x: x[1])), end="")
        return

    core = spec.get("core") or {"swaps": []}
    swap_names = [n for s in core["swaps"] for n in (s["in"], s["out"])]
    for d in spec["directions"]:
        swap_names += [n for s in d["swaps"] for n in (s["in"], s["out"])]
    b3 = spec.get("bracket3")
    b3_swaps = (b3 or {}).get("swaps", []) + (b3 or {}).get("premium", [])
    swap_names += [n for s in b3_swaps + spec.get("deck_changes", []) for n in (s["in"], s["out"])]
    played = parse_deck(ROOT / spec["played_deck"])[1] if spec.get("played_deck") else stock

    index = load_index(args.refresh, args.max_age_days)
    cards = index["cards"]
    fetch_cards(commanders + [n for _, n in stock + played] + swap_names, cards)
    problems = [f"card not found on Scryfall: {n}" for n in
                dict.fromkeys(commanders + [n for _, n in stock + played] + swap_names) if key(n) not in cards]

    directions = []
    for d in spec["directions"]:
        all_swaps = core["swaps"] + d["swaps"]
        deck_after, probs = apply_swaps(stock, all_swaps)
        problems += [f"{d['name']}: {p}" for p in probs]
        ins = [s["in"] for s in all_swaps]
        outs = [s["out"] for s in all_swaps]
        directions.append({
            **d,
            "curve": curve(deck_after, cards),
            "cost_usd": total(ins, cards, "usd"), "cost_eur": total(ins, cards, "eur"),
            "out_value_usd": total(outs, cards, "usd"), "out_value_eur": total(outs, cards, "eur"),
            "game_changers": [n for n in ins if (cards.get(key(n)) or {}).get("game_changer")],
        })
    if core["swaps"]:
        core_ins = [s["in"] for s in core["swaps"]]
        core = {**core, "cost_usd": total(core_ins, cards, "usd"), "cost_eur": total(core_ins, cards, "eur")}

    for cur, sym in (("usd", "$"), ("eur", "€")):
        budget = spec.get(f"budget_{cur}")
        if budget is not None:
            problems += [f"{d['name']}: cards in cost {sym}{d['cost_' + cur]:.2f}, over the {sym}{budget} budget"
                         for d in directions if d["cost_" + cur] > budget]

    # Bracket 3 package: swaps against the deck as played, shown at the bottom of the page
    if b3:
        def is_gc(n):
            return bool((cards.get(key(n)) or {}).get("game_changer"))

        def cost(swaps, cur):
            return total([s["in"] for s in swaps if not s.get("owned")], cards, cur)

        # The package is checked against the deck as it was when it was applied or declined:
        # undo the deck_changes made after that date, newest first.
        since = b3.get("applied") or b3.get("declined")
        later = [c for c in spec.get("deck_changes", []) if since and c["date"] > since and not c.get("pending")]
        base, probs_later = apply_swaps(played, [{"in": c["out"], "out": c["in"]} for c in reversed(later)])
        problems += [f"{b3['name']} (undoing later changes): {p}" for p in probs_later]
        if b3.get("applied"):   # the package is in the deck: undo it to get the deck before
            before, probs_undo = apply_swaps(base, [{"in": s["out"], "out": s["in"]} for s in b3["swaps"]])
            problems += [f"{b3['name']} (applied): {p}" for p in probs_undo]
        else:
            before = base
        after, probs = apply_swaps(before, b3["swaps"])
        every, probs_all = apply_swaps(before, b3_swaps)
        problems += [f"{b3['name']}: {p}" for p in dict.fromkeys(probs + probs_all)]
        gc_now = [n for _, n in before if is_gc(n)]
        b3_a = brackets.assess(commanders + [n for _, n in every],
                               scryfall_flag=lambda n: (cards.get(key(n)) or {}).get("scryfall_game_changer"))
        b3 = {**b3,
              "rule": brackets.rule(3), "rule_updated": brackets.UPDATED,
              "gc_fast": b3_a["fast_mana"],
              "cost_usd": cost(b3["swaps"], "usd"), "cost_eur": cost(b3["swaps"], "eur"),
              "premium_cost_usd": cost(b3.get("premium", []), "usd"),
              "premium_cost_eur": cost(b3.get("premium", []), "eur"),
              "gc_now": gc_now,
              "gc_core": [s["in"] for s in b3["swaps"] if is_gc(s["in"])],
              "gc_premium": [s["in"] for s in b3.get("premium", []) if is_gc(s["in"])],
              "gc_out": [s["out"] for s in b3_swaps if is_gc(s["out"])],
              "avg_now": curve(before, cards)["average"], "avg_after": curve(after, cards)["average"]}
        problems += [f"{b3['name']} with every option: {p}" for p in brackets.problems(b3_a, 3)]
        if b3.get("budget_eur") is not None and b3["cost_eur"] > b3["budget_eur"]:
            problems.append(f"{b3['name']}: cards in cost €{b3['cost_eur']:.2f}, over the €{b3['budget_eur']} budget")

    for p in dict.fromkeys(problems):
        print(f"warning: {p}", file=sys.stderr)

    used = set(map(key, swap_names + commanders))
    page_cards = {k: v for k, v in cards.items() if k in used}
    payload = {
        **spec,
        "core": core,
        "directions": directions,
        "bracket3": b3,
        "commanders": commanders,
        "stock_curve": curve(stock, cards),
        "cards": page_cards,
        "prices": {k: {f: v.get(f) for f in ("usd", "eur", "usd_set", "eur_set")} for k, v in page_cards.items()},
        "generated": spec.get("date") or (index.get("bulk_updated") or "")[:10],
        "prices_as_of": (index.get("bulk_updated") or "")[:10],
        "curve_buckets": CURVE_BUCKETS,
    }
    html = TEMPLATE.read_text().replace(
        "__COMPARISON_DATA__", json.dumps(payload).replace("</", "<\\/"))
    out = Path(args.output) if args.output else spec_path.with_suffix(".html")
    out.write_text(html)
    print(f"wrote {out}")
    for d in directions:
        gc = f" · Game Changers in: {', '.join(d['game_changers'])}" if d["game_changers"] else ""
        print(f"  {d['name']}: avg MV {d['curve']['average']} · "
              f"cards in ${d['cost_usd']:.2f} / €{d['cost_eur']:.2f}{gc}")
    if b3:
        print(f"  {b3['name']}: avg MV {b3['avg_after']} · cards in ${b3['cost_usd']:.2f} / €{b3['cost_eur']:.2f} · "
              f"premium options ${b3['premium_cost_usd']:.2f} / €{b3['premium_cost_eur']:.2f} · "
              f"Game Changers {len(b3['gc_now'])} now, +{len(b3['gc_core'])} package, +{len(b3['gc_premium'])} premium")


if __name__ == "__main__":
    main()
