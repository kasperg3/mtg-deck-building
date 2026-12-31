#!/usr/bin/env python3
"""Tests for the deck model and the location rules. Run: python3 tools/test_inventory.py

They build small decks and inventories in a temp folder, so they need no card
data and don't read the real decks.
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inventory  # noqa: E402
from decks import all_decks, check_deck, load_deck  # noqa: E402

LOOSE = inventory.LOOSE


def deck_text(title, fmt, zone, cards, extra=""):
    lines = [f"# {title}", "", f"- **Format:** {fmt}", extra, ""]
    for sec, names in zone.items():
        lines += [f"## {sec} ({len(names)})", *[f"1 {n}" for n in names], ""]
    lines += [f"## Cards ({sum(q for q, _ in cards)})", *[f"{q} {n}" for q, n in cards], "", "## Changelog", "- 1 Not A Card"]
    return "\n".join(lines)


def row(count, name, location, notes="", source="Bulk"):
    return {"Count": count, "Name": name, "Set": "", "Location": location, "Source": source, "Acquired": "", "Notes": notes}


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def deck(self, slug, text):
        (self.dir / f"{slug}.md").write_text(text)

    def two_decks(self):
        """Alpha (Commander) and Beta (Oathbreaker) both list Shared Card; there is one copy of it."""
        self.deck("alpha", deck_text("Alpha", "Commander · 100 cards", {"Commander": ["Alpha Boss"]},
                                     [(1, "Shared Card"), (1, "Alpha Only"), (97, "Forest")]))
        self.deck("beta", deck_text("Beta", "Oathbreaker · 60 cards", {"Oathbreaker": ["Beta Walker"],
                                                                       "Signature Spell": ["Beta Spell"]},
                                    [(1, "Shared Card"), (1, "Beta Only"), (56, "Forest")]))
        return all_decks(self.dir)

    def where(self, rows, name):
        return {r["Location"]: r["Count"] for r in rows if r["Name"] == name}


class DeckModel(Case):
    def test_formats_and_command_zone(self):
        alpha, beta = self.two_decks()
        self.assertEqual((alpha.format.name, alpha.size, alpha.commanders), ("Commander", 100, ["Alpha Boss"]))
        self.assertEqual((beta.format.name, beta.size), ("Oathbreaker", 60))
        self.assertEqual(beta.commanders, ["Beta Walker", "Beta Spell"])
        self.assertEqual(beta.leaders, ["Beta Walker"])
        self.assertEqual(check_deck(alpha) + check_deck(beta), [])
        self.assertIsNone(beta.precon)

    def test_no_format_line_means_commander(self):
        self.deck("old", "# Old\n\n- **Commander:** Boss\n\n## Commander (1)\n1 Boss\n\n## Lands (99)\n99 Forest\n")
        self.assertEqual(check_deck(load_deck(self.dir / "old.md")), [])

    def test_size_copies_and_zone_are_checked(self):
        self.deck("bad", deck_text("Bad", "Oathbreaker · 60 cards", {"Oathbreaker": ["Walker"]},
                                   [(2, "Twice"), (55, "Island")]))
        problems = " | ".join(check_deck(load_deck(self.dir / "bad.md")))
        self.assertIn("58 cards; Oathbreaker needs exactly 60", problems)
        self.assertIn("2x Twice", problems)
        self.assertIn("0 cards under 'Signature Spell'", problems)

    def test_unknown_format(self):
        self.deck("x", deck_text("X", "Canadian Lowlander", {}, [(60, "Island")]))
        self.assertIn("is not one of", check_deck(load_deck(self.dir / "x.md"))[0])

    def test_constructed_allows_four_and_a_sideboard(self):
        self.deck("m", "# M\n\n- **Format:** Modern\n\n## Spells (36)\n4 Bolt\n32 Other A\n\n## Lands (24)\n24 Mountain\n"
                       "\n## Sideboard (15)\n3 Bolt\n12 Other B\n")
        d = load_deck(self.dir / "m.md")
        self.assertEqual((d.size, sum(q for q, _ in d.side)), (60, 15))
        problems = " | ".join(check_deck(d))
        self.assertIn("7x Bolt", problems)          # main deck and sideboard count together
        self.assertIn("32x Other A", problems)

    def test_card_data_rules(self):
        _, beta = self.two_decks()
        cards = {n.lower(): {"type_line": t, "color_identity": ci, "legalities": {"oathbreaker": leg}}
                 for n, t, ci, leg in [("Beta Walker", "Legendary Creature — Elf", ["G"], "legal"),
                                       ("Beta Spell", "Artifact", [], "legal"),
                                       ("Shared Card", "Instant", ["U"], "legal"),
                                       ("Beta Only", "Artifact", [], "banned"),
                                       ("Forest", "Basic Land — Forest", ["G"], "legal")]}
        problems = " | ".join(check_deck(beta, cards))
        self.assertIn("Beta Walker is under 'Oathbreaker' but is not Planeswalker", problems)
        self.assertIn("Beta Spell is under 'Signature Spell' but is not Instant or Sorcery", problems)
        self.assertIn("Shared Card is U, outside the deck's colour identity (G)", problems)
        self.assertIn("Beta Only is banned in Oathbreaker", problems)


class Locations(Case):
    def stock(self):
        return [row(1, "Alpha Boss", "Alpha"), row(1, "Shared Card", "Alpha"), row(1, "Alpha Only", "Alpha"),
                row(97, "Forest", "Alpha"), row(1, "Beta Walker", LOOSE), row(1, "Beta Spell", LOOSE),
                row(1, "Beta Only", LOOSE), row(60, "Forest", LOOSE)]

    def test_a_shared_card_stays_where_it_is(self):
        decks, rows = self.two_decks(), self.stock()
        inventory.settle(rows, decks)
        self.assertEqual(self.where(rows, "Shared Card"), {"Alpha": 1})          # not pulled out of Alpha
        self.assertEqual(self.where(rows, "Beta Only"), {"Beta": 1})             # loose copies go where they're listed
        self.assertEqual(self.where(rows, "Forest"), {"Alpha": 97, "Beta": 56, LOOSE: 4})
        state = inventory.survey(rows, decks)
        self.assertEqual(state["Beta"]["away"], [("Shared Card", 1, {"Alpha": 1})])
        self.assertEqual(state["Beta"]["unowned"], [])
        self.assertEqual(inventory.shared(decks, rows), [("Shared Card", 1, ["Alpha", "Beta"])])
        self.assertEqual(inventory.settle(rows, decks), [])                      # settled: nothing more to move

    def test_the_total_never_changes(self):
        decks, rows = self.two_decks(), self.stock()
        before = inventory.owned(rows)
        inventory.settle(rows, decks)
        inventory.settle(rows, decks, assemble=decks[1])
        inventory.settle(rows, decks, assemble=decks[0])
        self.assertEqual(inventory.owned(rows), before)

    def test_assemble_takes_from_the_other_box(self):
        decks, rows = self.two_decks(), self.stock()
        inventory.settle(rows, decks)
        moves = inventory.settle(rows, decks, assemble=decks[1])
        self.assertEqual(moves, [(1, "Shared Card", "Alpha", "Beta")])
        state = inventory.survey(rows, decks)
        self.assertEqual(state["Alpha"]["away"], [("Shared Card", 1, {"Beta": 1})])
        self.assertEqual(state["Beta"]["away"], [])
        self.assertEqual(inventory.lends(state), {"Beta": {"Alpha": 1}})

    def test_a_second_copy_ends_the_sharing(self):
        decks, rows = self.two_decks(), self.stock() + [row(1, "Shared Card", LOOSE, notes="for Beta")]
        inventory.settle(rows, decks)
        self.assertEqual(self.where(rows, "Shared Card"), {"Alpha": 1, "Beta": 1})
        self.assertEqual(inventory.shared(decks, rows), [])

    def test_a_card_cut_from_a_list_goes_loose(self):
        decks, rows = self.two_decks(), self.stock() + [row(1, "Cut Card", "Alpha")]
        moves = inventory.settle(rows, decks)
        self.assertIn((1, "Cut Card", "Alpha", LOOSE), moves)

    def test_an_unowned_card_is_reported_unless_it_is_a_proxy(self):
        self.two_decks()
        rows = [r for r in self.stock() if r["Name"] != "Beta Only"]
        decks = all_decks(self.dir)
        self.assertEqual(inventory.survey(rows, decks)["Beta"]["unowned"], [("Beta Only", 1)])
        self.deck("beta", (self.dir / "beta.md").read_text().replace("- **Format:**", "- **Proxies:** Beta Only\n- **Format:**"))
        decks = all_decks(self.dir)
        state = inventory.survey(rows, decks)["Beta"]
        self.assertEqual((state["unowned"], state["proxies"]), ([], ["Beta Only"]))

    def test_unknown_location(self):
        decks = self.two_decks()
        self.assertEqual(inventory.unknown_locations(self.stock() + [row(1, "X", "Gamma")], decks), ["Gamma"])

    def test_save_and_load_round_trip(self):
        decks, rows = self.two_decks(), self.stock()
        inventory.settle(rows, decks)
        path = self.dir / "inv.csv"
        saved = inventory.save(rows, decks, path)
        self.assertEqual(inventory.at(inventory.load(path)), inventory.at(saved))
        self.assertEqual(path.read_text().splitlines()[0], ",".join(inventory.FIELDS))
        # one stack in three places is three rows, the deck boxes first and Loose last
        self.assertEqual([r["Location"] for r in saved if r["Name"] == "Forest"], ["Alpha", "Beta", LOOSE])

    def test_old_deck_column_is_read_as_location(self):
        path = self.dir / "old.csv"
        path.write_text("Count,Name,Set,Deck,Source,Acquired,Notes\r\n2,Forest,,,Bulk,,\r\n1,Boss,,Alpha,Bulk,,\r\n")
        self.assertEqual(inventory.at(inventory.load(path)), {LOOSE: {"forest": 2}, "Alpha": {"boss": 1}})


class RealData(unittest.TestCase):
    def test_the_repo_passes_its_own_file_rules(self):
        decks = all_decks()
        rows = inventory.load()
        self.assertEqual(inventory.unknown_locations(rows, decks), [])
        self.assertEqual(inventory.settle([dict(r) for r in rows], decks), [])
        for d in decks:
            self.assertEqual(check_deck(d), [], d.title)


if __name__ == "__main__":
    unittest.main()
