#!/usr/bin/env python3
"""Tests for the deck model, the location rules, the printings and the storage layout. Run: python3 tools/test_inventory.py

They build small decks and inventories in a temp folder, so they need no card
data and don't read the real decks.
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inventory  # noqa: E402
import add_cards  # noqa: E402
import printings  # noqa: E402
import storage  # noqa: E402
import deck_stats  # noqa: E402
import pool  # noqa: E402
import swap  # noqa: E402
from decks import all_decks, changelog_dates, check_deck, find_deck, load_deck, was_in  # noqa: E402

LOOSE = inventory.LOOSE


def deck_text(title, fmt, zone, cards, extra=""):
    lines = [f"# {title}", "", f"- **Format:** {fmt}", extra, ""]
    for sec, names in zone.items():
        lines += [f"## {sec} ({len(names)})", *[f"1 {n}" for n in names], ""]
    lines += [f"## Cards ({sum(q for q, _ in cards)})", *[f"{q} {n}" for q, n in cards], "", "## Changelog", "- 1 Not A Card"]
    return "\n".join(lines)


def row(count, name, location, notes="", source="Bulk", set_="", number=""):
    return {"Count": count, "Name": name, "Set": set_, "Number": number, "Location": location, "Source": source,
            "Acquired": "", "Notes": notes}


def printing(set_, n, traits=(), promo_types=(), finishes=("nonfoil", "foil")):
    return {"set": set_, "n": n, "id": f"{set_}{n}00".lower(), "back": 0, "img": 1, "eur": 1.0, "paper": 1,
            "traits": list(traits), "promo_types": list(promo_types), "finishes": list(finishes), "uri": f"u/{set_}/{n}"}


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

    def test_loose_copies_go_where_they_are_listed(self):
        decks, rows = self.two_decks(), self.stock()
        inventory.settle(rows, decks)
        self.assertEqual(self.where(rows, "Beta Only"), {"Beta": 1})
        self.assertEqual(self.where(rows, "Forest"), {"Alpha": 97, "Beta": 56, LOOSE: 4})
        self.assertEqual(inventory.settle(rows, decks), [])                      # settled: nothing more to move

    def test_one_copy_is_in_one_deck(self):
        decks, rows = self.two_decks(), self.stock()
        before = inventory.owned(rows)
        inventory.settle(rows, decks)
        self.assertEqual(self.where(rows, "Shared Card"), {"Alpha": 1})          # not taken out of Alpha
        state = inventory.survey(rows, decks)
        self.assertEqual(state["Alpha"]["missing"], [])
        self.assertEqual(state["Beta"]["missing"], [("Shared Card", 1, {"Alpha": 1})])
        self.assertEqual((state["Alpha"]["here"], state["Beta"]["here"]), (100, 59))
        self.assertEqual(inventory.owned(rows), before)                          # moving never changes the total

    def test_a_second_copy_lets_two_decks_list_a_card(self):
        decks, rows = self.two_decks(), self.stock() + [row(1, "Shared Card", LOOSE, notes="for Beta")]
        inventory.settle(rows, decks)
        self.assertEqual(self.where(rows, "Shared Card"), {"Alpha": 1, "Beta": 1})
        self.assertEqual(inventory.survey(rows, decks)["Beta"]["missing"], [])

    def test_the_precon_copy_stays_when_a_spare_leaves(self):
        decks = self.two_decks()
        rows = self.stock() + [row(1, "Alpha Only", "Alpha", source="Shop", set_="ZZZ")]
        rows[2]["Source"] = "Alpha precon"
        inventory.settle(rows, decks)
        self.assertEqual({r["Location"]: r["Source"] for r in rows if r["Name"] == "Alpha Only"},
                         {"Alpha": "Alpha precon", LOOSE: "Shop"})

    def test_a_card_cut_from_a_list_goes_loose(self):
        decks, rows = self.two_decks(), self.stock() + [row(1, "Cut Card", "Alpha")]
        moves = inventory.settle(rows, decks)
        self.assertIn((1, "Cut Card", "Alpha", LOOSE), moves)

    def test_an_unowned_card_is_reported_unless_it_is_a_proxy(self):
        self.two_decks()
        rows = [r for r in self.stock() if r["Name"] != "Beta Only"]
        decks = all_decks(self.dir)
        self.assertIn(("Beta Only", 1, {}), inventory.survey(rows, decks)["Beta"]["missing"])
        self.deck("beta", (self.dir / "beta.md").read_text().replace("- **Format:**", "- **Proxies:** Beta Only\n- **Format:**"))
        decks = all_decks(self.dir)
        state = inventory.survey(rows, decks)["Beta"]
        self.assertNotIn("Beta Only", [m[0] for m in state["missing"]])
        self.assertEqual(state["proxies"], ["Beta Only"])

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
        rows = inventory.load(path)
        self.assertEqual(inventory.at(rows), {LOOSE: {"forest": 2}, "Alpha": {"boss": 1}})
        self.assertEqual({r["Number"] for r in rows}, {""})            # the column a newer file has

    def test_two_versions_of_a_card_stay_two_rows(self):
        decks = self.two_decks()
        rows = self.stock() + [row(1, "Extra", LOOSE, set_="AAA", number="1"), row(1, "Extra", LOOSE, set_="AAA", number="2")]
        saved = inventory.save(rows, decks, self.dir / "inv.csv")
        self.assertEqual(sorted(r["Number"] for r in saved if r["Name"] == "Extra"), ["1", "2"])


class Printings(unittest.TestCase):
    INDEX = {"cards": {
        "one print": {"prints": [printing("AAA", "10")]},
        "variants": {"prints": [printing("AAA", "300", ["showcase"]), printing("AAA", "20"),
                                printing("AAA", "450", [], ["surgefoil"], ["foil"]), printing("BBB", "7", ["borderless"])]},
        "new card": {"partial": True, "prints": [printing("NEW", "1")]},
    }, "tokens": {"blood": {"prints": [printing("TAAA", "17")]}}}

    def resolve(self, name, set_="", number="", notes=""):
        p, status, _ = printings.resolve(row(1, name, LOOSE, notes=notes, set_=set_, number=number), self.INDEX)
        return (f"{p['set']} {p['n']}" if p else None), status

    def test_a_set_with_one_version_is_exact(self):
        self.assertEqual(self.resolve("One Print", "aaa"), ("AAA 10", printings.EXACT))

    def test_several_versions_take_the_regular_one(self):
        self.assertEqual(self.resolve("Variants", "AAA"), ("AAA 20", printings.REGULAR))

    def test_a_number_picks_the_version(self):
        self.assertEqual(self.resolve("Variants", "AAA", "300"), ("AAA 300", printings.EXACT))
        self.assertEqual(self.resolve("Variants", "AAA", "999"), (None, printings.NO_NUMBER))

    def test_notes_name_the_version(self):
        self.assertEqual(self.resolve("Variants", "AAA", notes="€2; showcase, NM"), ("AAA 300", printings.EXACT))
        self.assertEqual(self.resolve("Variants", "AAA", notes="surge foil"), ("AAA 450", printings.EXACT))

    def test_mistakes_and_gaps(self):
        self.assertEqual(self.resolve("One Print", "ZZZ"), (None, printings.NOT_IN_SET))
        self.assertEqual(self.resolve("One Print"), (None, printings.NO_SET))
        self.assertEqual(self.resolve("No Such Card", "AAA"), (None, printings.UNKNOWN))
        self.assertEqual(self.resolve("New Card", "OLD"), (None, printings.UNVERIFIED))   # newer than the bulk data
        self.assertEqual(self.resolve("Blood Token", "TAAA"), ("TAAA 17", printings.EXACT))

    def test_a_deck_shows_the_copy_in_its_box(self):
        rows = [row(1, "Variants", "Alpha", set_="BBB"), row(1, "Variants", "Beta", set_="AAA", number="300"),
                row(1, "One Print", "Alpha"), row(1, "One Print", LOOSE, set_="AAA")]
        show = lambda loc: {k: f"{p['set']} {p['n']}" for k, p in printings.chosen(rows, self.INDEX, location=loc).items()}  # noqa: E731
        self.assertEqual(show("Alpha"), {"variants": "BBB 7"})       # its One Print has no set: no other copy's picture
        self.assertEqual(show("Beta"), {"variants": "AAA 300", "one print": "AAA 10"})

    def test_pictures(self):
        p = printing("AAA", "10")
        self.assertEqual(printings.image(p), "https://cards.scryfall.io/normal/front/a/a/aaa1000.jpg")
        self.assertEqual(len(printings.images({**p, "back": 1})), 2)
        self.assertEqual(printings.describe(printing("AAA", "300", ["showcase", "inverted"])), "AAA 300, showcase")


LAYOUT = """# Storage
some words, and a `code` word that is not a divider

## Box 1 (holds 5)
- Alpha Set `AAA, PAAA`
- Singles `from Shop`

## Box 2
- Everything else `other`
- Tokens `tokens`
- Basic lands `basics`
"""


class Storage(unittest.TestCase):
    def setUp(self):
        self.boxes, self.problems = storage.parse(LAYOUT)
        self.index = {"cards": {"low": {"name": "Low", "prints": [printing("AAA", "7")]},
                                "high": {"name": "High", "prints": [printing("AAA", "12"), printing("AAA", "300", ["showcase"])]},
                                "promo": {"name": "Promo", "prints": [printing("PAAA", "1p")]},
                                "stranger": {"name": "Stranger", "prints": [printing("ZZZ", "4")]},
                                "forest": {"name": "Forest", "prints": [printing("AAA", "280")]}},
                      "tokens": {"blood": {"name": "Blood", "prints": [printing("TAAA", "3")]}}}

    def place(self, r):
        d, _ = storage.slot(r, self.boxes, self.index)
        return d and f"{d.box} / {d.name}"

    def test_the_file_is_boxes_and_dividers(self):
        self.assertEqual(self.problems, [])
        self.assertEqual([(b.name, b.capacity, [d.name for d in b.dividers]) for b in self.boxes],
                         [("Box 1", 5, ["Alpha Set", "Singles"]),
                          ("Box 2", storage.CAPACITY, ["Everything else", "Tokens", "Basic lands"])])
        self.assertEqual(self.boxes[0].dividers[1].holds, [("from", "Shop")])

    def test_a_card_goes_by_what_it_is_then_its_source_then_its_set(self):
        self.assertEqual(self.place(row(1, "Low", LOOSE, set_="AAA")), "Box 1 / Alpha Set")
        self.assertEqual(self.place(row(1, "Low", LOOSE, set_="AAA", source="Shop")), "Box 1 / Singles")
        self.assertEqual(self.place(row(1, "Forest", LOOSE, set_="AAA")), "Box 2 / Basic lands")
        self.assertEqual(self.place(row(1, "Forest", LOOSE, set_="AAA", source="Shop")), "Box 2 / Basic lands")
        self.assertEqual(self.place(row(1, "Blood Token", LOOSE, set_="TAAA")), "Box 2 / Tokens")
        self.assertEqual(self.place(row(1, "Stranger", LOOSE, set_="ZZZ")), "Box 2 / Everything else")
        self.assertEqual(self.place(row(1, "Stranger", LOOSE)), "Box 2 / Everything else")

    def test_cards_stand_by_set_and_collector_number(self):
        rows = [row(1, "High", LOOSE, set_="AAA", number="300"), row(1, "Promo", LOOSE, set_="PAAA"),
                row(2, "High", LOOSE, set_="AAA"), row(1, "Low", LOOSE, set_="AAA"), row(1, "Low", "Some Deck", set_="AAA")]
        placed, unplaced = storage.layout(rows, self.boxes, self.index)
        alpha = placed[id(self.boxes[0].dividers[0])]
        self.assertEqual([(r["Name"], p["n"]) for r, p in alpha], [("Low", "7"), ("High", "12"), ("High", "300"), ("Promo", "1p")])
        self.assertEqual(unplaced, [])
        self.assertEqual(storage.where(rows[0], self.boxes, self.index), "Box 1 · Alpha Set")
        self.assertEqual(storage.where(rows[-1], self.boxes, self.index), "Some Deck")     # a deck's box, not storage

    def test_a_loose_card_without_a_divider_is_an_error(self):
        boxes, _ = storage.parse(LAYOUT.replace("- Everything else `other`\n", ""))
        errors, _ = storage.check(boxes, [row(3, "Stranger", LOOSE, set_="ZZZ"), row(1, "Low", LOOSE, set_="AAA")], self.index)
        self.assertEqual(len(errors), 1)
        self.assertIn("3 loose cards have no divider (3 ZZZ)", errors[0])
        self.assertEqual(storage.check(self.boxes, [row(3, "Stranger", LOOSE, set_="ZZZ")], self.index), ([], []))

    def test_a_full_box_and_a_set_that_outgrew_other_are_notes(self):
        rows = [row(6, "Low", LOOSE, set_="AAA"), row(storage.OWN_DIVIDER, "Stranger", LOOSE, set_="ZZZ")]
        errors, notes = storage.check(self.boxes, rows, self.index, known_sets={"AAA", "PAAA"})
        self.assertEqual(errors, [])
        self.assertEqual(len(notes), 2)
        self.assertIn("Box 1 holds 6 cards and has room for 5", notes[0])
        self.assertIn("give ZZZ a divider of its own", notes[1])

    def test_mistakes_in_the_file(self):
        _, problems = storage.parse("## Box 1\n- A `AAA`\n- B `AAA, not a code!`\n- C\n## Box 1\n- D `tokens`\n")
        text = " | ".join(problems)
        for part in ("AAA is behind two dividers (A and B)", "'not a code!' is not a set code", "line 4: a divider is",
                     "two boxes are called 'Box 1'"):
            self.assertIn(part, text)
        errors, _ = storage.check(*storage.parse("## Box 1\n- A `QQQ`\n")[:1], [], self.index, known_sets={"AAA"})
        self.assertIn("'QQQ' (behind A) is not a set code Scryfall knows", errors[0])

    def test_the_filing_list_is_in_the_order_the_cards_stand(self):
        rows = [row(1, "High", LOOSE, set_="AAA"), row(2, "Low", LOOSE, set_="AAA"), row(1, "Blood Token", LOOSE, set_="TAAA"),
                row(1, "Low", "Some Deck", set_="AAA")]
        self.assertEqual(storage.filing(rows, self.boxes, self.index),
                         ["Box 1 › Alpha Set (3)", "   2  AAA 7      Low", "   1  AAA 12     High",
                          "Box 2 › Tokens (1)", "   1  TAAA 3     Blood Token",
                          "The Some Deck box (1)", "   1  AAA        Low"])

    def test_a_pasted_list_becomes_rows_or_mistakes(self):
        lines = add_cards.parse("# pack\n2 low\nHigh (aaa) 300 *F*\n3x Blood Token [TAAA]\n1 Strangr\n1 Stranger (AAA)\n", "AAA")
        self.assertEqual([(l["count"], l["name"], l["set"], l["number"], l["note"]) for l in lines],
                         [(2, "low", "AAA", "", ""), (1, "High", "AAA", "300", "foil"), (3, "Blood Token", "TAAA", "", ""),
                          (1, "Strangr", "AAA", "", ""), (1, "Stranger", "AAA", "", "")])
        rows, problems, _ = add_cards.rows_for(lines, self.index, "Bulk", "2027-01-03")
        self.assertEqual([(r["Count"], r["Name"], r["Set"], r["Number"], r["Notes"]) for r in rows if r["Name"] != "Stranger"],
                         [(2, "Low", "AAA", "", ""), (1, "High", "AAA", "300", "foil"), (3, "Blood Token", "TAAA", "", "")])
        self.assertEqual(len(problems), 2)
        self.assertIn("no card is called 'Strangr' (did you mean Stranger?)", problems[0])
        self.assertIn("AAA has no Stranger; it is printed in ZZZ", problems[1])


    def test_a_sorted_export_is_read_as_it_is(self):
        text = ('"sep=,"\nList Type,List Name,Collection,Format,Board,Quantity,Card Name,Set Code,Set Name,Card Number,Condition,'
                'Printing,Rarity,Language,Price Bought,Date Bought\n'
                ',,mtg,,,2,"High",AAA,Alpha,300,NearMint,Surge Foil,rare,en,0.1,2027-01-02\n'
                ',,mtg,,,1,Low,AAA,Alpha,7,NearMint,Normal,common,en,0.1,2026-12-01\n'
                'Folder,Singles,mtg,,,1,Low,AAA,Alpha,7,NearMint,Foil,common,en,0.1,2027-01-02\n'
                ',,pokemon,,,1,Pikachu,BASE,Base,58,NearMint,Normal,common,en,0.1,2027-01-02\n')
        self.assertTrue(add_cards.is_export(text))
        self.assertFalse(add_cards.is_export("2 Low\n1 High (AAA) 300\n"))
        lines = add_cards.parse_export(text)
        self.assertEqual([(l["count"], l["name"], l["set"], l["number"], l["note"], l["date"], l["folder"]) for l in lines],
                         [(2, "High", "AAA", "300", "surge foil", "2027-01-02", ""), (1, "Low", "AAA", "7", "", "2026-12-01", ""),
                          (1, "Low", "AAA", "7", "foil", "2027-01-02", "Singles")])
        loose = [l for l in lines if not l["folder"]]
        have = [row(1, "Low", LOOSE, set_="AAA") | {"Acquired": "2026-12-01"}]
        self.assertEqual(add_cards.days(loose, have, "Bulk"), [("2026-12-01", 1, 1), ("2027-01-02", 2, 0)])
        rows, problems, _ = add_cards.rows_for([l for l in loose if l["date"] >= "2027-01-01"], self.index, "Bulk", "2099-01-01")
        self.assertEqual(problems, [])
        self.assertEqual([(r["Count"], r["Name"], r["Number"], r["Acquired"], r["Notes"]) for r in rows],
                         [(2, "High", "300", "2027-01-02", "surge foil")])


CARDS = {n.lower(): {"name": n, "type_line": t, "cmc": mv, "mana_cost": cost, "color_identity": ci,
                     "produced_mana": made, "oracle_text": text, "legalities": {"commander": leg}}
         for n, t, mv, cost, ci, made, text, leg in [
             ("Boss", "Legendary Creature — Elf", 3, "{1}{G}{U}", ["G", "U"], [], "", "legal"),
             ("Bear", "Creature — Bear", 2, "{1}{G}", ["G"], [], "", "legal"),
             ("Drake", "Creature — Drake", 3, "{2}{U}", ["U"], [], "Flying", "legal"),
             ("Giant", "Creature — Giant", 5, "{3}{G}{G}", ["G"], [], "Trample", "legal"),
             ("Bolt", "Instant", 1, "{R}", ["R"], [], "Bolt deals 3 damage to any target.", "legal"),
             ("Ponder", "Sorcery", 1, "{U}", ["U"], [], "Look at the top three cards.", "banned"),
             ("Rock", "Artifact", 2, "{2}", [], ["G", "U", "R"], "{T}: Add one mana of any color.", "legal"),
             ("Grove", "Land", 0, "", ["G", "U"], ["G", "U"], "", "legal"),
             ("Forest", "Basic Land — Forest", 0, "", ["G"], ["G"], "", "legal"),
             ("Island", "Basic Land — Island", 0, "", ["U"], ["U"], "", "legal")]}

SMALL = """# Small

- **Format:** Commander · 100 cards
- **Proxies:** Giant

## Commander (1)
1 Boss

## Creatures (2)
1 Bear
1 Giant

## Lands (97)
1 Grove
50 Forest
46 Island

## Tokens
- Bear, 2/2 green creature — Bear

## Changelog
- 2026-01-01 — First list.
"""


class Swaps(Case):
    def swap(self, *pairs, text=SMALL, title=""):
        return swap.rewrite(text, [(i, o, why) for i, o, why in pairs], CARDS, "2027-01-02", title)

    def test_a_card_goes_to_the_section_for_its_type_in_mana_value_order(self):
        text, problems = self.swap(("Drake", "Forest", "It flies."))
        self.assertEqual(problems, [])
        self.assertIn("## Creatures (3)\n1 Bear\n1 Drake\n1 Giant\n", text)
        self.assertIn("## Lands (96)\n1 Grove\n49 Forest\n46 Island\n", text)
        self.assertTrue(text.endswith("- 2026-01-01 — First list.\n- 2027-01-02 — +Drake / −Forest. It flies.\n"))
        self.deck("small", text)
        self.assertEqual(check_deck(load_deck(self.dir / "small.md"), CARDS), [])

    def test_a_new_type_gets_its_section_and_an_empty_one_goes(self):
        text, problems = self.swap(("Rock", "Bear", "Ramp."), ("Island", "Giant", "A land."), title="Two at once")
        self.assertEqual(problems, [])
        self.assertNotIn("## Creatures", text)
        self.assertLess(text.index("## Commander (1)"), text.index("## Artifacts (1)\n1 Rock\n"))
        self.assertLess(text.index("## Artifacts (1)"), text.index("## Lands (98)\n1 Grove\n50 Forest\n47 Island\n"))
        self.assertIn("- 2027-01-02 — Two at once:\n  - +Rock / −Bear. Ramp.\n  - +Island / −Giant. A land.\n", text)
        self.assertIn("## Tokens\n- Bear, 2/2 green creature — Bear\n", text)       # other sections are left alone

    def test_what_can_not_be_swapped_is_refused_and_nothing_changes(self):
        text, problems = self.swap(("Drake", "Nobody", ""), ("Bear", "Giant", ""), ("Drake", "Boss", ""))
        self.assertEqual(text, SMALL)
        self.assertEqual(problems, ["Nobody is not on the list", "Bear is already on the list",
                                    "Boss is under 'Commander': change the command zone or the sideboard by hand"])

    def test_a_file_that_is_not_grouped_by_type_keeps_its_section(self):
        text, problems = self.swap(("Drake", "Shared Card", ""), text=deck_text(
            "Alpha", "Commander · 100 cards", {"Commander": ["Alpha Boss"]}, [(1, "Shared Card"), (98, "Forest")]))
        self.assertEqual(problems, [])
        self.assertIn("## Cards (99)\n1 Drake\n98 Forest\n", text)
        self.assertIn("- 1 Not A Card\n- 2027-01-02 — +Drake / −Shared Card\n", text)

    def test_the_proxies_line_follows_the_swap(self):
        self.assertIn("- **Proxies:** Drake\n\n## Commander", swap.with_proxies(SMALL, ["Drake"], ["Giant"]))
        self.assertNotIn("Proxies", swap.with_proxies(SMALL, [], ["Giant"]))
        self.assertIn("- **Proxies:** Giant; Drake\n", swap.with_proxies(SMALL, ["Drake"], []))
        bare = SMALL.replace("- **Proxies:** Giant\n", "")
        self.assertIn("- **Format:** Commander · 100 cards\n- **Proxies:** Drake\n\n## Commander", swap.with_proxies(bare, ["Drake"], []))


class PoolAndStats(Case):
    def test_a_card_fits_by_identity_and_legality(self):
        self.assertEqual(pool.fits(CARDS["bear"], {"G", "U"}, "commander"), "")
        self.assertEqual(pool.fits(CARDS["bolt"], {"G", "U"}, "commander"), "R is outside the identity")
        self.assertEqual(pool.fits(CARDS["ponder"], {"G", "U"}, "commander"), "banned in the format")
        self.assertEqual(pool.fits(CARDS["bolt"], None, None), "")                # no deck yet: anything goes

    def test_a_deck_in_numbers(self):
        self.deck("small", SMALL.replace("1 Giant", "1 Giant\n\n## Artifacts (1)\n1 Rock").replace("50 Forest", "49 Forest"))
        d = load_deck(self.dir / "small.md")
        s = deck_stats.stats(d, CARDS)
        self.assertEqual((s["lands"], s["nonland"], round(s["average"], 2)), (96, 3, 3.0))
        self.assertEqual(dict(s["curve"]), {"2": 2, "5": 1})
        self.assertEqual(dict(s["symbols"]), {"G": 4, "U": 1})                     # the commander's cost counts
        self.assertEqual((s["land_sources"]["G"], s["land_sources"]["U"]), (50, 47))
        self.assertEqual(dict(s["other_sources"]), {"G": 1, "U": 1})               # the Rock's red is outside the identity
        self.assertTrue(deck_stats.plain_list(d).startswith("Commander\n1 Boss\n\nDeck\n1 Bear\n1 Giant\n1 Rock\n"))
        self.assertEqual(find_deck(str(self.dir / "small.md"), []).title, "Small")      # a draft outside decks/

    def test_names_as_pasted_with_the_copies_wanted(self):
        self.assertEqual(pool.wanted(["Commander", "1 Boss", "", "Deck", "10 Forest", "2x Bear", "Drake", "Forest", "# no"]),
                         [(1, "Boss"), (11, "Forest"), (2, "Bear"), (1, "Drake")])

    def test_the_changelog_says_when_a_card_was_in_the_deck(self):
        self.assertEqual(changelog_dates(SMALL + "- 2026-02-02 — +Bear / −Drake. Slow.\n  - and Drake again\n", "drake"),
                         ["2026-02-02"])
        self.assertEqual(changelog_dates(SMALL, "First"), ["2026-01-01"])
        self.assertEqual(changelog_dates(SMALL, "Giant"), [])            # the Proxies line is not the changelog
        log = SMALL + "- 2026-02-02 — +Bear / −Drake. Slow.\n- 2026-03-03 — Weighed Rock against Bolt; In: Bear. Out: Grove\n"
        self.assertEqual([was_in(log, n) for n in ("Drake", "Rock", "Grove", "Ponder")],
                         ["cut 2026-02-02", "named in its changelog 2026-03-03", "cut 2026-03-03", ""])


class RealData(unittest.TestCase):
    def test_every_loose_card_has_a_divider(self):
        boxes, problems = storage.load()
        self.assertEqual(problems, [])
        if boxes:
            self.assertEqual(storage.layout(inventory.load(), boxes)[1], [])

    def test_the_repo_passes_its_own_file_rules(self):
        decks = all_decks()
        rows = inventory.load()
        self.assertEqual(inventory.unknown_locations(rows, decks), [])
        self.assertEqual(inventory.settle([dict(r) for r in rows], decks), [])
        for d in decks:
            self.assertEqual(check_deck(d), [], d.title)
            self.assertEqual(inventory.survey(rows, decks)[d.title]["missing"], [], d.title)   # a card is in one deck


if __name__ == "__main__":
    unittest.main()
