"""Where the free public data comes from, and how to fetch it.

Three sources, all open to programs and needing no key:

1. IRS Exempt Organizations master file: every nonprofit in a state, with a
   code that says whether it is a private foundation.
2. IRS e-file index: one row per return the IRS received in a year, with the
   OBJECT_ID that names the filing.
3. GivingTuesday 990 Data Lake: a public copy of each filing's XML, addressed
   by that OBJECT_ID.
"""
from __future__ import annotations

import csv
import http.client
import io
import time
import urllib.error
import urllib.request
from collections import defaultdict
from dataclasses import dataclass
from typing import Callable, Dict, Iterable, Iterator, List, Optional, Set, TypeVar

USER_AGENT = "grant-finder/0.1 (nonprofit grant research)"

MASTER_FILE_URL = "https://www.irs.gov/pub/irs-soi/eo_{state}.csv"
INDEX_URL = "https://apps.irs.gov/pub/epostcard/990/xml/{year}/index_{year}.csv"
FILING_URL = "https://gt990datalake-rawdata.s3.amazonaws.com/EfileData/XmlFiles/{object_id}_public.xml"

# IRS "FOUNDATION" codes: 02 and 03 are operating foundations, 04 is the
# ordinary grant-making private foundation.
PRIVATE_FOUNDATION_CODES = {"02", "03", "04"}

# The data lake answers 403 (not 404) for a filing it does not hold.
NOT_HELD = {403, 404}

# A download can fail by timing out, dropping, or ending early.
DOWNLOAD_ERRORS = (OSError, http.client.HTTPException)

T = TypeVar("T")


@dataclass(frozen=True)
class IndexRow:
    ein: str
    object_id: str
    tax_period: str  # YYYYMM the return covers up to


def _open(url: str, timeout: int = 120):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    return urllib.request.urlopen(request, timeout=timeout)


def _csv_rows(url: str) -> Iterator[Dict[str, str]]:
    with _open(url) as response:
        text = io.TextIOWrapper(response, encoding="utf-8", errors="replace", newline="")
        yield from csv.DictReader(text)


def _retrying(download: Callable[[], T], attempts: int = 3) -> T:
    """Run a download, starting it over if the connection fails partway."""
    for attempt in range(1, attempts + 1):
        try:
            return download()
        except urllib.error.HTTPError:
            raise  # the server answered; asking again won't change its answer
        except DOWNLOAD_ERRORS:
            if attempt == attempts:
                raise
            time.sleep(attempt)
    raise AssertionError("unreachable")


def private_foundation_eins(state: str) -> Set[str]:
    """EINs of every private foundation the IRS lists in one state (e.g. "NY")."""
    url = MASTER_FILE_URL.format(state=state.lower())
    return _retrying(lambda: {
        row["EIN"].strip()
        for row in _csv_rows(url)
        if row["FOUNDATION"].strip() in PRIVATE_FOUNDATION_CODES
    })


def index_rows(eins: Set[str], year: int) -> List[IndexRow]:
    """Every 990-PF these foundations e-filed that the IRS indexed in one year.

    Raises urllib.error.HTTPError with code 404 for a year whose index the
    IRS has not published yet."""
    url = INDEX_URL.format(year=year)
    return _retrying(lambda: [
        IndexRow(row["EIN"], row["OBJECT_ID"], row["TAX_PERIOD"])
        for row in _csv_rows(url)
        if row["RETURN_TYPE"] == "990PF" and row["EIN"] in eins
    ])


def newest_first(rows: Iterable[IndexRow]) -> Dict[str, List[IndexRow]]:
    """Each foundation's filings, newest first, by EIN."""
    found: Dict[str, Set[IndexRow]] = defaultdict(set)
    for row in rows:
        found[row.ein].add(row)
    return {ein: sorted(filings, key=newness, reverse=True) for ein, filings in found.items()}


def newness(row: IndexRow):
    """Sort key: a later tax period is newer; for one period, an amended
    return has a higher OBJECT_ID than the original."""
    return (row.tax_period, row.object_id)


def fetch_filing_xml(object_id: str) -> Optional[bytes]:
    """One filing's XML, or None when the public copy does not hold it."""
    url = FILING_URL.format(object_id=object_id)

    def download() -> bytes:
        with _open(url, timeout=60) as response:
            return response.read()

    try:
        return _retrying(download)
    except urllib.error.HTTPError as error:
        if error.code in NOT_HELD:
            return None
        raise


# What may leave this module about one organization. The master file also holds
# an "in care of" name, usually a private person, and a street address; those
# stay here.
PUBLIC_MASTER_FIELDS = ("EIN", "NAME", "CITY", "STATE", "ZIP", "SUBSECTION", "RULING", "FOUNDATION",
                        "FILING_REQ_CD", "TAX_PERIOD", "ASSET_AMT", "INCOME_AMT", "REVENUE_AMT", "NTEE_CD")


def public_fields(row: Dict[str, str]) -> Dict[str, str]:
    return {field: row[field] for field in PUBLIC_MASTER_FIELDS}


def organizations_named(state: str, name_part: str) -> List[Dict[str, str]]:
    """The public details of every organization in one state whose name contains the text."""
    url = MASTER_FILE_URL.format(state=state.lower())
    wanted = name_part.upper()
    return _retrying(lambda: [public_fields(row) for row in _csv_rows(url) if wanted in row["NAME"].upper()])
