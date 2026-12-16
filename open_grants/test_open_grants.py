"""Tests for the weekly open-grants helpers.

Run from the project folder:  python3 -m unittest discover
"""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from open_grants import grants_gov, reviewed
from open_grants.grants_gov import FederalSearch, load_search

FOOD_HIT = {
    "id": "111", "number": "USDA-NIFA-CFP-0001", "title": "Community Food Projects &ndash; Planning",
    "agencyCode": "USDA-NIFA", "agency": "National Institute of Food and Agriculture",
    "openDate": "12/01/2026", "closeDate": "02/15/2027", "oppStatus": "posted",
}
RESEARCH_HIT = dict(FOOD_HIT, id="222", number="PAR-25-144", agencyCode="HHS-NIH11",
                    title="Dissemination and Implementation Research in Health (R01)")
FORECAST_HIT = dict(FOOD_HIT, id="333", number="ACF-0002", agencyCode="HHS-ACF-OCS",
                    title="Community Economic Development", openDate="", closeDate="", oppStatus="forecasted")


def fake_api(hits_by_search):
    """A stand-in for Grants.gov: answers each search with canned hits, one page at a time."""
    def post(body):
        key = body.get("keyword") or body.get("fundingCategories")
        hits = hits_by_search.get(key, [])
        page = hits[body["startRecordNum"]: body["startRecordNum"] + body["rows"]]
        return {"data": {"hitCount": len(hits), "oppHits": page}}
    return post


class ParseHitTest(unittest.TestCase):
    def test_a_hit_becomes_a_tidy_opportunity(self):
        found = grants_gov.parse_hit(FOOD_HIT)
        self.assertEqual(found.title, "Community Food Projects – Planning")
        self.assertEqual(found.funder, "National Institute of Food and Agriculture")
        self.assertEqual((found.opens, found.closes), ("2026-12-01", "2027-02-15"))
        self.assertEqual(found.link, "https://www.grants.gov/search-results-detail/111")

    def test_a_forecast_with_no_dates_yet_keeps_them_blank(self):
        found = grants_gov.parse_hit(FORECAST_HIT)
        self.assertEqual((found.opens, found.closes, found.status), ("", "", "forecasted"))

    def test_a_date_in_an_unknown_shape_fails_loudly(self):
        with self.assertRaises(ValueError):
            grants_gov.parse_hit(dict(FOOD_HIT, closeDate="next spring"))


class ParseDetailTest(unittest.TestCase):
    def test_an_open_grant_keeps_its_details_under_synopsis(self):
        detail = grants_gov.parse_detail({"synopsis": {
            "synopsisDesc": "<p>Funds   community&nbsp;food projects.</p><ul><li>Planning</li></ul>",
            "applicantEligibilityDesc": "Private nonprofit entities",
            "awardFloor": "25000", "awardCeiling": 400000,
        }})
        self.assertEqual(detail.summary, "Funds community food projects. Planning")
        self.assertEqual(detail.eligibility, "Private nonprofit entities")
        self.assertEqual((detail.award_floor, detail.award_ceiling), ("$25,000", "$400,000"))

    def test_an_announced_grant_keeps_them_under_forecast(self):
        detail = grants_gov.parse_detail({"forecast": {"forecastDesc": "Coming in spring.", "awardCeiling": "none"}})
        self.assertEqual(detail.summary, "Coming in spring.")
        self.assertEqual((detail.award_floor, detail.award_ceiling), ("", ""))

    def test_long_text_is_cut_and_says_so(self):
        long_text = "Eligible applicants include nonprofits. " * 60
        detail = grants_gov.parse_detail({"synopsis": {"synopsisDesc": long_text, "applicantEligibilityDesc": long_text}})
        for text in (detail.summary, detail.eligibility):
            self.assertTrue(text.endswith(grants_gov.CUT_SHORT))
            self.assertLess(len(text), len(long_text))

    def test_text_that_just_fits_is_left_whole(self):
        just_fits = "x" * grants_gov.SUMMARY_LENGTH
        detail = grants_gov.parse_detail({"synopsis": {"synopsisDesc": just_fits, "applicantEligibilityDesc": "Short."}})
        self.assertEqual((detail.summary, detail.eligibility), (just_fits, "Short."))

    def test_details_ride_along_with_each_candidate(self):
        records = {"111": {"synopsis": {"synopsisDesc": "Food projects.", "awardCeiling": 5000}}}
        rows = grants_gov.described([grants_gov.parse_hit(FOOD_HIT)], records.__getitem__)
        self.assertEqual(rows[0]["number"], "USDA-NIFA-CFP-0001")
        self.assertEqual((rows[0]["summary"], rows[0]["award_ceiling"]), ("Food projects.", "$5,000"))


class FederalSearchTest(unittest.TestCase):
    def write(self, content):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name) / "federal_search.json"
        path.write_text(json.dumps(content))
        return path

    def test_categories_go_in_one_request_and_each_keyword_in_its_own(self):
        search = FederalSearch(categories=("ENV", "NR"), keywords=("urban park", "community garden"),
                               title_words=("park",))
        self.assertEqual(search.requests(), [{"fundingCategories": "ENV|NR"}, {"keyword": "urban park"},
                                             {"keyword": "community garden"}])

    def test_keywords_need_title_words_to_filter_them(self):
        with self.assertRaisesRegex(ValueError, "title_words"):
            FederalSearch(categories=(), keywords=("urban park",), title_words=())

    def test_a_search_that_asks_for_nothing_is_refused(self):
        with self.assertRaisesRegex(ValueError, "categories"):
            FederalSearch(categories=(), keywords=(), title_words=())

    def test_blank_entries_and_catch_all_title_words_are_refused(self):
        with self.assertRaisesRegex(ValueError, "keywords"):
            FederalSearch(categories=("ENV",), keywords=(" ",), title_words=("park",))
        with self.assertRaisesRegex(ValueError, "title_words"):
            FederalSearch(categories=(), keywords=("urban park",), title_words=("*",))

    def test_reads_a_search_from_its_file(self):
        search = load_search(self.write({"categories": ["ENV"], "keywords": [], "title_words": [], "notes": "x"}))
        self.assertEqual(search.requests(), [{"fundingCategories": "ENV"}])

    def test_a_misspelled_key_is_refused(self):
        with self.assertRaisesRegex(ValueError, "keyword"):
            load_search(self.write({"categories": ["ENV"], "keyword": ["park"]}))


class CandidatesTest(unittest.TestCase):
    def setUp(self):
        self.searches = FederalSearch(categories=("FN",), keywords=("hunger",),
                                      title_words=("food", "hunger", "nutrition", "meal*", "grocer*", "pantr*"))

    def test_research_agencies_are_left_out(self):
        post = fake_api({"FN": [FOOD_HIT, RESEARCH_HIT]})
        found = grants_gov.candidates(post, self.searches, already_reviewed=set())
        self.assertEqual([c.number for c in found], ["USDA-NIFA-CFP-0001"])

    def test_a_grant_found_by_two_searches_is_listed_once(self):
        post = fake_api({"FN": [FOOD_HIT, FORECAST_HIT], "hunger": [FOOD_HIT]})
        found = grants_gov.candidates(post, self.searches, already_reviewed=set())
        self.assertEqual(sorted(c.number for c in found), ["ACF-0002", "USDA-NIFA-CFP-0001"])

    def test_a_keyword_hit_is_kept_only_when_its_title_is_about_food(self):
        # "hunger" appears somewhere in the long description of unrelated grants.
        post = fake_api({"hunger": [FOOD_HIT, FORECAST_HIT]})
        found = grants_gov.candidates(post, self.searches, already_reviewed=set())
        self.assertEqual([c.number for c in found], ["USDA-NIFA-CFP-0001"])

    def test_grants_already_judged_are_not_shown_again(self):
        post = fake_api({"FN": [FOOD_HIT, FORECAST_HIT]})
        seen = {"https://www.grants.gov/search-results-detail/111"}
        found = grants_gov.candidates(post, self.searches, already_reviewed=seen)
        self.assertEqual([c.number for c in found], ["ACF-0002"])

    def test_long_result_lists_are_read_page_by_page(self):
        many = [dict(FOOD_HIT, id=str(n), number=f"N-{n}") for n in range(450)]
        found = grants_gov.candidates(fake_api({"FN": many}), self.searches, already_reviewed=set())
        self.assertEqual(len(found), 450)


class ReviewedTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "orgs" / "example-park" / "reviewed.json"
        self.path.parent.mkdir(parents=True)

    def test_links_are_remembered_between_runs(self):
        self.assertEqual(reviewed.links(self.path), set())
        reviewed.add(reviewed.SKIPPED, ["https://a.example/1"], "2026-12-08", self.path)
        reviewed.add(reviewed.LISTED, ["https://a.example/2"], "2026-12-15", self.path)
        self.assertEqual(reviewed.links(self.path), {"https://a.example/1", "https://a.example/2"})

    def test_a_later_verdict_replaces_the_earlier_one(self):
        reviewed.add(reviewed.SKIPPED, ["https://a.example/1"], "2026-12-08", self.path)
        reviewed.add(reviewed.LISTED, ["https://a.example/1"], "2026-12-15", self.path)
        self.assertEqual(reviewed.load(self.path)["https://a.example/1"],
                         {"verdict": reviewed.LISTED, "on": "2026-12-15"})

    def test_an_unknown_verdict_is_refused(self):
        with self.assertRaises(ValueError):
            reviewed.add("maybe", ["https://a.example/1"], "2026-12-08", self.path)

    def test_each_organization_keeps_its_own_memory(self):
        org = self.path.parent
        with contextlib.redirect_stdout(io.StringIO()) as printed:
            reviewed.main(["--org", str(org), "add", "listed", "https://a.example/1#Small Grants#rolling"])
            reviewed.main(["--org", str(org), "list"])
        self.assertEqual(reviewed.links(org / "reviewed.json"), {"https://a.example/1#Small Grants#rolling"})
        self.assertIn("listed", printed.getvalue())


if __name__ == "__main__":
    unittest.main()
