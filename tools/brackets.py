#!/usr/bin/env python3
"""Commander Brackets (beta) as of the 2026-12-14 update: the rules of each
bracket and the Game Changers list by category, in one place for the tools.

Usage:
    python3 tools/brackets.py                     # print the brackets and the Game Changers
    python3 tools/brackets.py decks/<deck>.md     # check a deck against its declared bracket

Sources (update UPDATED, BRACKETS, GAME_CHANGERS and REMOVED together when
Wizards announces a change):
    https://magic.wizards.com/en/news/announcements/commander-brackets-beta-update-december-14-2026
    the infographic linked from it ("Commander Brackets_12.14.2026").

Why a local list and not only Scryfall's `game_changer` flag: Scryfall lags
behind announcements (on 2026-12-14 it still flagged the four removed cards
and none of the ten added) and has no categories, which bracket 3 and 4 now
use ("Permanent Fast Mana"). This file wins for every card it names. A card
Scryfall flags that this file doesn't know still counts, so a later addition
isn't missed before this file is updated; scryfall_mismatch() reports both
directions so you notice.

What the card rules can't see: bracket 1 vs 2 is about theme and intent, and
"no intent to take more than one extra turn" also covers one extra-turn card
in a deck built to recur it. Mass land denial is matched from rules text as a
question for review, never as a verdict (Planetary Annihilation leaves six
lands each). Two-card combos come from Commander Spellbook (tools/combos.py).

Intent: the update bars two-card combos you meant to build. One that came in
the precon and that you keep is listed in the deck file as
    - **Unintended combos:** The Gitrog Monster + Dakmor Salvage (why; how not to use it)
(several separated by ";"). Those don't count against the declared bracket;
etiquette is not to win with them.
"""

import re
import sys
from pathlib import Path

UPDATED = "2026-12-14"
SOURCE = "https://magic.wizards.com/en/news/announcements/commander-brackets-beta-update-december-14-2026"

# None = no limit. "extra_turns" is the number of extra-turn cards the
# heuristic allows ("Do you intend to take more than one additional turn?").
BRACKETS = {
    1: {"name": "Exhibition", "setup_turns": 9, "game_changers": 0, "fast_mana": 0,
        "extra_turns": 1, "two_card_combos": False, "mass_land_denial": False,
        "expect": "Thematic decks that give up power for flavour, novelty or fun; flexible rules by agreement."},
    2: {"name": "Battlecruiser", "setup_turns": 8, "game_changers": 0, "fast_mana": 0,
        "extra_turns": 1, "two_card_combos": False, "mass_land_denial": False,
        "expect": "Low-pressure, proactive games; incremental wins telegraphed over several turns."},
    3: {"name": "Clash", "setup_turns": 7, "game_changers": 3, "fast_mana": 0,
        "extra_turns": 1, "two_card_combos": False, "mass_land_denial": False,
        "expect": "Consistent game plans and regular disruption; a strong board wins in a turn or two."},
    4: {"name": "High-Power", "setup_turns": 5, "game_changers": 6, "fast_mana": 3,
        "extra_turns": None, "two_card_combos": True, "mass_land_denial": False,
        "expect": "Explosive, well-tuned decks; abrupt wins from little board position."},
    5: {"name": "Unlimited", "setup_turns": None, "game_changers": None, "fast_mana": None,
        "extra_turns": None, "two_card_combos": True, "mass_land_denial": True,
        "expect": "Victory over everything; games can end on any turn. Includes cEDH."},
}

FAST_MANA = "Permanent Fast Mana"

# The 59 Game Changers by the panel's five categories (one category each, as
# the article sorts them; Tainted Pact is "both a tutor and a combo piece").
GAME_CHANGERS = {
    "Disruption": [
        "Aura Shards", "Braids, Cabal Minion", "Cyclonic Rift", "Drannith Magistrate", "Farewell",
        "Fierce Guardianship", "Force of Will", "Glacial Chasm", "Grand Arbiter Augustin IV", "Humility",
        "Narset, Parter of Veils", "Notion Thief", "Opposition Agent", "Orcish Bowmasters",
        "Teferi's Protection", "Tergrid, God of Fright", "The Tabernacle at Pendrell Vale",
    ],
    "Tutors": [
        "Crop Rotation", "Demonic Consultation", "Demonic Tutor", "Enlightened Tutor", "Entomb", "Gamble",
        "Gifts Ungiven", "Imperial Seal", "Intuition", "Mystical Tutor", "Natural Order",
        "Survival of the Fittest", "Tainted Pact", "Vampiric Tutor", "Worldly Tutor",
    ],
    "Resource Advantage": [
        "Bolas's Citadel", "Field of the Dead", "Griselbrand", "Jeska's Will", "Mana Drain", "Necropotence",
        "Rhystic Study", "Seedborn Muse", "Smothering Tithe", "Sylvan Primordial", "The One Ring",
    ],
    FAST_MANA: [
        "Ancient Tomb", "Chrome Mox", "Gaea's Cradle", "Gemstone Caverns", "Grim Monolith",
        "Lion's Eye Diamond", "Mana Vault", "Mishra's Workshop", "Mox Amber", "Mox Diamond", "Mox Opal",
        "Serra's Sanctum",
    ],
    "Combo Pieces": ["Ad Nauseam", "Displacer Kitten", "Thassa's Oracle", "Underworld Breach"],
}

# Taken off the list on UPDATED. Scryfall may still flag them for a while.
REMOVED = ["Biorhythm", "Coalition Victory", "Consecrated Sphinx", "Panoptic Mirror"]


def _k(name):
    """Lower-case front face: "Tergrid, God of Fright // Tergrid's Lantern" -> "tergrid, god of fright"."""
    return name.split(" // ")[0].strip().lower()


_CATEGORY = {_k(n): cat for cat, names in GAME_CHANGERS.items() for n in names}
_REMOVED = {_k(n) for n in REMOVED}
assert len(_CATEGORY) == sum(map(len, GAME_CHANGERS.values())) == 59, "a Game Changer is listed twice"


def category(name):
    """The card's Game Changer category, or None (not listed here)."""
    return _CATEGORY.get(_k(name))


def is_game_changer(name, scryfall_flag=False):
    """Listed here, or flagged by Scryfall and not removed on UPDATED."""
    k = _k(name)
    return k in _CATEGORY or (bool(scryfall_flag) and k not in _REMOVED)


def label(n):
    return f"Bracket {n} ({BRACKETS[n]['name']})"


def _count(n, word):
    return {0: "no", 1: "one", 2: "two", 3: "three", 6: "six"}.get(n, str(n)) + " " + word


def rule(n):
    """One sentence stating bracket n's card rules, for pages and notes."""
    r = BRACKETS[n]
    if r["game_changers"] is None:
        return f"{label(n)} has no deck restrictions."
    gc = "no Game Changers" if r["game_changers"] == 0 else "up to " + _count(r["game_changers"], "Game Changers")
    if r["game_changers"] and r["fast_mana"] == 0:
        gc += f", none from the {FAST_MANA} category"
    elif r["game_changers"] and r["fast_mana"]:
        gc += f" (at most {_count(r['fast_mana'], 'from')} {FAST_MANA})"
    parts = [gc]
    if r["extra_turns"] is not None:
        parts.append("no intent to take more than one extra turn (at most one extra-turn card)")
    if not r["two_card_combos"]:
        parts.append("no two-card combos that loop, lock or win")
    if not r["mass_land_denial"]:
        parts.append("no mass land denial")
    setup = f" Around {r['setup_turns']} turns of setup before losing." if r["setup_turns"] else ""
    return f"{label(n)}: {', '.join(parts[:-1])} and {parts[-1]}.{setup}"


# ---------------------------------------------------------------- rules text

EXTRA_TURN = re.compile(r"\btakes? (?:an|one|two|three|\w+) extra turns?\b|\bextra turns? after this one\b")
MASS_LAND_DENIAL = re.compile(
    r"\b(?:destroy|exile|return) all [^.]*\blands\b"                 # Armageddon, Jokulhaups, Sunder
    r"|\beach (?:player|opponent) sacrifices (?:\w+ )?lands\b"        # Wildfire, Tectonic Break
    r"|\bsacrifices? all (?:other )?lands\b"
    r"|\bchooses [^.]*\blands?\b[^.]*then sacrifices (?:the rest|each)"  # Planetary Annihilation, Cataclysm
    r"|\blands? (?:don't|do not|doesn't) untap\b"                     # Back to Basics
    r"|\bcan't untap more than\b"                                    # Winter Orb, Static Orb
    r"|\bnonbasic lands are \w+")                                    # Blood Moon


def assess(names, text=None, scryfall_flag=None, combos=None, unintended=()):
    """What in a deck (a list of card names, commander included) the bracket rules look at.

    text(name) -> oracle text (for extra turns and mass land denial; skipped when None),
    scryfall_flag(name) -> Scryfall's game_changer flag, combos: Commander Spellbook
    combos fully in the deck (tools/combos.py; None = not checked), unintended: the
    deck file's unintended combos (see unintended()), kept out of the bracket count.
    """
    names = list(dict.fromkeys(names))
    flag = scryfall_flag or (lambda n: False)
    gcs = [n for n in names if is_game_changer(n, flag(n))]
    out = {
        "game_changers": [(n, category(n) or "not categorised") for n in gcs],
        "fast_mana": [n for n in gcs if category(n) == FAST_MANA],
        "extra_turns": [], "mass_land_denial": [],
        "two_card_combos": None if combos is None else [c for c in combos if c["pieces"] <= 2],
        "other_combos": None if combos is None else [c for c in combos if c["pieces"] > 2],
        "unintended_combos": [],
    }
    keep = [frozenset(map(_k, u["cards"])) for u in unintended]
    if out["two_card_combos"]:
        out["unintended_combos"] = [c for c in out["two_card_combos"] if frozenset(map(_k, c["cards"])) in keep]
        out["two_card_combos"] = [c for c in out["two_card_combos"] if c not in out["unintended_combos"]]
    if text:
        for n in names:
            t = (text(n) or "").lower()
            if EXTRA_TURN.search(t):
                out["extra_turns"].append(n)
            if MASS_LAND_DENIAL.search(t):
                out["mass_land_denial"].append(n)
    out["floor"] = floor(out)
    return out


def combo_name(c):
    return " + ".join(c["cards"] + c.get("requires", []))


def problems(a, n):
    """What in assessment `a` bracket n doesn't allow (empty: the cards fit bracket n).
    Mass land denial is left out: it is matched from text and needs a person's call."""
    r, out = BRACKETS[n], []
    gc = [g for g, _ in a["game_changers"]]
    if r["game_changers"] is not None and len(gc) > r["game_changers"]:
        allows = f"up to {r['game_changers']}" if r["game_changers"] else "none"
        out.append(f"{len(gc)} Game Changer(s) ({', '.join(gc)}); bracket {n} allows {allows}")
    if r["game_changers"] and r["fast_mana"] is not None and len(a["fast_mana"]) > r["fast_mana"]:
        allows = f"up to {r['fast_mana']}" if r["fast_mana"] else "none"
        out.append(f"{len(a['fast_mana'])} {FAST_MANA} Game Changer(s) ({', '.join(a['fast_mana'])}); "
                   f"bracket {n} allows {allows}")
    if r["extra_turns"] is not None and len(a["extra_turns"]) > r["extra_turns"]:
        out.append(f"{len(a['extra_turns'])} extra-turn cards ({', '.join(a['extra_turns'])}); "
                   f"bracket {n} allows no intent to take more than one extra turn")
    if not r["two_card_combos"] and a["two_card_combos"]:
        out.append(f"two-card combo(s): {'; '.join(combo_name(c) for c in a['two_card_combos'])}; "
                   f"bracket {n} allows none")
    return out


def floor(a):
    """The lowest bracket whose card rules the deck meets (1 or 2 is then a matter of intent)."""
    return next(n for n in sorted(BRACKETS) if not problems(a, n))


def summary(a):
    """One line: Game Changers with categories, fast mana, extra turns, combos."""
    gc = ", ".join(f"{n} [{c}]" for n, c in a["game_changers"]) or "none"
    bits = [f"Game Changers {len(a['game_changers'])}: {gc}"]
    if a["extra_turns"]:
        bits.append(f"extra-turn cards: {', '.join(a['extra_turns'])}")
    if a["two_card_combos"] is None:
        bits.append("combos not checked")
    else:
        bits.append(f"two-card combos: {len(a['two_card_combos'])}, larger combos: {len(a['other_combos'])}")
        if a["unintended_combos"]:
            bits.append("unintended (deck file): " + "; ".join(combo_name(c) for c in a["unintended_combos"]))
    return " · ".join(bits)


def declared(deck_path):
    """The bracket a deck file declares in its `- **Bracket:** 3 (…)` line, or None."""
    m = re.search(r"^- \*\*Bracket:\*\*\s*(\d)", Path(deck_path).read_text(), re.M)
    return int(m.group(1)) if m else None


def unintended(deck_path):
    """The deck file's `- **Unintended combos:** A + B (note); C + D` line as
    [{"cards": [A, B], "note": note}], or []."""
    m = re.search(r"^- \*\*Unintended combos:\*\*\s*(.+)$", Path(deck_path).read_text(), re.M)
    out = []
    for item in (m.group(1).split(";") if m else []):
        im = re.match(r"\s*(.+?)\s*(?:\((.*)\))?\s*$", item)
        if im and "+" in im.group(1):
            out.append({"cards": [c.strip() for c in im.group(1).split(" + ")], "note": (im.group(2) or "").strip()})
    return out


def stale_unintended(a, listed):
    """Listed unintended combos that aren't in the deck's combos any more (only when combos were checked)."""
    if a["two_card_combos"] is None:
        return []
    found = {frozenset(map(_k, c["cards"])) for c in a["unintended_combos"]}
    return [u for u in listed if frozenset(map(_k, u["cards"])) not in found]


def scryfall_mismatch(cards):
    """Compare Scryfall's flags in a card index ({key: entry}) with this file.
    Returns (lagging, unknown): `lagging` are names where Scryfall hasn't caught up
    with UPDATED yet; `unknown` are names Scryfall flags that this file doesn't
    know, which means a newer update: add them to GAME_CHANGERS."""
    flagged = {_k(e["name"]): e["name"] for e in cards.values() if e.get("scryfall_game_changer", e.get("game_changer"))}
    known = {_k(e["name"]) for e in cards.values()}
    lagging = sorted([flagged[k] for k in flagged if k in _REMOVED]
                     + [n for cat in GAME_CHANGERS.values() for n in cat if _k(n) not in flagged and _k(n) in known])
    unknown = sorted(flagged[k] for k in flagged if k not in _CATEGORY and k not in _REMOVED)
    return lagging, unknown


def overlay(cards):
    """Apply this file to a card index in place: `game_changer` follows is_game_changer()
    and `gc_category` is added. Scryfall's own flag is kept as `scryfall_game_changer`."""
    for e in {id(e): e for e in cards.values()}.values():
        if "scryfall_game_changer" not in e:
            e["scryfall_game_changer"] = bool(e.get("game_changer"))
        e["game_changer"] = is_game_changer(e["name"], e["scryfall_game_changer"])
        e["gc_category"] = (category(e["name"]) or "not categorised") if e["game_changer"] else None
    return cards


def main():
    if len(sys.argv) < 2:
        print(f"Commander Brackets as of {UPDATED} ({SOURCE})\n")
        for n in BRACKETS:
            print(f"  {rule(n)}\n    {BRACKETS[n]['expect']}")
        print()
        for cat, names in GAME_CHANGERS.items():
            print(f"  {cat} ({len(names)}): {', '.join(names)}")
        print(f"\n  Removed on {UPDATED}: {', '.join(REMOVED)}")
        return
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from build_comparison import parse_deck  # noqa: E402
    from combos import find as find_combos  # noqa: E402
    from decks import load_deck  # noqa: E402
    for path in sys.argv[1:]:
        deck = load_deck(path)
        if not (deck.format and deck.format.brackets):
            print(f"{path}: {deck.format_name} deck, no bracket (Commander Brackets are for Commander); "
                  f"tools/check_inventory.py checks its format's rules")
            continue
        commanders, cards = parse_deck(path)
        names = commanders + [n for _, n in cards]
        listed = unintended(path)
        a = assess(names, combos=find_combos(commanders, cards), unintended=listed)
        want = declared(path)
        print(f"{path}: declares {label(want) if want else 'no bracket'}; the cards fit {label(a['floor'])} or higher")
        print(f"  {summary(a)}")
        for c in (a["two_card_combos"] or []) + (a["other_combos"] or []):
            print(f"  combo: {combo_name(c)} -> {', '.join(c['produces'][:3])}")
        for p in problems(a, want) if want else []:
            print(f"  ! {p}")
        for u in listed:
            gone = u in stale_unintended(a, listed)
            print(f"  {'~' if gone else '='} unintended combo {' + '.join(u['cards'])}"
                  + (": no longer in the deck, remove it from the deck file" if gone else f" ({u['note']})" if u["note"] else ""))
        print("  (extra turns and mass land denial need rules text: tools/verify_comparison.py checks them)")


if __name__ == "__main__":
    main()
