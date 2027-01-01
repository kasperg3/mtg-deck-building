#!/usr/bin/env python3
"""What does a multiplier multiply in this deck?

A doubler is only worth what it doubles: Doubling Season adds a 5/5 to every
Omnath trigger in World Shaper but only a 1/1 to M'Ress's Officers in Landing
Party, and it does nothing for either deck's life-loss drains. Rate a
multiplier only after reading this list.

Usage:
    python3 tools/multipliers.py decks/<deck>.md "Card Name" [--offline]

Also run by verify_comparison.py for every incoming card that is a multiplier.
Recognised from rules text:
  tokens    "would create one or more tokens" (Doubling Season, Parallel Lives,
            Primal Vigor; "plus an additional" adds one token per event instead)
            and "for each token you control, create a copy" (Second Harvest)
  counters  "would put one or more counters" (Doubling Season: any counters on
            any permanent, stun counters included) and "+1/+1 counters would be
            put" (Hardened Scales: +1, creatures only); Station counts
  triggers  "triggers an additional time" (Ancient Greenwarden: land entering;
            Starfield Vocalist: permanent entering; Panharmonicon: artifact or
            creature entering; Teysa: creature dying)
  damage    "deals double that damage" / "twice that much damage"
  mill      "they mill twice that many" (Bruvac: opponents only)
  activated "double the number of +1/+1 counters on each creature you control"
            (Bristly Bill), listed as a counter doubler
"""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
BAD_COUNTERS = {"stun", "-1/-1", "time", "age", "depletion", "ice"}


def _clean(card):
    t = card.get("oracle_text") or ""
    for n in (card.get("name") or "").split(" // "):
        if n:
            t = t.replace(n, "~")
    return re.sub(r"\([^)]*\)", "", t)


def kinds(card):
    """Which multiplier kinds a card is: {'tokens': 'x2'|'+1'|'copy', 'counters': ..., ...}."""
    t = _clean(card).lower()
    out = {}
    if re.search(r"would create one or more tokens|one or more tokens would be created", t):
        out["tokens"] = "+1 token per event" if re.search(r"plus (an additional|a|one)\b", t) else "x2"
    if re.search(r"for each token you control, create a token that's a copy", t):
        out["tokens"] = "one copy of each token you have now"
    m = re.search(r"if (an effect would put )?one or more ([+\-/\w]+ )?counters would be put on ([^.]*?you control)"
                  r"|if an effect would put one or more counters on ([^.]*?you control)", t)
    if m:
        what = (m.group(2) or "").strip() or "any"
        on = (m.group(3) or m.group(4) or "").strip()
        how = "+1" if "plus one" in t or "plus 1" in t else "x2"
        out["counters"] = f"{how} {what} counters on {on}"
    if "counters" not in out:
        # no "you control": it doubles everyone's (Primal Vigor), so the opponents' counters grow too
        m = re.search(r"if one or more ([+\-/\w]+ )?counters would be put on (a creature|a permanent)\b", t)
        if m:
            how = "+1" if "plus one" in t or "plus 1" in t else "x2"
            out["counters"] = f"{how} {(m.group(1) or '').strip() or 'any'} counters on {m.group(2)} (every player's)"
    m = re.search(r"if (an? [^.]*?) (?:entering|dying|dies)[^.]*?causes a triggered ability[^.]*?"
                  r"triggers? an additional time", t)
    if m:
        out["triggers"] = m.group(0)[:120]
    if re.search(r"deals? double that damage|twice that much damage", t):
        out["damage"] = "x2"
    if re.search(r"would mill one or more cards, they mill twice that many", t):
        out["mill"] = "x2 opponents' mill"
    if "counters" not in out and re.search(r"double the number of \+1/\+1 counters on each creature you control", t):
        out["counters"] = "x2 +1/+1 counters on each creature you control (activated, once per activation)"
    return out


def _token_rows(card):
    t = _clean(card)
    rows = []
    for m in re.finditer(r"(?<![a-z] )\bcreate[s]? ([^.]*?)\btokens?\b([^.]*)", t, re.I):
        lead = t[max(0, m.start() - 30):m.start()].lower()
        if re.search(r"(its controller|that player|opponent|each player)\s*$", lead):
            continue   # tokens for someone else (Beast Within, Generous Gift)
        what, rest = m.group(1), m.group(2)
        pt = re.search(r"\b(\d+|X)/(\d+|X)\b", what)
        n = WORDS.get(what.split()[0].lower(), 1) if what.split() else 1
        if "copy of" in what + rest:
            desc, power = "copy", "copy"
        elif pt:
            kind = re.sub(r"\b(a|an|one|two|three|tapped|colorless|white|blue|black|red|green|and)\b", "",
                          what[pt.end():]).replace("creature", "").strip()
            desc = f"{pt.group(0)} {kind}".strip()
            power = pt.group(1)
        else:
            desc = re.sub(r"\b(a|an|one|two|tapped)\b ", "", what).strip() + " token"
            power = None
        if n > 1:
            desc = f"{n}x {desc}"
        if "for each" in rest:
            desc += " for each " + rest.split("for each", 1)[1].strip()[:30]
        rows.append((desc, power))
    return rows


def _counter_rows(card):
    t = _clean(card)
    rows = []
    for m in re.finditer(r"\b(?:put|puts|enters?(?: tapped)? with)\s+(a|an|one|two|three|four|five|six|x|"
                         r"a number of|that many)\s+([+\-/\w]+\s)?counters?([^.]*)", t, re.I):
        if re.search(r"opponent controls|an opponent|target player's|each opponent", m.group(3), re.I):
            continue   # counters on someone else's permanents (stun on their creature)
        kind = (m.group(2) or "").strip().lower() or "any"
        if kind in ("counter",):
            kind = "any"
        sentence = t[max(0, t.rfind(".", 0, m.start()) + 1):m.end()]
        if kind in BAD_COUNTERS and not re.search(r"\benters?\b|you control|on ~|on this", sentence, re.I):
            continue   # a stun counter on "target creature" is aimed at opponents
        rows.append(f"{m.group(1).lower()} {kind}")
    if "Station" in t:
        rows.append("charge (Station: its power per creature tapped)")
    return rows


def _damage_or_loss(card):
    """(life loss, damage) aimed at opponents; painlands and your own life payments don't count."""
    t = _clean(card).lower()
    loss = re.search(r"(each opponent|target player|target opponent|that player|defending player|"
                     r"each other player)( may)? (loses?|lose) ", t)
    dmg = re.search(r"deals? [^.]*?damage (to|equal to [^.]*? to) (each opponent|any target|target player|"
                    r"target opponent|each player|that player|defending player)", t)
    return ("life loss" if loss else None, "damage" if dmg else None)


def _short(items, n=10):
    return ", ".join(items[:n]) + (f" and {len(items) - n} more" if len(items) > n else "") \
        if items else "none"


def report(mult, pool, info):
    """Lines describing what `mult` multiplies among the cards in `pool` (names)."""
    k = kinds(info(mult))
    if not k:
        return []
    lines = [f"{mult}: " + "; ".join(f"{a} {b}" for a, b in k.items())]
    others = sorted(n for n in set(pool) if n != mult)
    if "tokens" in k:
        big, small, copies = [], [], []
        for n in others:
            for desc, power in _token_rows(info(n)):
                p = (power or "").upper()
                if p == "COPY":
                    copies.append(n)
                else:
                    (big if p == "X" or (p.isdigit() and int(p) >= 3) else small).append(f"{n} ({desc})")
        lines.append(f"  tokens, big (power 3+ or X/X): {', '.join(big) or 'none'}")
        lines.append(f"  tokens, small (1/1s, 2/2s, 0/1s, Treasure, Food, Clues, land tokens): {', '.join(small) or 'none'}")
        if copies:
            lines.append(f"  token copies (as big as what they copy): {', '.join(copies)}")
        lines.append("  a doubled token is worth what the token is worth: a 5/5 gains a 5/5, a 1/1 a 1/1")
    if "counters" in k:
        plus_only = "+1/+1" in k["counters"]
        scope = k["counters"].split(" counters on ", 1)[-1]
        any_permanent = "permanent" in scope
        good, bad = [], []
        for n in others:
            tl = info(n).get("type_line", "")
            for row in _counter_rows(info(n)):
                kind = row.split(" ", 1)[1]
                if plus_only and "+1/+1" not in kind:
                    continue
                # creature-scoped doublers (Loading Zone) skip charge counters on plain artifacts
                if not any_permanent and kind not in ("+1/+1", "-1/-1", "stun", "any") and not (
                        ("spacecraft" in scope and "Spacecraft" in tl) or ("planet" in scope and "Planet" in tl)):
                    continue
                (bad if any(b in kind for b in BAD_COUNTERS) else good).append(f"{n} ({row})")
        lines.append(f"  counters ({len(good)}): {_short(good)}")
        if bad:
            lines.append(f"  counters it makes worse: {_short(bad)}")
    if "triggers" in k:
        cond = k["triggers"]
        if "land" in cond:
            pat = r"landfall|whenever (a|one or more) lands? (you control )?enters?"
        elif "creature dying" in cond or "dies" in cond:
            pat = r"\bdies\b|is put into a graveyard from the battlefield"
        else:   # a permanent / artifact or creature entering
            pat = r"\b(when|whenever) [^.]*\benters?\b|landfall"
        hits = [n for n in others if re.search(pat, _clean(info(n)).lower())]
        lines.append(f"  triggers it repeats ({len(hits)}): {_short(hits, 14)}")
    if "mill" in k:
        pat = (r"(each player|each opponent|target player|target opponent|that player|defending player)"
               r"[^.]*\bmills?\b|rad counter|\bmills? [^.]*each opponent")
        hits = [n for n in others if re.search(pat, _clean(info(n)).lower())]
        lines.append(f"  cards that make opponents mill ({len(hits)}): {_short(hits, 14)}")
        lines.append("  your own self-mill is not doubled")
    if "damage" in k:
        hits = [n for n in others if _damage_or_loss(info(n))[1]]
        lines.append(f"  damage it doubles: {', '.join(hits) or 'none'}")
    if "damage" not in k:
        loss = [n for n in others if _damage_or_loss(info(n))[0] or _damage_or_loss(info(n))[1]]
        if loss:
            lines.append(f"  not multiplied, damage and life loss to opponents: {', '.join(loss)}")
    return lines


def main():
    from build_comparison import key, parse_deck
    from verify_comparison import load_oracle
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("deck")
    ap.add_argument("card")
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args()
    commanders, cards = parse_deck(ROOT / a.deck if not Path(a.deck).is_absolute() else a.deck)
    names = [n for _, n in cards] + commanders
    oracle = load_oracle(names + [a.card], offline=a.offline)

    def info(n):
        return oracle.get(key(n)) or {}
    if not info(a.card):
        sys.exit(f"cannot read rules text for {a.card}")
    lines = report(a.card, names, info)
    print("\n".join(lines) if lines else f"{a.card} is not a multiplier this tool recognises "
          "(tokens, counters, repeated triggers, damage). List what it improves by hand.")


if __name__ == "__main__":
    main()
