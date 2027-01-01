#!/usr/bin/env python3
"""Mechanically verify a comparison spec: does every direction still make a legal 100?

Usage:
    python3 tools/verify_comparison.py comparisons/<deck>-upgrades.json [--offline]

Checks, per direction, with the core package applied first:
  * every cut is in the deck, every addition is not, no duplicates, nothing both ways
  * the post-swap list is exactly 100 cards
  * colour identity and Commander legality of every added card
  * Game Changers in each direction, from tools/brackets.py (the 2026-12-14 list
    with categories; Scryfall's flag lags) plus anything newer Scryfall flags
  * budget_eur against the cards coming in
  * recomputes the metrics that can be derived from rules text and flags drift:
    Lands, Different land names, Extra land drops, Landfall payoffs
  * win conditions: a direction may not end with fewer than stock (the hand-counted
    "Win conditions" metric) unless it sets "win_conditions_note" saying why;
    warns when the spec doesn't count them at all
  * a spec with "shelved": "<date>" is an upgrade that was taken out of the deck
    again: only the checks above run, against the stock list
  * played deck: the stock list plus the core, the picked direction (minus swaps
    marked "pending") and "deck_changes" must reproduce "played_deck" exactly, so a
    swap made in the deck file can't be left out of the comparison
  * brackets (tools/brackets.py): the played deck must fit the bracket its deck
    file declares (`- **Bracket:** 3 (…)`): Game Changers and their Permanent
    Fast Mana category, extra-turn cards (at most one below bracket 4), and
    two-card combos from Commander Spellbook (none below bracket 4; see
    tools/combos.py). A combo the deck file lists under `- **Unintended combos:**`
    (it came with the precon and stays) doesn't count; one listed but no longer
    in the deck is warned about. Directions that need a higher bracket than
    declared are warned about. Mass land denial is matched from rules text and only warned
    about
  * bracket3 package (swaps against the played deck): cuts in the deck, additions
    not, 100 cards, colour identity, legality, bracket 3 with every premium
    option (at most three Game Changers, none from Permanent Fast Mana, no
    two-card combo, at most one extra-turn card), budget, and win conditions
    not below the current count
  * dependencies of every cut (directions, deck_changes, bracket3; see
    tools/deck_dependencies.py): cards that name the cut card's subtypes or
    "basic", search effects left with fewer targets than they want, and land
    sacrifice / landfall / mill engines left without enablers. These are listed
    for review in their own section and never change the exit code: a cut may
    be meant to drop a mechanic. "dependency_note": "<why>" on a swap marks a
    flag as explained (an accepted cost or a change of plan)
  * multipliers coming in (token, counter, trigger and damage doublers; see
    tools/multipliers.py): what each one multiplies in the deck it goes into,
    big and small, what it makes worse, and the drains and burn it doesn't
    touch. For review: a doubler is only worth what it doubles

Rules text comes from one Scryfall /cards/collection call (<=75 names) and is
cached in .cache/oracle.json; combos are cached in .cache/combos.json. Repeat
runs are offline. --offline uses only those caches and skips whatever they are
missing.
"""

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import brackets  # noqa: E402
from build_comparison import key, parse_deck  # noqa: E402
from decks import FORMATS, LEGALITIES, load_deck  # noqa: E402
from combos import find as find_combos  # noqa: E402
from deck_dependencies import check_cut  # noqa: E402
from multipliers import report as multiplier_report  # noqa: E402

CACHE = ROOT / ".cache" / "oracle.json"
UA = {"User-Agent": "mtg-deck-building/1.0", "Accept": "application/json",
      "Content-Type": "application/json"}

# Hand-counted finishers; a direction may not end below the stock count.
WIN_KEY = "Win conditions"

# Metrics derived from rules text: key -> predicate over the lowercased text.
TEXT_METRICS = {
    "Extra land drops": lambda t: "additional land" in t,
    "Landfall payoffs": lambda t: "landfall" in t
    or re.search(r"whenever a land (you control )?enters", t) is not None,
}


def load_oracle(names, offline=False, legality="commander"):
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    # double-faced cards were once cached without their faces' text, and every card with only its
    # Commander legality: fetch those again
    todo = sorted({n for n in names if key(n) not in cache
                   or ("//" in cache[key(n)]["type_line"] and not cache[key(n)]["oracle_text"])
                   or (legality != "commander" and "legalities" not in cache[key(n)])})
    if todo and not offline:
        for i in range(0, len(todo), 75):
            batch = todo[i:i + 75]
            body = json.dumps({"identifiers": [{"name": n} for n in batch]}).encode()
            try:
                r = json.load(urllib.request.urlopen(
                    urllib.request.Request("https://api.scryfall.com/cards/collection",
                                           data=body, headers=UA), timeout=90))
            except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as e:
                print(f"warning: scryfall unavailable ({e}); using cache only", file=sys.stderr)
                break
            for c in r["data"]:
                cache[key(c["name"])] = {
                    "name": c["name"], "cmc": c["cmc"], "type_line": c["type_line"],
                    "oracle_text": c.get("oracle_text")
                    or "\n//\n".join(f.get("oracle_text", "") for f in c.get("card_faces") or []),
                    "color_identity": c.get("color_identity") or [],
                    "commander": c["legalities"].get("commander"),
                    "legalities": {f: c["legalities"].get(f) for f in LEGALITIES},
                }
            CACHE.parent.mkdir(exist_ok=True)
            CACHE.write_text(json.dumps(cache))
    return cache


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec")
    ap.add_argument("--offline", action="store_true", help="cache only, no Scryfall call")
    args = ap.parse_args()

    spec_path = Path(args.spec)
    spec = json.loads(spec_path.read_text())
    shelved = spec.get("shelved")
    if shelved:      # the upgrade was taken out again: check the directions against the stock list, nothing else
        spec = {k: v for k, v in spec.items() if k not in ("played_deck", "deck_changes", "bracket3")}
    deck_path = ROOT / spec["deck"]
    commanders, cards = parse_deck(deck_path)
    fmt = load_deck(deck_path).format or FORMATS["commander"]     # the size and the legality to check against
    legality = fmt.legality or "commander"

    core = (spec.get("core") or {}).get("swaps") or []
    swaps = core + [s for d in spec["directions"] for s in d["swaps"]]
    b3 = spec.get("bracket3") or {}
    b3_swaps = b3.get("swaps", []) + b3.get("premium", [])
    every_change = spec.get("deck_changes") or []
    changes = [c for c in every_change if not c.get("pending")]      # the ones that are in the deck
    planned_changes = [c for c in every_change if c.get("pending")]  # recorded, not in the deck yet
    played = parse_deck(ROOT / spec["played_deck"])[1] if spec.get("played_deck") else None
    extra = b3_swaps + every_change
    oracle = load_oracle([s["in"] for s in swaps + extra] + [s["out"] for s in swaps + extra]
                         + commanders + [n for _, n in cards] + [n for _, n in played or []],
                         offline=args.offline, legality=legality)
    index = json.loads((ROOT / ".cache" / "card-index.json").read_text())["cards"]
    lagging, unknown = brackets.scryfall_mismatch(index)
    brackets.overlay(index)

    def info(n):
        return oracle.get(key(n)) or {}

    def status(card):
        """The card's legality in the deck's format ("legal", "banned", ...)."""
        return (card.get("legalities") or {}).get(legality) or (card.get("commander") if legality == "commander" else None)

    def is_gc(n):
        return brackets.is_game_changer(n, (index.get(key(n)) or {}).get("scryfall_game_changer"))

    def assess(pool):
        """Bracket assessment of a pool ([(qty, name)] or {name: qty}) plus the commanders."""
        pairs = [(q, n) for n, q in pool.items() if q > 0] if isinstance(pool, dict) else list(pool)
        return brackets.assess(
            list(commanders) + [n for _, n in pairs],
            text=lambda n: info(n).get("oracle_text"),
            scryfall_flag=lambda n: (index.get(key(n)) or {}).get("scryfall_game_changer"),
            combos=find_combos(commanders, pairs, offline=args.offline),
            unintended=listed_combos)

    allowed = set().union(*(set(info(c).get("color_identity") or []) for c in commanders)) \
        if commanders else set("WUBRG")

    def is_land(n):
        # "Land", "Basic Land — Forest" and "Land Creature" all count.
        return re.search(r"\bland\b", info(n).get("type_line", "").lower()) is not None

    fails, warns = [], []
    seen = set()
    if unknown:
        warns.append(f"Scryfall flags Game Changers that tools/brackets.py ({brackets.UPDATED}) doesn't list: "
                     f"{', '.join(unknown)}. A newer bracket update? Add them to GAME_CHANGERS with their category.")
    if lagging:
        warns.append(f"Scryfall's Game Changer flags haven't caught up with the {brackets.UPDATED} update "
                     f"({', '.join(lagging)}); tools/brackets.py is used for those")
    declared_path = ROOT / (spec.get("played_deck") or spec["deck"])
    declared = brackets.declared(declared_path)
    listed_combos = brackets.unintended(declared_path)

    mld_seen = set()

    def bracket_report(label, a, target, fail, known=()):
        """Fail (or warn) on what `target` doesn't allow, leaving out the `known` problems
        (a direction's, already reported for stock); warn once per mass land denial card."""
        for p in brackets.problems(a, target) if target else []:
            if p not in known:
                (fails if fail else warns).append(f"{label}: {p}")
        new_mld = [n for n in a["mass_land_denial"] if n not in mld_seen]
        mld_seen.update(new_mld)
        if new_mld:
            warns.append(f"{label}: mass land denial? {', '.join(new_mld)} "
                         "(no bracket below 5 allows it; read the card and decide)")
        if a["two_card_combos"] is None:
            warns.append(f"{label}: combos not checked (Commander Spellbook unreachable, nothing cached)")
    dep_open, dep_explained = [], []   # dependency flags: never fail, only for review
    mult_lines, mult_seen = [], set()

    def multipliers(label, swaps_, pool):
        """What each incoming multiplier multiplies in `pool` (the deck after the swaps)."""
        names = [n for n, q in pool.items() if q > 0] + list(commanders)
        for s in swaps_:
            if (s["in"], label) in mult_seen:
                continue
            mult_seen.add((s["in"], label))
            lines = multiplier_report(s["in"], names, info)
            if lines:
                mult_lines.append(f"{label}: +{s['in']} (for {s['out']})")
                mult_lines.extend("  " + ln for ln in lines[1:])

    def counts(pool):
        out = {}
        for q, n in pool:
            out[n] = out.get(n, 0) + q
        return out

    def dependencies(label, swaps_, pool):
        """What else in `pool` (the deck after the swaps, {name: qty}) needs each cut card."""
        pool = dict(pool)
        for c in commanders:   # the commander counts: Spock is a Vulcan
            pool[c] = pool.get(c, 0) + 1
        for s in swaps_:
            flags, notes = check_cut(s["out"], s["in"], pool, info)
            head = f"{label}: -{s['out']} / +{s['in']}: "
            for msg in flags:
                if (head + msg) in seen:
                    continue
                seen.add(head + msg)
                if s.get("dependency_note"):
                    dep_explained.append(head + msg + f"\n      note: {s['dependency_note']}")
                else:
                    dep_open.append(head + msg)
            for msg in notes:
                if (head + msg) not in seen:
                    seen.add(head + msg)
                    warns.append(head + msg)

    # --- swap integrity ----------------------------------------------------
    deck_names = {n for _, n in cards} | set(commanders)
    for s in swaps:
        if not info(s["in"]):
            fails.append(f"cannot read rules text for '{s['in']}'")
        if s["out"] not in deck_names:
            fails.append(f"cut card not in {spec['deck']}: {s['out']}")
        if s["in"] in deck_names:
            fails.append(f"card already in the deck: {s['in']}")
        card = info(s["in"])
        if card:
            ident = set(card["color_identity"]) - allowed
            if ident:
                fails.append(f"{s['in']} is outside the deck's colour identity ({''.join(card['color_identity'])})")
            if status(card) not in ("legal", "not_legal"):
                fails.append(f"{s['in']} is '{status(card)}' in {fmt.name}")

    # --- apply each direction ---------------------------------------------
    def metrics_of(pool):
        lands = [(q, n) for q, n in pool if is_land(n)]
        spells = [(q, n) for q, n in pool if not is_land(n)]
        out = {"Lands": sum(q for q, _ in lands),
               "Different land names": len({n for _, n in lands}),
               "Cards": sum(q for q, _ in pool) + len(commanders)}
        for label, pred in TEXT_METRICS.items():
            out[label] = sum(1 for _, n in spells + [(1, c) for c in commanders]
                             if pred((info(n).get("oracle_text") or "").lower()))
        out["Game Changers"] = sum(q for q, n in pool if is_gc(n))
        gc = sorted({n for q, n in pool if is_gc(n)})
        return out, gc

    base, base_gc = metrics_of(list(cards))
    base_a = assess(list(cards))
    sm = (spec.get("analysis") or {}).get("stock_metrics") or {}
    print(f"brackets as of {brackets.UPDATED}; {declared_path.relative_to(ROOT)} declares "
          + (brackets.label(declared) if declared else "no bracket"))
    print(f"stock: {base['Cards']} cards · "
          f"{base['Lands']} lands · {base['Different land names']} names · "
          f"{base['Extra land drops']} extra drops · {base['Landfall payoffs']} landfall payoffs · "
          f"{len(base_gc)} Game Changers · fits bracket {base_a['floor']}+")
    if not declared:
        warns.append(f"{declared_path.relative_to(ROOT)} has no '- **Bracket:** N (…)' line; brackets not checked")
    stock_problems = set(brackets.problems(base_a, declared)) if declared else set()
    bracket_report("stock", base_a, declared, fail=False)
    for k in ("Lands", "Different land names", *TEXT_METRICS, "Game Changers"):
        if k in sm and sm[k] != base[k]:
            fails.append(f"stock_metrics['{k}'] = {sm[k]}, rules text says {base[k]}")
    stock_wins = sm.get(WIN_KEY)
    if stock_wins is None:
        warns.append(f"stock_metrics has no '{WIN_KEY}': count the finishers (see the skill)")

    print()
    for d in spec["directions"]:
        pool = list(cards)
        applied = 0
        for s in core + d["swaps"]:
            for i, (q, n) in enumerate(pool):
                if n == s["out"]:
                    pool[i] = (q, s["in"])
                    applied += 1
                    break
            else:
                fails.append(f"{d['name']}: cannot apply {s['out']} -> {s['in']} (already swapped?)")
        m, gc = metrics_of(pool)
        cost_eur = sum((index.get(key(s["in"])) or {}).get("eur") or 0
                       for s in core + d["swaps"])
        budget = spec.get("budget_eur")
        flag = ""
        if budget and cost_eur > budget:
            flag = "  OVER BUDGET"
            fails.append(f"{d['name']}: €{cost_eur:.2f} over budget €{budget}")
        print(f"{d['name']:<22} {m['Cards']:>3} cards · {applied} swaps · "
              f"{m['Lands']} lands · {m['Different land names']} names · "
              f"{m['Extra land drops']} drops · {m['Landfall payoffs']} payoffs · "
              f"€{cost_eur:.2f}{flag}")
        if m["Cards"] != fmt.size:
            fails.append(f"{d['name']}: {m['Cards']} cards")
        for k, v in d.get("metrics", {}).items():
            if k in m and m[k] != v:
                fails.append(f"{d['name']}: metric '{k}' = {v}, rules text says {m[k]}")
        if gc:
            warns.append(f"{d['name']} has Game Changers: "
                         + ", ".join(f"{n} [{brackets.category(n) or 'not categorised'}]" for n in sorted(set(gc))))
        bracket_report(d["name"], assess(pool), declared, fail=False, known=stock_problems)
        dependencies(d["name"], core + d["swaps"], counts(pool))
        multipliers(d["name"], core + d["swaps"], counts(pool))
        wins = d.get("metrics", {}).get(WIN_KEY)
        if stock_wins is not None:
            if wins is None:
                fails.append(f"{d['name']}: no '{WIN_KEY}' metric")
            elif wins < stock_wins and not d.get("win_conditions_note"):
                fails.append(f"{d['name']}: {WIN_KEY} drop from {stock_wins} to {wins}; "
                             "add a finisher back, cut a different card, or explain it "
                             "in \"win_conditions_note\"")
            elif wins < stock_wins:
                warns.append(f"{d['name']}: {WIN_KEY} {stock_wins} -> {wins} (explained in win_conditions_note)")

    # --- the deck as played ------------------------------------------------
    def swap(pool, s, label):
        if pool.get(s["out"], 0) < 1:
            fails.append(f"{label}: cut card not in the deck: {s['out']}")
        else:
            pool[s["out"]] -= 1
        if pool.get(s["in"], 0) > 0 and not is_land(s["in"]):
            fails.append(f"{label}: card already in the deck: {s['in']}")
        pool[s["in"]] = pool.get(s["in"], 0) + 1

    if shelved:
        print(f"shelved {shelved}: the deck is the stock list, so the played deck, later changes and bracket 3 "
              "package are not checked")
    elif played is None:
        warns.append("no 'played_deck': cannot check that deck changes are in the comparison")
    else:
        picked = [d for d in spec["directions"] if d.get("picked")]
        want = counts(cards)
        applied = core + [s for d in picked for s in d["swaps"] if not s.get("pending")] if picked else []
        b3_in_deck = b3.get("swaps", []) if b3.get("applied") else []
        # in date order: changes up to the day the package was applied, the package, then later changes
        b3_date = b3.get("applied")
        early = [c for c in changes if not b3_date or c["date"] <= b3_date] if picked else []
        late = [c for c in changes if b3_date and c["date"] > b3_date] if picked else []
        for s in applied + early + b3_in_deck + late:
            swap(want, s, "played deck")
        have = counts(played)
        missing = sorted(n for n in have if have[n] > want.get(n, 0))
        surplus = sorted(n for n in want if want[n] > have.get(n, 0))
        if missing or surplus:
            fails.append(f"{spec['played_deck']} differs from the picked direction plus deck_changes: "
                         f"deck has {missing or 'nothing extra'}, comparison has {surplus or 'nothing extra'}. "
                         "Add the swap to \"deck_changes\" (or mark an unbought swap \"pending\").")
        dependencies("deck change", changes, have)
        multipliers("deck change", changes, have)
        if planned_changes:          # a planned change must fit the deck as it is: its cut is there, its card isn't
            after = dict(have)
            for c in planned_changes:
                swap(after, c, "planned deck change")
            dependencies("planned deck change", planned_changes, have)
            multipliers("planned deck change", planned_changes, have)
        played_a = assess(have)
        bracket_report(spec["played_deck"] + (f" (declared bracket {declared})" if declared else ""),
                       played_a, declared, fail=True)
        for u in brackets.stale_unintended(played_a, listed_combos):
            warns.append(f"{spec['played_deck']}: '{' + '.join(u['cards'])}' is listed under Unintended combos "
                         "but isn't a combo in the deck any more; remove it from the deck file")
        for c in played_a["unintended_combos"]:
            warns.append(f"{spec['played_deck']}: keeps the unintended two-card combo {brackets.combo_name(c)} "
                         "(listed in the deck file; don't win with it)")
        print(f"played deck brackets: fits {brackets.label(played_a['floor'])}+ · {brackets.summary(played_a)}")
        pend = [s["in"] for d in picked for s in d["swaps"] if s.get("pending")]
        print(f"played deck: {spec['played_deck']} = stock + {len(applied)} swaps + {len(changes)} later change(s)"
              + (f" + {b3['name']} ({len(b3_in_deck)})" if b3_in_deck else "")
              + (f" · {len(pend)} pending" if pend else ""))

    # --- bracket 3 package -------------------------------------------------
    if b3 and played is not None:
        def gcs(pool):
            return sorted(n for n, q in pool.items() if q > 0 and is_gc(n))

        pool = counts(played)
        # check the package against the deck as it was when it was applied or declined:
        # undo the deck_changes made after that date, newest first
        since = b3.get("applied") or b3.get("declined")
        for c in reversed([c for c in changes if since and c["date"] > since]):
            swap(pool, {"in": c["out"], "out": c["in"]}, f"{b3['name']} (undoing later change)")
        if b3.get("applied"):   # undo the package to check it against the deck before it
            for s in b3.get("swaps", []):
                swap(pool, {"in": s["out"], "out": s["in"]}, f"{b3['name']} (applied)")
        before = dict(pool)
        for s in b3.get("swaps", []):
            swap(pool, s, b3["name"])
        after_core = dict(pool)
        for s in b3.get("premium", []):
            swap(pool, s, f"{b3['name']} (premium)")
        dependencies(b3["name"], b3.get("swaps", []), after_core)
        dependencies(f"{b3['name']} (premium)", b3.get("premium", []), pool)
        multipliers(b3["name"], b3.get("swaps", []), after_core)
        multipliers(f"{b3['name']} (premium)", b3.get("premium", []), pool)
        for label, pl in (("package", after_core), ("package + premium", pool)):
            n = sum(pl.values()) + len(commanders)
            if n != fmt.size:
                fails.append(f"{b3['name']}: {n} cards after the {label}")
        for s in b3_swaps:
            card = info(s["in"])
            if not card:
                fails.append(f"cannot read rules text for '{s['in']}'")
                continue
            if set(card["color_identity"]) - allowed:
                fails.append(f"{s['in']} is outside the deck's colour identity ({''.join(card['color_identity'])})")
            if status(card) not in ("legal", "not_legal"):
                fails.append(f"{s['in']} is '{status(card)}' in {fmt.name}")
        bracket_report(f"{b3['name']} with every option", assess(pool), 3, fail=True)
        cost = sum((index.get(key(s["in"])) or {}).get("eur") or 0 for s in b3.get("swaps", []) if not s.get("owned"))
        prem = sum((index.get(key(s["in"])) or {}).get("eur") or 0 for s in b3.get("premium", []) if not s.get("owned"))
        if b3.get("budget_eur") is not None and cost > b3["budget_eur"]:
            fails.append(f"{b3['name']}: €{cost:.2f} over budget €{b3['budget_eur']}")
        wc = b3.get("win_conditions") or {}
        if "now" not in wc or "after" not in wc:
            warns.append(f"{b3['name']}: no win_conditions now/after count")
        elif wc["after"] < wc["now"]:
            fails.append(f"{b3['name']}: win conditions drop from {wc['now']} to {wc['after']}")
        print(f"{b3['name']:<22} {sum(after_core.values()) + len(commanders):>3} cards · {len(b3.get('swaps', []))} swaps "
              f"+ {len(b3.get('premium', []))} premium{' (applied)' if b3.get('applied') else ''} · Game Changers {len(gcs(before))} -> "
              f"{len(gcs(after_core))} -> {len(gcs(pool))} · €{cost:.2f} (+€{prem:.2f} premium)")

    print()
    print(f"=== {len(fails)} problem(s) ===")
    for f in fails:
        print("  !", f)
    for w in warns:
        print("  ~", w)
    if dep_open or dep_explained:
        print()
        print(f"=== {len(dep_open)} dependency flag(s) to review, {len(dep_explained)} explained "
              "(cuts that weaken cards that stay; never a failure) ===")
        for f in dep_open:
            print("  ?", f)
        if dep_open:
            print('    Intended (the mechanic is meant to go) or an accepted cost? Say so in the swap\'s '
                  '"dependency_note"; otherwise cut a card nothing depends on.')
        for f in dep_explained:
            print("  =", f)
    if mult_lines:
        print()
        print("=== What the incoming multipliers multiply (a doubler is only worth what it doubles) ===")
        for ln in mult_lines:
            print("  " + ln)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
