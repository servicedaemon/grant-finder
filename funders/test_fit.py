"""Tests for the rule that decides which past grants count as "work like ours".

Run from the project folder:  python3 -m unittest discover
"""
import json
import re
import tempfile
import unittest
from pathlib import Path

from funders.fit import Rule, load_rule
from funders.parse_990pf import PAID, Grant

PARKS = Rule(state="NY", cause_words=("park", "parks", "garden"),
             skip_phrases=("park avenue", "park slope"), peer_names=("BRYANT PARK",))
FOOD = Rule(state="NY", cause_words=("food", "hunger", "hungry", "meal", "meals", "soup kitchen", "community kitchen",
                                     "pantry", "pantries", "feeding", "nutrition"))


def grant(recipient, purpose="GENERAL SUPPORT", state="NY"):
    return Grant(recipient, "NEW YORK", state, 1000, purpose, PAID)


class RuleTest(unittest.TestCase):
    def test_a_cause_word_in_the_recipient_or_the_purpose_matches(self):
        self.assertTrue(PARKS.matches(grant("EXAMPLE PARK FRIENDS")))
        self.assertTrue(PARKS.matches(grant("LOWER EAST SIDE ECOLOGY CENTER", purpose="Community garden program")))
        self.assertFalse(PARKS.matches(grant("LOWER EAST SIDE GIRLS CLUB")))

    def test_only_whole_words_count(self):
        self.assertFalse(PARKS.matches(grant("PARKINSON FOUNDATION")))

    def test_a_grant_outside_the_state_never_matches(self):
        self.assertFalse(PARKS.matches(grant("GOLDEN GATE PARK CONSERVANCY", state="CA")))
        self.assertFalse(PARKS.matches(grant("BRYANT PARK CORPORATION", state="NJ")))

    def test_a_peer_matches_whatever_its_purpose_says(self):
        peers_only = Rule(state="NY", cause_words=(), peer_names=("Common Pantry",))
        self.assertTrue(peers_only.matches(grant("NEW YORK COMMON PANTRY INC")))
        self.assertFalse(peers_only.matches(grant("SOME OTHER PANTRY")))

    def test_a_grant_to_a_person_never_matches_by_its_words(self):
        person = Grant("PARK JANE", "NEW YORK", "NY", 1000, "TO PLANT A COMMUNITY GARDEN", PAID, to_person=True)
        self.assertFalse(PARKS.matches(person))

    def test_a_peer_the_team_named_is_never_taken_for_a_person(self):
        self.assertTrue(PARKS.matches(Grant("BRYANT PARK", "NEW YORK", "NY", 1000, "", PAID, to_person=True)))

    def test_a_skip_phrase_stops_a_street_or_neighborhood_from_counting(self):
        self.assertFalse(PARKS.matches(grant("PARK AVENUE SYNAGOGUE")))
        self.assertFalse(PARKS.matches(grant("PARK SLOPE CIVIC COUNCIL")))
        self.assertTrue(PARKS.matches(grant("PARK AVENUE ARMORY", purpose="Garden restoration")))

    def test_cities_narrow_the_rule_to_recipients_based_there(self):
        local = Rule(state="NY", cause_words=("park",), cities=("New York", "Brooklyn"), peer_names=("OLMSTED",))
        self.assertTrue(local.matches(grant("RIVERSIDE PARK CONSERVANCY")))
        self.assertFalse(local.matches(Grant("DELAWARE PARK FRIENDS", "BUFFALO", "NY", 1000, "", PAID)))
        # A named peer counts wherever in the state it is based.
        self.assertTrue(local.matches(Grant("BUFFALO OLMSTED PARKS CONSERVANCY", "BUFFALO", "NY", 1000, "", PAID)))

    def test_a_skipped_recipient_never_counts_whatever_its_name_or_purpose_says(self):
        rule = Rule(state="NY", cause_words=("park", "conservancy"), skip_phrases=("armory",),
                    skip_recipients=("Seventh Regiment", "PUBLIC THEATER"))
        # A skip phrase only sets the phrase aside, so "CONSERVANCY" would still match here.
        self.assertFalse(rule.matches(grant("SEVENTH REGIMENT ARMORY CONSERVANCY INC")))
        self.assertFalse(rule.matches(grant("THE PUBLIC THEATER", purpose="Shakespeare in the Park")))
        self.assertTrue(rule.matches(grant("FRIENDS OF DUANE PARK")))

    def test_skipping_a_recipient_wins_over_naming_it_a_peer(self):
        rule = Rule(state="NY", cause_words=("park",), skip_recipients=("BRYANT PARK",), peer_names=("BRYANT PARK",))
        self.assertFalse(rule.matches(grant("BRYANT PARK CORPORATION")))

    def test_a_name_too_short_to_be_distinctive_is_refused(self):
        for names in (("",), ("ART",), ("   ",)):
            with self.assertRaisesRegex(ValueError, "peer_names"):
                Rule(state="NY", cause_words=("park",), peer_names=names)
        with self.assertRaisesRegex(ValueError, "skip_recipients"):
            Rule(state="NY", cause_words=("park",), skip_recipients=("NY",))

    def test_a_word_that_would_match_everything_is_refused(self):
        with self.assertRaisesRegex(ValueError, "cause_words"):
            Rule(state="NY", cause_words=("park", "*"))
        with self.assertRaisesRegex(ValueError, "skip_phrases"):
            Rule(state="NY", cause_words=("park",), skip_phrases=("",))

    def test_a_rule_with_nothing_to_look_for_is_refused(self):
        with self.assertRaisesRegex(ValueError, "cause_words"):
            Rule(state="NY", cause_words=(), peer_names=())

    def test_the_state_must_be_two_letters(self):
        with self.assertRaisesRegex(ValueError, "state"):
            Rule(state="New York", cause_words=("park",))

    def test_a_yearly_income_that_is_not_a_plain_number_is_refused(self):
        for bad in ("45,000", "45000", 45000.5, -1, True, None):
            with self.assertRaisesRegex(ValueError, "yearly_income"):
                Rule(state="NY", cause_words=("park",), yearly_income=bad)

    def test_a_usual_grant_of_half_a_years_income_is_too_big_to_start_with(self):
        small = Rule(state="NY", cause_words=("park",), yearly_income=50000)
        self.assertTrue(small.too_big(25000))
        self.assertFalse(small.too_big(24999))
        self.assertFalse(PARKS.too_big(10_000_000))  # income not known: nothing is too big


class LoadRuleTest(unittest.TestCase):
    def write(self, content):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name) / "funder_rule.json"
        path.write_text(json.dumps(content))
        return path

    def test_reads_a_rule_from_its_file(self):
        rule = load_rule(self.write({"state": "ny", "cause_words": ["park"], "skip_phrases": ["Park Avenue"],
                                     "skip_recipients": ["Roswell Park"],
                                     "cities": ["New York"], "peer_names": ["Bryant Park"],
                                     "notes": "first guess"}))
        self.assertEqual(rule.state, "NY")
        self.assertTrue(rule.matches(grant("BRYANT PARK CORPORATION")))
        self.assertFalse(rule.matches(grant("PARK AVENUE SYNAGOGUE")))

    def test_a_misspelled_key_is_refused(self):
        with self.assertRaisesRegex(ValueError, "cause_word"):
            load_rule(self.write({"state": "NY", "cause_word": ["park"]}))

    def test_a_food_rule_finds_food_grants_in_its_own_state(self):
        self.assertTrue(FOOD.matches(grant("COMMUNITY PANTRY INC")))
        self.assertTrue(FOOD.matches(grant("ST MARKS CHURCH", purpose="HOT MEALS PROGRAM")))
        self.assertTrue(FOOD.matches(grant("NEIGHBORHOOD SOUP KITCHEN")))
        self.assertFalse(FOOD.matches(grant("COMMUNITY PANTRY INC", state="NJ")))
        self.assertFalse(FOOD.matches(grant("SEAFOOD WATCH")))

    def test_a_list_of_words_matches_what_a_hand_written_pattern_would(self):
        # Before organizations had their own rule files, this pattern was written into the code.
        old = re.compile(r"\b(food|hunger|hungry|meals?|soup kitchen|community kitchen|pantry|pantries|feeding|nutrition)\b",
                         re.IGNORECASE)
        rule = FOOD
        for text in ("CITY HARVEST FOOD RESCUE", "Meals on Wheels", "MEAL PROGRAM", "HUNGRY KIDS FUND", "FOODBANK",
                     "FEEDING WESTCHESTER", "NUTRITION-EDUCATION", "COMMUNITY KITCHEN OF HARLEM", "PANTRIES UNITED",
                     "SEAFOOD COUNCIL", "MEALTIME", "PANTRYCHEF", "food_bank", "GENERAL SUPPORT", "SOUP-KITCHEN", ""):
            for where in (grant(text), grant("A CHURCH", purpose=text)):
                self.assertEqual(rule.matches(where), bool(old.search(text)), text)
        # The one intended difference: extra spaces inside a phrase no longer hide it.
        self.assertTrue(rule.matches(grant("ST JOHN SOUP  KITCHEN")))


if __name__ == "__main__":
    unittest.main()
