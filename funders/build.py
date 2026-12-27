"""Build the local grants database: every grant paid by one state's private foundations.

Run from the project folder:
    python3 -m funders.build              New York, each foundation's newest readable filing
    python3 -m funders.build --limit 50   quick trial on 50 foundations

Safe to re-run: filings already read are skipped, missing ones are retried,
and filings published since the last run are read. That is how the funders
list gets newer filings before a refresh (funders/refresh.py).
"""
from __future__ import annotations

import argparse
import datetime
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, List, Optional, Set, Tuple, Union

from funders import irs_sources, store
from funders.irs_sources import IndexRow
from funders.parse_990pf import Filing, parse_filing

# The public copy lags the IRS, so a foundation's newest filing is often not
# there yet. Try this many of its filings, newest first, before giving up.
FILINGS_TO_TRY = 3

Outcome = Union[Filing, str]  # a filing, or store.MISSING / an error status
Fetch = Callable[[str], Optional[bytes]]
IndexReader = Callable[[Set[str], int], List[IndexRow]]


def recent_years(today: datetime.date) -> List[int]:
    """The IRS index years worth reading: this year's and the two before."""
    return [today.year, today.year - 1, today.year - 2]


def published_index_rows(eins: Set[str], years: List[int],
                         read: IndexReader = irs_sources.index_rows) -> Tuple[List[IndexRow], List[int]]:
    """The index rows for these foundations from every year the IRS has published, and the years it has not."""
    rows: List[IndexRow] = []
    unpublished: List[int] = []
    for year in years:
        try:
            rows += read(eins, year)
        except urllib.error.HTTPError as error:
            if error.code != 404:
                raise
            unpublished.append(year)
    if len(unpublished) == len(years):
        raise SystemExit(f"The IRS has published no index for {years}, so nothing could be read. "
                         f"Name years it has published with --years.")
    return rows, unpublished


def read_filing(row: IndexRow, fetch: Fetch) -> Outcome:
    try:
        xml_bytes = fetch(row.object_id)
        if xml_bytes is None:
            return store.MISSING
        return parse_filing(xml_bytes)
    except Exception as error:
        # One bad filing must not end a run of thousands. It is saved with its
        # reason and counted in the summary, not dropped.
        return store.error_status(error)


def read_foundation(candidates: List[IndexRow], already_read: Set[str],
                    fetch: Fetch = irs_sources.fetch_filing_xml) -> List[Tuple[IndexRow, Outcome]]:
    """Try a foundation's filings newest first until one reads; report every attempt."""
    attempts: List[Tuple[IndexRow, Outcome]] = []
    for row in candidates[:FILINGS_TO_TRY]:
        if row.object_id in already_read:
            break
        outcome = read_filing(row, fetch)
        attempts.append((row, outcome))
        if isinstance(outcome, Filing):
            break
    return attempts


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--state", default="NY")
    parser.add_argument("--years", type=int, nargs="+", default=recent_years(datetime.date.today()),
                        help="IRS index years to look through (default: this year and the two before)")
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--limit", type=int, help="read at most this many foundations")
    args = parser.parse_args(argv)

    conn = store.connect()
    if not args.limit:  # until this build finishes, nobody should take the state's data as up to date
        store.mark_state_unfinished(conn, args.state.upper())
        conn.commit()
    print(f"1/3 Listing private foundations in {args.state}...", flush=True)
    eins = irs_sources.private_foundation_eins(args.state)

    print(f"2/3 Finding their 990-PF filings in the IRS index for {args.years}...", flush=True)
    rows, unpublished = published_index_rows(eins, args.years)
    for year in unpublished:
        print(f"    The IRS has not published an index for {year} yet; looking through the others", flush=True)
    candidates = irs_sources.newest_first(rows)
    print(f"    {len(eins):,} foundations listed; {len(candidates):,} e-filed in those years; "
          f"{len(eins) - len(candidates):,} did not and are left out", flush=True)

    already_read = store.fully_read_object_ids(conn)
    todo = [rows for rows in candidates.values() if rows[0].object_id not in already_read]
    if args.limit:
        todo = todo[: args.limit]

    print(f"3/3 Reading {len(todo):,} foundations...", flush=True)
    # If saving is cut off, everything since the last commit is undone, so no
    # filing is left marked as read with its grants missing.
    with conn, ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = pool.map(lambda rows: read_foundation(rows, already_read), todo)
        for count, attempts in enumerate(results, start=1):
            for row, outcome in attempts:
                if isinstance(outcome, Filing):
                    store.save_filing(conn, row, outcome)
                else:
                    store.save_unreadable(conn, row, outcome)
            if count % 250 == 0:
                conn.commit()
                print(f"    {count:,} / {len(todo):,}", flush=True)

    if not args.limit:  # a limited run reads only part of the state
        store.mark_state_built(conn, args.state.upper(), datetime.date.today().isoformat())
        conn.commit()
    print("Done.", flush=True)
    for line in store.coverage(conn):
        print("    " + line, flush=True)


if __name__ == "__main__":
    main()
