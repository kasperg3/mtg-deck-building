"""What else in the deck needs a card you are about to cut?

Used by verify_comparison.py on every cut (directions, deck_changes, bracket 3).
It never fails a check: a cut can be meant to drop a mechanic or change what the
deck does. It flags cuts to review, and notes smaller effects. Three checks, all
read from rules text:

  references  Other cards whose text names one of the cut card's subtypes or
              its "basic" supertype ("Forest", "Desert", "Zombie", "basic land").
              Noted when the deck ends up with fewer of them; flagged when it
              ends up with none.
  searches    Search effects the cut card is a target for ("search your library
              for a basic land card", "up to two Forest cards"). For each one, the
              cards it can find are compared with the demand of every effect that
              can only find a subset of those cards. Cutting a target when demand is
              already above supply is flagged: it devalues all those searchers.
              (World Shaper: 15 cards that can only fetch basics want about 22 of
              them and the deck runs 14, so cutting a Forest was wrong.)
  engines     Land sacrifice, landfall and mill, each as enablers and payoffs.
              Cutting the last enabler while payoffs stay is flagged; cutting
              from the thinner side is noted.

A swap can carry "dependency_note": "<why>": an accepted cost, or a deliberate
change of plan ("landfall is no longer the plan"). Its flags are then shown as
explained.
"""

import re

NUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
       "six": 6, "seven": 7, "eight": 8}
CARD_TYPES = {"land", "creature", "artifact", "enchantment", "instant", "sorcery",
              "planeswalker", "battle"}
SKIP_WORDS = {"or", "and", "a", "an", "up", "to", "card", "cards", "of", "any",
              "number", "that", "many", "x", "one", "two", "three", "four", "five",
              "six", "seven", "eight", "different", "with", "names", "named"}

# engine -> (enabler pattern, payoff pattern), over lowercased rules text
ENGINES = {
    "Land sacrifice": (
        r"sacrifice (a|another|two|x|one or more|any number of) (untapped )?lands?\b"
        r"|sacrifice this land|this land enters, sacrifice it|sacrifice x lands",
        r"whenever you sacrifice (a|one or more|another)? ?(nontoken )?(land|permanent)"
        r"|whenever a player sacrifices"
        r"|whenever (a|one or more) lands? (you control )?(is|are) put into (a|your) graveyard"
        r"|whenever (a|one or more) land cards? (is|are) put into your graveyard",
    ),
    "Landfall": (
        r"additional land|play lands from your graveyard|play land cards from your graveyard"
        r"|land cards? from your graveyard to the battlefield"
        r"|search your library for [^.]*land[^.]*onto the battlefield",
        r"landfall|whenever (a|one or more) lands? (you control )?enters?",
    ),
    "Mill": (
        r"\bmills? (a|one|two|three|four|five|six|seven|x|half|that many|cards)\b"
        r"|\bmill (a card|cards)",
        r"(is|are) milled|whenever [^.]*\bmill",
    ),
}


def faces(card):
    return [f.strip() for f in (card.get("type_line") or "").split("//")]


def subtypes(card):
    out = set()
    for f in faces(card):
        if "—" in f:
            out |= set(f.split("—", 1)[1].split())
    return out


def is_basic(card):
    return any(f.split("—")[0].split()[:1] == ["Basic"] for f in faces(card))


def card_types(card):
    out = set()
    for f in faces(card):
        out |= {w.lower() for w in f.split("—")[0].split()} & CARD_TYPES
    return out


def own_text(card):
    """Rules text with the card's own name(s) removed ("Karplusan Forest deals 1 damage")."""
    t = card.get("oracle_text") or ""
    for n in (card.get("name") or "").split(" // "):
        if n:
            t = t.replace(n, "~")
    return t


def ref_text(card):
    """Own text without reminder text, for finding references to other cards."""
    return re.sub(r"\([^)]*\)", "", own_text(card))


def names_subtype(card, p):
    """Does the card's text care about cards of subtype `p`? Making its own `p`
    tokens ("create a 0/1 Plant token") or turning itself into one ("It's an Aura")
    doesn't count."""
    t = ref_text(card)
    if not re.search(rf"\b{re.escape(p)}s?\b", t):
        return False
    if re.search(rf"(?i:\bcreates? )[^.]*\b{re.escape(p)}s?\b[^.]*(?i:\btokens?\b)", t):
        return False
    if re.search(rf"(?i:\b(it['’]s|becomes) an? )[^.]*\b{re.escape(p)}\b", t):
        return False
    return True


def _alternative(what):
    """(basic, subtypes, types) for one alternative, e.g. "a basic land" or "planet"."""
    words = [w for w in re.split(r"[ ,]+", what.strip().lower()) if w]
    rest = [w for w in words if w not in SKIP_WORDS]
    basic = "basic" in rest
    types = frozenset(w for w in rest if w in CARD_TYPES)
    subs = frozenset(w.capitalize() for w in rest if w not in CARD_TYPES and w != "basic")
    return basic, subs, types


def searches(card):
    """[(count, alternatives)] for each library search in the card's text. A search
    for "a basic land card or Planet card" has two alternatives and can find either."""
    out = []
    for m in re.finditer(r"search your library(?: and(?:/or)? [^,.]*?)? for "
                         r"([^.;]*?\bcards?\b(?:,? (?:or|and/or) [^.;,]*?\bcards?\b)*)",
                         own_text(card), re.I):
        parts = re.split(r"\bcards?\b,? ?(?:(?:or|and/or) )?", m.group(1))
        alts = tuple(_alternative(a) for a in parts if a.strip())
        n = 1
        for w in re.split(r"[ ,]+", parts[0].strip().lower()):
            if w in NUM:
                n = NUM[w]
                break
        out.append((n, alts))
    return out


def _eligible_one(spec, card):
    basic, subs, types = spec
    if basic and not is_basic(card):
        return False
    if subs and not (subs & subtypes(card)):
        return False
    if types and not (types & card_types(card)):
        return False
    return bool(basic or subs or types)   # "a card" (any card) is never scarce


def eligible(alts, card):
    return any(_eligible_one(a, card) for a in alts)


def describe(alts):
    def one(spec):
        basic, subs, types = spec
        words = (["basic"] if basic else []) + ["/".join(sorted(subs))] * bool(subs) \
            + ["/".join(sorted(types))] * bool(types)
        return " ".join(words)
    return " or ".join(one(a) for a in alts) + " cards"


def engine_sides(card):
    t = (card.get("oracle_text") or "").lower()
    out = {}
    for eng, (en, pay) in ENGINES.items():
        out[eng] = (re.search(en, t) is not None, re.search(pay, t) is not None)
    return out


def check_cut(cut, added, pool, info):
    """Flags and notes for cutting `cut` (adding `added`), judged on `pool`:
    the deck after the swaps, as {name: qty}. `info(name)` gives the rules text."""
    flags, notes = [], []
    c = info(cut)
    if not c:
        return flags, notes
    live = {n: q for n, q in pool.items() if q > 0}
    before = dict(live)
    before[cut] = before.get(cut, 0) + 1
    if added in before:
        before[added] -= 1

    # search effects the cut card is a target for: compare the cards each one can
    # find with the demand of every effect that can only find a subset of them
    effects = []
    for n in live:
        for k, spec in searches(info(n)):
            pool_set = frozenset(m for m in live if eligible(spec, info(m)))
            if pool_set:
                effects.append((n, k, spec, pool_set))
    worst = None
    for n, k, spec, elig in effects:
        if not eligible(spec, c):
            continue
        supply = sum(live[m] for m in elig)
        rivals = [(m, kk) for m, kk, _, e in effects if e <= elig]
        demand = sum(kk for _, kk in rivals)
        if supply < demand and (worst is None or demand - supply > worst[0]):
            worst = (demand - supply, spec, supply, demand, sorted({m for m, _ in rivals}))
    if worst:
        _, spec, supply, demand, who = worst
        flags.append(f"{describe(spec)}: {supply} left for {demand} wanted by {len(who)} cards "
                        f"that can only find them ({', '.join(who)})")

    # references to the cut card's subtypes and basic supertype
    # ("basic" is left out when the search check above already reported it)
    props = sorted(subtypes(c)) + (["basic"] if is_basic(c) and not worst else [])
    for p in props:
        def has(n):
            return is_basic(info(n)) if p == "basic" else p in subtypes(info(n))

        def names(n):
            if p == "basic":
                return re.search(r"\bbasic\b", ref_text(info(n)), re.I) is not None
            return names_subtype(info(n), p)
        deps = sorted(n for n in live if n != cut and names(n))
        if not deps:
            continue
        n_before = sum(q for n, q in before.items() if q > 0 and has(n))
        n_after = sum(q for n, q in live.items() if has(n))
        if n_after >= n_before:
            continue
        msg = f"{p} cards {n_before} -> {n_after}, named by {', '.join(deps[:8])}" \
              + (f" and {len(deps) - 8} more" if len(deps) > 8 else "")
        (flags if n_after == 0 else notes).append(msg)

    # engines
    # a side with one card before the cut was no engine: losing it is only a note
    sides = engine_sides(c)
    for eng, (is_en, is_pay) in sides.items():
        if not (is_en or is_pay):
            continue
        en = sum(q for n, q in live.items() if engine_sides(info(n))[eng][0])
        pay = sum(q for n, q in live.items() if engine_sides(info(n))[eng][1])
        if is_en and en == 0 and pay >= 2:
            flags.append(f"{eng}: last enabler gone, {pay} payoffs left with nothing to trigger them")
        elif is_pay and pay == 0 and en:
            notes.append(f"{eng}: the deck's only payoff, {en} enabler(s) left without it")
        elif is_en and en < pay:
            notes.append(f"{eng}: cuts an enabler from the thinner side ({en} enablers, {pay} payoffs)")
        elif is_pay and pay < en and not is_en:
            notes.append(f"{eng}: cuts a payoff from the thinner side ({pay} payoffs, {en} enablers)")
    return flags, notes
