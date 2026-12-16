"""Tests for the pieces every organization shares: word matching, settings files, file layout.

Run from the project folder:  python3 -m unittest discover
"""
import argparse
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from organization import folder, settings, words


class WordsTest(unittest.TestCase):
    def test_only_whole_words_count(self):
        park = words.pattern(("park",))
        self.assertTrue(park.search("EXAMPLE PARK FRIENDS"))
        self.assertFalse(park.search("PARKINSON FOUNDATION"))

    def test_phrases_match_whatever_the_capitals_or_spacing(self):
        self.assertTrue(words.pattern(("soup kitchen",)).search("Neighborhood Soup  Kitchen Inc"))

    def test_a_star_also_finds_longer_words(self):
        grocer = words.pattern(("grocer*",))
        self.assertTrue(grocer.search("Free groceries for seniors"))
        self.assertFalse(words.pattern(("grocer",)).search("Free groceries for seniors"))

    def test_an_empty_list_matches_nothing(self):
        self.assertFalse(words.pattern(()).search("anything at all"))

    def test_an_entry_with_no_letters_is_refused_because_it_would_match_everything(self):
        for entry in ("*", "", "   ", "-*"):
            with self.assertRaisesRegex(ValueError, "no letters"):
                words.pattern((entry,))


class SettingsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "rule.json"

    def test_reads_the_keys_it_was_told_to_expect(self):
        self.path.write_text(json.dumps({"state": "NY", "notes": "anything a person wants to say"}))
        self.assertEqual(settings.read(self.path, allowed={"state"}), {"state": "NY"})

    def test_a_misspelled_key_is_named_in_the_error(self):
        self.path.write_text(json.dumps({"stat": "NY"}))
        with self.assertRaisesRegex(ValueError, "stat"):
            settings.read(self.path, allowed={"state"})

    def test_a_file_that_is_not_json_says_which_file(self):
        self.path.write_text("state: NY")
        with self.assertRaisesRegex(ValueError, "rule.json"):
            settings.read(self.path, allowed={"state"})

    def test_a_list_of_words_must_be_a_list_of_text(self):
        self.assertEqual(settings.text_list({"w": ["a", "b"]}, "w"), ("a", "b"))
        self.assertEqual(settings.text_list({}, "w"), ())
        with self.assertRaisesRegex(ValueError, "w"):
            settings.text_list({"w": "a, b"}, "w")


class FolderTest(unittest.TestCase):
    def test_a_new_organization_keeps_everything_in_its_own_folder(self):
        org = folder.in_folder(Path("orgs/example-park"))
        self.assertEqual(org.profile, Path("orgs/example-park/profile.md"))
        self.assertEqual(org.reviewed, Path("orgs/example-park/reviewed.json"))
        self.assertEqual(org.out, Path("orgs/example-park/out"))

    def test_a_program_will_not_guess_which_organization_is_meant(self):
        parser = argparse.ArgumentParser()
        folder.add_org_argument(parser)
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()) as said:
            parser.parse_args([])
        self.assertIn("--org", said.getvalue())

    def test_a_folder_outside_orgs_is_refused_because_git_would_publish_it(self):
        for outside in (".", "example-park", "orgs/example-park/out"):
            with self.assertRaises(SystemExit) as stopped:
                folder.chosen(outside)
            self.assertIn("orgs/", str(stopped.exception))

    def test_a_folder_that_does_not_exist_stops_with_advice(self):
        with self.assertRaises(SystemExit) as stopped:
            folder.chosen("orgs/no-such-organization")
        self.assertIn("new_org.scaffold", str(stopped.exception))


if __name__ == "__main__":
    unittest.main()
