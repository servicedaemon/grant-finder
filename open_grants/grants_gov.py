"""New federal grant opportunities a nonprofit can apply for, from Grants.gov.

Grants.gov's search is free and needs no key. Most of what it returns is
medical research, so this keeps only grants open to 501(c)(3) nonprofits, in
the areas the organization asks for, from agencies that fund community
programs, and only those the weekly run has not judged before. Each one comes
with the agency's own summary, eligibility note and award range, so it can be
judged without opening another page.

What to ask for is in the organization's federal_search.json:

    {
      "categories": ["ENV", "NR", "CD"],
      "keywords": ["urban park", "community garden"],
      "title_words": ["park", "parks", "garden*", "playground*"]
    }

Run from the project folder:
    python3 -m open_grants.grants_gov --org orgs/example-park         new candidates, as JSON
    python3 -m open_grants.grants_gov --org orgs/example-park --all   include ones already judged
"""
from __future__ import annotations

import argparse
import datetime
import html
import json
import re
import sys
import urllib.request
import dataclasses
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Set, Tuple

from open_grants import reviewed
from organization import folder, settings, words

SEARCH_URL = "https://api.grants.gov/v1/api/search2"
DETAIL_API = "https://api.grants.gov/v1/api/fetchOpportunity"
DETAIL_URL = "https://www.grants.gov/search-results-detail/{id}"
USER_AGENT = "grant-finder/0.1 (nonprofit grant research)"
PAGE_SIZE = 200
SUMMARY_LENGTH = 1200
CUT_SHORT = " [cut short]"

# Asked of every search: still open or announced, and open to 501(c)(3) nonprofits ("12").
COMMON = {"oppStatuses": "forecasted|posted", "eligibilities": "12"}

@dataclass(frozen=True)
class FederalSearch:
    """What one organization asks Grants.gov for."""

    # Grants.gov's own funding category codes, such as FN (food and nutrition),
    # ENV (environment), CD (community development). Its search page lists them.
    categories: Tuple[str, ...]
    # Phrases that catch grants filed under other categories.
    keywords: Tuple[str, ...] = ()
    # A keyword search matches the phrase anywhere in a long description, so it
    # returns Air Force and humanities grants too. A keyword hit is kept only
    # when its title has one of these words.
    title_words: Tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.categories and not self.keywords:
            raise ValueError('The search asks for nothing: fill in "categories", "keywords", or both')
        if self.keywords and not self.title_words:
            raise ValueError('"keywords" need "title_words": the words a grant\'s title must have to be kept')
        for key in ("categories", "keywords"):
            if any(not item.strip() for item in getattr(self, key)):
                raise ValueError(f'"{key}" has a blank entry')
        try:
            words.pattern(self.title_words)
        except ValueError as error:
            raise ValueError(f'"title_words": {error}') from error

    def requests(self) -> List[Dict[str, str]]:
        """The searches to run: all categories at once, then each keyword."""
        by_category = [{"fundingCategories": "|".join(self.categories)}] if self.categories else []
        return by_category + [{"keyword": keyword} for keyword in self.keywords]

    def title_fits(self, title: str) -> bool:
        return bool(words.pattern(self.title_words).search(title))


KEYS = {field.name for field in dataclasses.fields(FederalSearch)}


def load_search(path: Path) -> FederalSearch:
    return settings.load(
        path, KEYS, lambda content: FederalSearch(**{key: settings.text_list(content, key) for key in KEYS}))


# These agencies fund research and regulation, not community programs.
RESEARCH_AGENCIES = ("HHS-NIH", "HHS-FDA", "HHS-AHRQ", "NSF")

Post = Callable[[dict], dict]  # one search request -> Grants.gov's answer
FetchDetail = Callable[[str], dict]  # opportunity id -> its detail record


@dataclass(frozen=True)
class Opportunity:
    id: str
    link: str
    title: str
    funder: str
    number: str
    status: str  # "posted" (open now) or "forecasted" (announced, not open yet)
    opens: str  # YYYY-MM-DD, or "" when not announced
    closes: str  # YYYY-MM-DD, or "" when not announced


@dataclass(frozen=True)
class Detail:
    """What the agency says about one opportunity. Blank means it did not say."""

    summary: str
    eligibility: str
    award_floor: str
    award_ceiling: str


def parse_hit(hit: dict) -> Opportunity:
    return Opportunity(
        id=str(hit["id"]),
        link=DETAIL_URL.format(id=hit["id"]),
        title=html.unescape(hit["title"]).strip(),
        funder=html.unescape(hit["agency"]).strip(),
        number=hit["number"],
        status=hit["oppStatus"],
        opens=_iso_date(hit.get("openDate") or ""),
        closes=_iso_date(hit.get("closeDate") or ""),
    )


def parse_detail(record: dict) -> Detail:
    """An open grant keeps its details under "synopsis", an announced one under "forecast"."""
    block = record.get("synopsis") or record.get("forecast") or {}
    description = block.get("synopsisDesc") or block.get("forecastDesc") or ""
    return Detail(
        summary=_shortened(_plain_text(description)),
        eligibility=_shortened(_plain_text(block.get("applicantEligibilityDesc") or "")),
        award_floor=_dollars(block.get("awardFloor")),
        award_ceiling=_dollars(block.get("awardCeiling")),
    )


def _shortened(text: str) -> str:
    """Long agency text, cut to a length a reader can judge from, and marked so the cut is not mistaken for the end."""
    return text if len(text) <= SUMMARY_LENGTH else text[:SUMMARY_LENGTH].rstrip() + CUT_SHORT


def _iso_date(us_date: str) -> str:
    """ "02/15/2027" -> "2027-02-15"; blank stays blank; anything else is an error."""
    if not us_date:
        return ""
    return datetime.datetime.strptime(us_date, "%m/%d/%Y").date().isoformat()


def _plain_text(markup: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def _dollars(amount: object) -> str:
    """ 400000 -> "$400,000". Grants.gov writes "none" when there is no figure."""
    digits = str(amount or "")
    return f"${int(digits):,}" if digits.isdigit() else ""


def _hits(post: Post, request: Dict[str, str]) -> Iterable[dict]:
    start = 0
    while True:
        data = post({**COMMON, **request, "rows": PAGE_SIZE, "startRecordNum": start})["data"]
        yield from data["oppHits"]
        start += PAGE_SIZE
        if start >= data["hitCount"]:
            return


def candidates(post: Post, search: FederalSearch, already_reviewed: Set[str]) -> List[Opportunity]:
    """Every opportunity the search finds, once each, minus research grants and ones already judged."""
    found: Dict[str, Opportunity] = {}
    for request in search.requests():
        for hit in _hits(post, request):
            if hit["agencyCode"].startswith(RESEARCH_AGENCIES):
                continue
            if "keyword" in request and not search.title_fits(html.unescape(hit["title"])):
                continue
            opportunity = parse_hit(hit)
            if opportunity.link not in already_reviewed:
                found[opportunity.link] = opportunity
    return sorted(found.values(), key=lambda o: (o.closes or "9999", o.title))


def described(found: Iterable[Opportunity], fetch_detail: FetchDetail) -> List[dict]:
    """Each opportunity with the agency's details alongside, ready to print."""
    return [{**asdict(opportunity), **asdict(parse_detail(fetch_detail(opportunity.id)))}
            for opportunity in found]


def _post_json(url: str, body: dict) -> dict:
    request = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def search_grants_gov(body: dict) -> dict:
    return _post_json(SEARCH_URL, body)


def detail_from_grants_gov(opportunity_id: str) -> dict:
    return _post_json(DETAIL_API, {"opportunityId": int(opportunity_id)})["data"]


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--all", action="store_true", help="include opportunities already judged")
    folder.add_org_argument(parser)
    args = parser.parse_args(argv)
    org = folder.chosen(args.org)

    try:
        search = load_search(org.federal_search)
    except ValueError as error:
        sys.exit(str(error))
    already = set() if args.all else reviewed.links(org.reviewed)
    found = candidates(search_grants_gov, search, already)
    json.dump(described(found, detail_from_grants_gov), sys.stdout, indent=1)
    print(file=sys.stdout)
    print(f"{len(found)} federal candidates not yet judged", file=sys.stderr)


if __name__ == "__main__":
    main()
