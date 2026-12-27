"""Tests for the short list of checked leads at the top of "Start here".

Run from the project folder:  python3 -m unittest discover
"""
import datetime
import json
import tempfile
import unittest
from pathlib import Path

from new_org import first_leads, start_here, workbook

LEAD = {
    "funder": "Example Foundation",
    "program": "Garden Grants",
    "amount": "Up to $5,000",
    "deadline": "2027-02-01",
    "why": "They paid $5,000 for a garden two blocks away in 2024.",
    "first_step": "Send the short inquiry form on their Apply page.",
    "check_first": "Do they count a fiscal sponsor's tax letter?",
    "link": "https://example.org/apply",
    "checked_on": "2026-12-21",
}


class FirstLeadsTest(unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.path = Path(place.name) / "first_leads.json"

    def load(self, *leads):
        self.path.write_text(json.dumps({"leads": list(leads), "notes": "for the people who edit this"}))
        return first_leads.load(self.path)

    def test_a_group_with_no_file_yet_has_no_first_leads(self):
        self.assertEqual(first_leads.load(self.path), ())

    def test_a_lead_says_why_what_to_do_what_to_check_and_when_it_was_checked(self):
        heading, row = start_here.first_lead_rows(self.load(LEAD))
        self.assertEqual(heading[0], start_here.FIRST_LEADS)
        self.assertEqual(row[0], "Example Foundation: Garden Grants")
        for said in (LEAD["why"], LEAD["first_step"], LEAD["check_first"], LEAD["link"], "Dec 21, 2026", "Up to $5,000",
                     "Feb 1, 2027"):
            self.assertIn(said, row[1])

    def test_each_lead_has_a_row_on_open_grants_where_the_team_can_write_what_it_decided(self):
        tab = workbook.sheets([], [], first=self.load(LEAD, dict(LEAD, program="Tree Grants", deadline="Opens in January 2027")))[1]
        dated, undated = (dict(zip(tab.header, row)) for row in tab.rows)
        self.assertEqual((dated["Opportunity"], dated["Funder"], dated["Amount"]),
                         ("Garden Grants", "Example Foundation", "Up to $5,000"))
        # Spreadsheets count days from the end of 1899, so the countdown beside a date works.
        self.assertEqual(datetime.date(1899, 12, 30) + datetime.timedelta(days=dated["Deadline"]),
                         datetime.date(2027, 2, 1))
        self.assertEqual(undated["Deadline"], "Opens in January 2027")
        self.assertIn(LEAD["check_first"], dated["Who can apply"])
        self.assertIn(LEAD["first_step"], dated["Who can apply"])  # where a caveat about the date is written
        self.assertEqual(dated["Link"], LEAD["link"])
        self.assertNotIn("Your status", dated)  # the team's columns are left for the team

    def test_more_than_five_is_not_a_short_list(self):
        with self.assertRaisesRegex(ValueError, "first_leads.json.*at most 5"):
            self.load(*[LEAD] * 6)

    def test_a_lead_nobody_checked_on_a_page_is_refused(self):
        for key, bad in (("link", ""), ("link", "example.org"), ("checked_on", "last week"), ("why", " "),
                         ("first_step", None)):
            with self.assertRaisesRegex(ValueError, key):
                self.load(dict(LEAD, **{key: bad}))
        with self.assertRaisesRegex(ValueError, "check_first"):
            self.load({key: value for key, value in LEAD.items() if key != "check_first"})
        with self.assertRaisesRegex(ValueError, "2027-02-29 isn't a real date"):
            self.load(dict(LEAD, deadline="2027-02-29"))
        with self.assertRaisesRegex(ValueError, "web address"):
            self.load(dict(LEAD, link="https:///"))
        with self.assertRaisesRegex(ValueError, "lead 2 repeats"):
            self.load(LEAD, LEAD)
        with self.assertRaisesRegex(ValueError, "contact"):
            self.load(dict(LEAD, contact="a person"))

    def test_the_short_list_sits_above_the_weekly_steps_and_is_left_out_when_empty(self):
        def headings(leads):
            guide = workbook.sheets([], [], first=leads)[0]
            return [guide.rows[row][0] for row in guide.bold_rows]
        self.assertEqual(headings(self.load(LEAD))[:2], [start_here.FIRST_LEADS, "Every week"])
        self.assertNotIn(start_here.FIRST_LEADS, headings(()))

    def test_the_weekly_steps_still_link_to_their_tabs_below_a_short_list(self):
        guide = start_here.guide(first=self.load(LEAD, dict(LEAD, program="Tree Grants")))
        self.assertEqual({guide.rows[row][0]: tab for row, tab in guide.links.items()}, start_here.LINKED_STEPS)


if __name__ == "__main__":
    unittest.main()
