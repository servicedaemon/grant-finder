"""Tests for telling grants to people from grants to organizations.

A 990-PF has one line for an organization's name and another for a person's,
and many foundations type every recipient on the person's line. The names here
are made up; the ways they are typed are copied from real filings.

Run from the project folder:  python3 -m unittest discover
"""
import unittest

from funders.people import Recipient, paid_to_people


def people(*recipients, persons_line=True):
    """The names taken for people, from (name, status) pairs all typed on the same line."""
    listed = [Recipient(name, status, persons_line) for name, status in recipients]
    return [recipient.name for recipient, is_person in zip(listed, paid_to_people(listed)) if is_person]


class PaidToPeopleTest(unittest.TestCase):
    def test_names_on_the_persons_line_are_people(self):
        self.assertEqual(people(("PARK JANE", ""), ("Sam Rivers", "NONE")), ["PARK JANE", "Sam Rivers"])

    def test_a_grant_with_no_name_is_not_to_a_person(self):
        self.assertEqual(people(("", ""), ("", "I"), ("PARK JANE", "")), ["PARK JANE"])

    def test_the_organizations_line_is_believed_when_the_list_is_short(self):
        self.assertEqual(people(("HESTER GREEN", ""), ("PARK JANE", ""), persons_line=False), [])

    def test_a_long_list_of_people_on_the_organizations_line_is_still_people(self):
        students = [(f"PARK STUDENT{'ABCDEFGHIJ'[n]}", "") for n in range(10)]
        self.assertEqual(len(people(*students, persons_line=False)), 10)
        self.assertEqual(people(*students[:9], persons_line=False), [])

    def test_an_individual_on_the_organizations_line_is_a_person(self):
        self.assertEqual(people(("PARK JANE", "I"), ("EXAMPLE COLLEGE", "I"), persons_line=False), ["PARK JANE"])

    def test_each_line_is_judged_by_its_own_names(self):
        organizations = [Recipient(f"THE EXAMPLE SCHOOL {n}", "PC", False) for n in range(10)]
        self.assertEqual(paid_to_people([*organizations, Recipient("PARK JANE", "", True)]), [False] * 10 + [True])

    def test_a_foundation_that_types_organizations_there_too_has_its_names_kept(self):
        # Nothing in "HESTER GREEN" says which it is; the rest of the list does.
        self.assertEqual(people(("EXAMPLE PARK FRIENDS INC", ""), ("THE EXAMPLE SCHOOL", ""), ("HESTER GREEN", "")), [])

    def test_an_organization_in_a_list_of_people_is_kept(self):
        students = [(f"PARK STUDENT{'ABCDEFGHIJ'[n]}", "") for n in range(10)]
        self.assertNotIn("EXAMPLE TREE TRUST", people(*students, ("EXAMPLE TREE TRUST", "")))
        self.assertEqual(len(people(*students, ("EXAMPLE TREE TRUST", ""))), 10)

    def test_a_recipient_marked_as_an_individual_is_a_person_whatever_the_rest_are(self):
        organizations = (("EXAMPLE PARK FRIENDS INC", "PC"), ("THE EXAMPLE SCHOOL", "PC"))
        for status in ("I", "Individual", "INDIVIDUALS"):
            self.assertEqual(people(*organizations, ("PARK JANE", status)), ["PARK JANE"], status)

    def test_a_college_marked_as_an_individual_is_still_a_college(self):
        # Scholarships paid to the student's college are filed this way.
        self.assertEqual(people(("EXAMPLE COLLEGE", "I"), ("PARK JANE", "I")), ["PARK JANE"])

    def test_a_charitys_status_marks_an_organization(self):
        for status in ("PC", "EXEMPT", "501(C)(3)", "PUBLIC CHARITY"):
            self.assertEqual(people(("GREEN HESTER", status)), [], status)

    def test_a_short_list_of_churches_teams_or_notes_is_not_a_list_of_people(self):
        # With only a name or two to go by, each has to be recognized by itself.
        for name in ("EXAMPLE DEO CHURCH", "HESTER'S HOUSE", "EXAMPLE TRAP TEAM", "BAIS EXAMPLE", "HESTER ADULT HOME",
                     "SEE ATTACHED", "Available upon request", "MISCELLANEOUS"):
            self.assertEqual(people((name, "")), [], name)
        self.assertEqual(people(("SAM O'SHEA", "")), ["SAM O'SHEA"])

    def test_a_name_cut_short_by_the_form_is_still_recognized(self):
        for name in ("EXAMPLE PROTECTIVE FOUNDAT", "HESTER GREEN FEDERATI", "HESTER GREEN ORGANIZAT", "HESTER GREEN COMMUNIT",
                     "HESTER GREEN SOCIET", "Hester Holiday Campaign"):
            self.assertEqual(people((name, "")), [], name)

    def test_surnames_that_are_also_ordinary_words_are_still_surnames(self):
        names = [(f"{surname} JANE", "I") for surname in ("PARKS", "HALL", "TEMPLE", "HOUSE", "GARDENS", "CAMP")]
        self.assertEqual(len(people(*names)), len(names))


if __name__ == "__main__":
    unittest.main()
