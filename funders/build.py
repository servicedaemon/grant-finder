"""Build the local grants database: every grant paid by one state's private foundations.

Run from the project folder:
    python3 -m funders.build              New York, each foundation's newest readable filing
    python3 -m funders.build --limit 50   quick trial on 50 foundations

Safe to re-run: filings already read are skipped, missing ones are retried.
"""
from __future__ import annotations

import argparse
import datetime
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
    parser.add_argument("--years", type=int, nargs="+", default=[2026, 2025, 2024],
                        help="IRS index years to look through")
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--limit", type=int, help="read at most this many foundations")
    args = parser.parse_args(argv)

    conn = store.connect()
    print(f"1/3 Listing private foundations in {args.state}...", flush=True)
    eins = irs_sources.private_foundation_eins(args.state)

    print(f"2/3 Finding their 990-PF filings in the IRS index for {args.years}...", flush=True)
    candidates = irs_sources.filings_newest_first(eins, args.years)
    print(f"    {len(eins):,} foundations listed; {len(candidates):,} e-filed in those years; "
          f"{len(eins) - len(candidates):,} did not and are left out", flush=True)

    already_read = store.read_object_ids(conn)
    todo = [rows for rows in candidates.values() if rows[0].object_id not in already_read]
    if args.limit:
        todo = todo[: args.limit]

    print(f"3/3 Reading {len(todo):,} foundations...", flush=True)
    try:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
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
    finally:
        conn.commit()

    if not args.limit:  # a limited run reads only part of the state
        store.mark_state_built(conn, args.state.upper(), datetime.date.today().isoformat())
        conn.commit()
    print("Done.", flush=True)
    for line in store.coverage(conn):
        print("    " + line, flush=True)


if __name__ == "__main__":
    main()
