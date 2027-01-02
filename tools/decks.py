#!/usr/bin/env python3
"""Deck files and the formats they can be in. Every other tool reads decks through this.

A deck file is the list of cards the deck holds. The copies themselves are in
inventory.csv, whose Location column names the deck (tools/inventory.py): a
copy is in one place, so a card is on two lists only when there are two copies.

A deck file (decks/<slug>.md) is:

    # <Deck name>

    - **Format:** Oathbreaker · 60 cards       (which FORMATS entry applies; Commander when absent)
    - **Colour identity:** White / Blue / Green (Bant)
    - **Product:** …                            (only for a deck that started as a precon)
    - **Proxies:** Field of the Dead            (listed cards that are stand-ins, not owned copies; `;` between names)
    - …any other `- **Key:** value` line

    ## Commander (1)                            (the format's command zone sections)
    1 Card Name

    ## Creatures (24)                           (any other section is main deck)
    1 Card Name

    ## Sideboard (15)                           (not part of the deck size)
    ## Tokens / ## Changelog                    (not card lists)

decks/precon/<slug>.md, when it exists, is the stock list the deck started from.

Usage:
    python3 tools/decks.py                # every deck, with its format and size
    python3 tools/decks.py --formats      # the formats and their rules
"""

import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DECK_DIR = ROOT / "decks"

BASIC_LANDS = {"plains", "island", "swamp", "mountain", "forest", "wastes"}
COLOUR_NAMES = {"White": "W", "Blue": "U", "Black": "B", "Red": "R", "Green": "G"}
NOT_CARDS = {"tokens", "changelog"}          # sections that hold no card lines
SIDEBOARD = "sideboard"


def key(name):
    return name.strip().lower()


def is_basic_name(name):
    k = key(name)
    return k in BASIC_LANDS or (k.startswith("snow-covered ") and k[13:] in BASIC_LANDS)


# ---------------------------------------------------------------- formats

@dataclass(frozen=True)
class Format:
    """The deck-building rules of one format.

    `command` maps each command zone section to the (fewest, most) cards it may
    hold; `leaders` is the section whose cards set the deck's colour identity
    (None: the format has no colour identity rule). `legality` is the format's
    name in Scryfall's legalities. `types` says what a command zone card has to
    be, as words of which one must be on its type line.
    """
    name: str
    size: int
    exact: bool = True                 # exactly `size` cards, or at least that many
    copies: int = 1                    # most copies of a card that isn't a basic land
    command: dict = field(default_factory=dict)
    leaders: str | None = None
    sideboard: int = 0
    legality: str | None = None
    brackets: bool = False             # Commander Brackets and Game Changers apply
    types: dict = field(default_factory=dict)
    paired: tuple | None = None        # two sections that must hold the same number of cards
    life: int = 20
    note: str = ""

    def summary(self):
        """The rules in a few words, for a deck page: "60 cards, one of each, 20 life"."""
        return (f"{'' if self.exact else 'at least '}{self.size} cards, "
                f"{'one of each' if self.copies == 1 else f'up to {self.copies} of each'}, {self.life} life")

    def rule(self):
        size = f"{'exactly' if self.exact else 'at least'} {self.size} cards"
        copies = "one of each card" if self.copies == 1 else f"up to {self.copies} of each card"
        zone = ", ".join(f"{lo if lo == hi else f'{lo}-{hi}'} {sec}" for sec, (lo, hi) in self.command.items())
        side = f", sideboard up to {self.sideboard}" if self.sideboard else ""
        return (f"{size} ({copies}, any number of basic lands){side}"
                + (f"; command zone: {zone}" if zone else "") + f"; {self.life} life")


def _constructed(name, legality):
    return Format(name, 60, exact=False, copies=4, sideboard=15, legality=legality)


FORMATS = {f.name.lower(): f for f in (
    Format("Commander", 100, command={"Commander": (1, 2)}, leaders="Commander", legality="commander",
           brackets=True, life=40, note="Two commanders only with partner, a Background and the like."),
    Format("Oathbreaker", 60, command={"Oathbreaker": (1, 2), "Signature Spell": (1, 2)}, leaders="Oathbreaker",
           legality="oathbreaker", types={"Oathbreaker": ("Planeswalker",), "Signature Spell": ("Instant", "Sorcery")},
           paired=("Oathbreaker", "Signature Spell"),
           note="The Oathbreaker is a planeswalker and sets the colour identity; the Signature Spell is an instant or "
                "sorcery inside it. One Signature Spell for each Oathbreaker; two Oathbreakers only with partner."),
    Format("Brawl", 100, command={"Commander": (1, 2)}, leaders="Commander", legality="brawl", life=25),
    Format("Standard Brawl", 60, command={"Commander": (1, 1)}, leaders="Commander", legality="standardbrawl", life=25),
    Format("Pauper Commander", 100, command={"Commander": (1, 2)}, leaders="Commander", legality="paupercommander",
           life=30),
    _constructed("Standard", "standard"), _constructed("Pioneer", "pioneer"), _constructed("Modern", "modern"),
    _constructed("Legacy", "legacy"), _constructed("Vintage", "vintage"), _constructed("Pauper", "pauper"),
)}
DEFAULT_FORMAT = "commander"
COMMAND_SECTIONS = {key(sec) for f in FORMATS.values() for sec in f.command}
LEGALITIES = sorted({f.legality for f in FORMATS.values() if f.legality})


# ---------------------------------------------------------------- deck files

def changelog_mentions(text, name):
    """Where a deck file's changelog names `name`, oldest first: [(day, cut, words)].

    A card that isn't on the list but is named there was cut (`cut`: the entry has it after a minus sign), or
    weighed and left out. `words` is the entry around the name, for a reader to see which."""
    if "## Changelog" not in text:
        return []
    found, day = [], None
    want = re.compile(r"(?<![\w'’])" + re.escape(name) + r"(?![\w'’])", re.I)
    for ln in text.split("## Changelog", 1)[1].splitlines():
        m = re.match(r"- (\d{4}-\d{2}-\d{2})", ln)
        if m:
            day = m.group(1)
        elif ln.startswith("## "):
            break
        for hit in want.finditer(ln) if day else []:
            a, b = max(0, hit.start() - 90), min(len(ln), hit.end() + 150)
            words = ("…" if a else "") + ln[a:b].strip() + ("…" if b < len(ln) else "")
            lead = ln[:hit.start()]
            listed = lead.rfind("Out:")             # "Out: A, B, C (why)": a list runs until its first bracket
            cut = lead.rstrip().endswith("−") or listed >= 0 and "(" not in lead[listed:] and "In:" not in lead[listed:]
            found.append((day, cut, words))
    return found


def changelog_dates(text, name):
    """The days on which a deck file's changelog names `name`, oldest first."""
    return list(dict.fromkeys(day for day, _, _ in changelog_mentions(text, name)))


def was_in(text, name):
    """"cut 2027-01-01" or "named in its changelog 2027-01-01" for a card the deck's changelog knows, else ""."""
    hits = changelog_mentions(text, name)
    cuts = [day for day, cut, _ in hits if cut]
    return f"cut {cuts[-1]}" if cuts else f"named in its changelog {hits[-1][0]}" if hits else ""


@dataclass
class Deck:
    path: Path
    title: str
    meta: dict
    sections: list            # [(heading, declared count or None, [(qty, name)])] for every card section, in file order
    format: Format | None     # None: the file names a format FORMATS doesn't have
    format_name: str

    @property
    def slug(self):
        return self.path.stem

    def _in(self, want):
        return [(sec, q, n) for sec, _, items in self.sections if want(key(sec)) for q, n in items]

    @property
    def command(self):
        """[(section, name)] for the command zone, in file order."""
        return [(sec, n) for sec, _, n in self._in(lambda s: s in COMMAND_SECTIONS)]

    @property
    def commanders(self):
        """Every card in the command zone (a commander, or an Oathbreaker and its Signature Spell)."""
        return [n for _, n in self.command]

    @property
    def leaders(self):
        """The cards the deck is built around and whose colours it may use."""
        want = key(self.format.leaders) if self.format and self.format.leaders else None
        return [n for sec, n in self.command if key(sec) == want] if want else []

    @property
    def main(self):
        return [(q, n) for _, q, n in self._in(lambda s: s not in COMMAND_SECTIONS and s != SIDEBOARD)]

    @property
    def side(self):
        return [(q, n) for _, q, n in self._in(lambda s: s == SIDEBOARD)]

    @property
    def size(self):
        """Cards that count towards the format's deck size: command zone plus main deck."""
        return len(self.commanders) + sum(q for q, _ in self.main)

    def needs(self):
        """({key: copies}, {key: name}) for every card the deck holds, sideboard included."""
        need, names = Counter(), {}
        for _, _, items in self.sections:
            for q, n in items:
                need[key(n)] += q
                names.setdefault(key(n), n)
        return need, names

    @property
    def proxies(self):
        """Cards on the list that are stand-ins, not owned copies (the `Proxies` header line)."""
        return {key(n) for n in self.meta.get("Proxies", "").split(";") if n.strip()}

    @property
    def precon(self):
        """The stock list the deck started from, or None for a deck that wasn't a precon."""
        if self.path.parent.name == "precon":
            return None
        p = self.path.parent / "precon" / self.path.name
        return p if p.exists() else None

    @property
    def colours(self):
        """The declared colour identity as letters in WUBRG order."""
        found = [COLOUR_NAMES[w] for w in re.findall("|".join(COLOUR_NAMES), self.meta.get("Colour identity", ""))]
        return sorted(set(found), key="WUBRG".index)


def load_deck(path):
    path = Path(path)
    lines = path.read_text().splitlines()
    title = re.sub(r"^#\s*", "", lines[0]).strip() if lines and lines[0].startswith("#") else path.stem
    meta, sections, current, in_header = {}, [], None, True
    for line in lines[1:]:
        if line.startswith("## "):
            m = re.match(r"##\s+(.+?)\s*(?:\((\d+)\))?\s*$", line)
            heading, count = m.group(1), int(m.group(2)) if m.group(2) else None
            in_header, current = False, None
            if key(heading) not in NOT_CARDS:
                current = []
                sections.append((heading, count, current))
        elif in_header:
            m = re.match(r"- \*\*(.+?):\*\*\s*(.*)", line)
            if m:
                meta[m.group(1)] = m.group(2).strip()
        elif current is not None:
            m = re.match(r"^(\d+)\s+(.+?)\s*$", line)
            if m:
                current.append((int(m.group(1)), m.group(2)))
    declared = re.split(r"\s*[·(,]", meta.get("Format", ""))[0].strip()
    fmt = FORMATS.get(key(declared) if declared else DEFAULT_FORMAT)
    return Deck(path, title, meta, sections, fmt, declared or FORMATS[DEFAULT_FORMAT].name)


def all_decks(deck_dir=DECK_DIR):
    """Every deck in decks/, in file order (which is the order the tools and the site list them in)."""
    return [load_deck(p) for p in sorted(Path(deck_dir).glob("*.md"))]


def find_deck(name, decks):
    """The deck called `name` (its title, its file name or a path to it), or None.

    A path to a deck file outside decks/ is read too: a draft of a deck that isn't built yet."""
    k = key(Path(name).stem if name.endswith(".md") else name)
    found = next((d for d in decks if k in (key(d.title), key(d.slug))), None)
    if found is None and name.endswith(".md") and Path(name).is_file():
        return load_deck(Path(name).resolve())
    return found


# ---------------------------------------------------------------- rules

def colour_text(letters):
    return "".join(sorted(letters, key="WUBRG".index)) or "colourless"


def check_deck(deck, cards=None):
    """What is wrong with a deck's list under its format's rules, as sentences.

    Size, copies and the command zone are checked from the file alone. With a
    card index (`cards`: {key: entry with color_identity, legalities and
    type_line}) colour identity, format legality and the types the command
    zone asks for are checked too.
    """
    f, out = deck.format, []
    if f is None:
        return [f"format '{deck.format_name}' is not one of: {', '.join(x.name for x in FORMATS.values())}"]
    for heading, count, items in deck.sections:
        n = sum(q for q, _ in items)
        if count is not None and count != n:
            out.append(f"section '{heading}' says ({count}) but lists {n} cards")
    if deck.size != f.size and (f.exact or deck.size < f.size):
        out.append(f"{deck.size} cards; {f.name} needs {'exactly' if f.exact else 'at least'} {f.size}")
    side = sum(q for q, _ in deck.side)
    if side > f.sideboard:
        out.append(f"sideboard of {side}; {f.name} allows {f.sideboard or 'none'}")
    need, names = deck.needs()
    for k, q in need.items():
        if q > f.copies and not is_basic_name(k):
            out.append(f"{q}x {names[k]}; {f.name} allows {f.copies}")
    in_zone = Counter(key(sec) for sec, _ in deck.command)
    for sec, (lo, hi) in f.command.items():
        n = in_zone.get(key(sec), 0)
        if not lo <= n <= hi:
            out.append(f"{n} cards under '{sec}'; {f.name} needs {lo if lo == hi else f'{lo} to {hi}'}")
    for sec in in_zone:
        if sec not in {key(s) for s in f.command}:
            out.append(f"a '{sec.title()}' section, which {f.name} doesn't have")
    if f.paired and in_zone.get(key(f.paired[0]), 0) != in_zone.get(key(f.paired[1]), 0):
        out.append(f"{f.paired[0]} and {f.paired[1]} must hold the same number of cards")
    if cards is None:
        return out

    def info(name):
        return cards.get(key(name)) or {}

    unknown = [names[k] for k in need if not info(names[k])]
    if unknown:
        out.append("not found on Scryfall, so not checked: " + ", ".join(sorted(unknown)))
    for sec, name in deck.command:
        want = next((v for s, v in f.types.items() if key(s) == key(sec)), None)
        front = info(name).get("type_line", "").split("//")[0]
        if want and info(name) and not any(w in front for w in want):
            out.append(f"{name} is under '{sec}' but is not {' or '.join(want)} ({front.strip()})")
    if f.leaders and deck.leaders:
        identity = set().union(*(info(n).get("color_identity") or [] for n in deck.leaders))
        for k in need:
            extra = set(info(names[k]).get("color_identity") or []) - identity
            if extra:
                out.append(f"{names[k]} is {colour_text(extra)}, outside the deck's colour identity "
                           f"({colour_text(identity)})")
        if all(info(n) for n in deck.leaders) and deck.meta.get("Colour identity") and set(deck.colours) != identity:
            out.append(f"the Colour identity line says {colour_text(deck.colours)} but "
                       f"{' and '.join(deck.leaders)} make it {colour_text(identity)}")
    if f.legality:
        for k, q in need.items():
            status = (info(names[k]).get("legalities") or {}).get(f.legality)
            if status == "restricted" and q > 1:
                out.append(f"{q}x {names[k]}, which is restricted to one in {f.name}")
            elif status not in (None, "legal", "restricted"):
                out.append(f"{names[k]} is {status.replace('_', ' ')} in {f.name}")
    return out


def main():
    if "--formats" in sys.argv:
        for f in FORMATS.values():
            print(f"{f.name}: {f.rule()}" + (f"\n    {f.note}" if f.note else ""))
        return
    for d in all_decks():
        problems = check_deck(d)
        print(f"{d.path.relative_to(ROOT)}: {d.title} · {d.format_name} · {d.size} cards"
              + (f" + {sum(q for q, _ in d.side)} sideboard" if d.side else "")
              + ("" if d.precon else " · not a precon")
              + f" · {', '.join(d.leaders or d.commanders) or 'no command zone'}")
        for p in problems:
            print(f"  ! {p}")


if __name__ == "__main__":
    main()
