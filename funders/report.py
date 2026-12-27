"""Turn the grants database into the two tables an organization's team reviews.

Run from the project folder:
    python3 -m funders.report --org orgs/example-park

Writes into the organization's out/ folder:
    funders_to_watch.csv    one row per foundation that paid for work like ours
    matching_grants.csv     the individual grants behind those rows
    funders_to_watch.xlsx   both tables as one workbook, for loading into Google Sheets
"""
from __future__ import annotations

import argparse
import csv
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from funders import store, xlsx
from funders.xlsx import Cell
from funders.fit import Rule, load_rule
from funders.parse_990pf import (APPLY_INVITE_ONLY, APPLY_NOT_STATED, APPLY_OPEN, Grant,
                                 list_accounts_for_total)
from organization import folder
from organization.sheet import TEAM_COLUMNS, with_team_columns

FUNDERS_TAB = "Funders to watch"
GRANTS_TAB = "Matching grants"

# The EIN is each foundation's permanent IRS number. It ties a grant to its
# funder across the two tables, and lets a later refresh find the same row
# again even if a foundation changes its name.
FUNDER_COLUMNS = ["Funder", "EIN", "Based in", "Tax year", "Grants like ours", "Total to those",
                  "Typical grant", "Largest examples", "How to apply", "Website", "How to ask", "Deadlines",
                  "Restrictions", "Contact", "All giving that year", "Grant list", "Filing"]
GRANT_COLUMNS = ["Funder", "Funder EIN", "Tax year", "Recipient", "City", "Amount", "Purpose"]
# A refresh of the list (funders/refresh.py) adds this column just before the
# team's own, to say which funders are new and which stay only for the team's notes.
LAST_REFRESH = "Last refresh"
NEW_MARK = "New"
KEPT_MARK = "Off the list, kept for your notes"
REFRESHED_FUNDER_COLUMNS = FUNDER_COLUMNS + [LAST_REFRESH]
EIN_AT = FUNDER_COLUMNS.index("EIN")
FUNDER_WIDTHS = {"Funder": 28, "Based in": 18, "Largest examples": 46, "How to apply": 20, "Website": 30,
                 "How to ask": 60, "Deadlines": 24, "Restrictions": 40, "Contact": 34,
                 "All giving that year": 16, "Grant list": 16, "Filing": 30,
                 LAST_REFRESH: 18}
GRANT_WIDTHS = {"Funder": 28, "Recipient": 34, "City": 16, "Purpose": 50}
FUNDER_FORMATS = {"Total to those": "money", "Typical grant": "money", "All giving that year": "money",
                  "Website": "link", "Filing": "link"}
GRANT_FORMATS = {"Amount": "money"}
# A foundation's own words about how to ask can run to a page. Rows are kept
# short enough to scan; clicking a cell shows all of its text.
LINES_PER_ROW = 4

# What the tax return says, and no more: of 21 funders whose own pages could be
# compared in December 2026, 6 no longer did what their return said.
APPLY_WORDING = {
    APPLY_OPEN: "Gives instructions",
    APPLY_INVITE_ONLY: "Invite only",
    APPLY_NOT_STATED: "Not stated in filing",
}

# "Typical grant" when there is no usual amount to show.
ONE_GRANT = "One past gift"  # one grant shows what they did once
NO_AMOUNT = "Not listed"

# A page a person can open to read the full filing.
FUNDER_PAGE = "https://projects.propublica.org/nonprofits/organizations/{ein}"

Row = List[Cell]
Matches = List[Tuple[store.Funder, List[Grant]]]


def spreadsheet_safe(cell: Cell) -> Cell:
    """Keep text from a filing from running as a formula when a spreadsheet opens a CSV.

    Filings are written by strangers. A CSV cell that starts with = + - or @
    is treated as a formula, so such text gets a leading apostrophe, which
    spreadsheets show as plain text. (The .xlsx needs none of this: it marks
    text as text.)
    """
    if isinstance(cell, str) and cell[:1] in ("=", "+", "-", "@"):
        return "'" + cell
    return cell


def write_csv(path: Path, header: Sequence[str], rows: Iterable[Sequence[Cell]]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        for row in rows:
            writer.writerow([spreadsheet_safe(cell) for cell in row])


def grant_list_note(listed_total: int, funder: store.Funder) -> str:
    if list_accounts_for_total(listed_total, funder.declared_total_paid):
        return "Every grant listed"
    return f"Only ${listed_total:,} of the ${funder.declared_total_paid:,} paid is listed"


def usual_amount(grants: Sequence[Grant]) -> float:
    """The middle amount, leaving out grants a filing lists with no amount. 0 when none has one."""
    return median([g.amount for g in grants if g.amount > 0] or [0])


def typical_grant(grants: Sequence[Grant]) -> Cell:
    amounts = [g.amount for g in grants if g.amount > 0]
    if not amounts:
        return NO_AMOUNT
    return ONE_GRANT if len(amounts) == 1 else int(usual_amount(grants))


def funder_rows(ranked: Matches, listed_totals: Dict[store.Funder, int]) -> List[Row]:
    return [
        [funder.name, funder.ein, f"{funder.city}, {funder.state}", funder.tax_year, len(grants),
         sum(g.amount for g in grants), typical_grant(grants),
         "; ".join(f"{g.recipient} (${g.amount:,})"
                   for g in sorted(grants, key=lambda g: g.amount, reverse=True)[:3]),
         APPLY_WORDING[funder.apply.kind], funder.website, funder.apply.how, funder.apply.deadlines,
         funder.apply.restrictions, funder.apply.contact,
         max(listed_totals[funder], funder.declared_total_paid or 0),
         grant_list_note(listed_totals[funder], funder), FUNDER_PAGE.format(ein=funder.ein)]
        for funder, grants in ranked
    ]


def grant_rows(ranked: Matches) -> List[Row]:
    return [
        [funder.name, funder.ein, funder.tax_year, grant.recipient, grant.city, grant.amount, grant.purpose]
        for funder, grants in ranked
        for grant in sorted(grants, key=lambda g: g.amount, reverse=True)
    ]


def tables(conn: sqlite3.Connection, rule: Rule) -> Tuple[List[Row], List[Row]]:
    """The funders table and the grants table for one organization's rule."""
    listed_totals = dict(store.funders(conn))
    matches: Dict[store.Funder, List[Grant]] = defaultdict(list)
    for funder, grant in store.paid_grants(conn):
        if rule.matches(grant):
            matches[funder].append(grant)
    # Foundations whose return says how to apply come first. Among them, any
    # whose grants are too big for this group go last, then it is the most
    # matching grants, then the most money. A longer scoring rule was tried on
    # 115 funders judged by hand (December 2026) and did no better than this.
    ranked = sorted(
        matches.items(),
        key=lambda item: (item[0].apply.kind != APPLY_OPEN, rule.too_big(usual_amount(item[1])),
                          -len(item[1]), -sum(g.amount for g in item[1])),
    )
    return funder_rows(ranked, listed_totals), grant_rows(ranked)


def tabs(funders_table: List[Row], grants_table: List[Row], funder_columns: Sequence[str] = FUNDER_COLUMNS,
         names: Tuple[str, str] = (FUNDERS_TAB, GRANTS_TAB)) -> List[xlsx.Tab]:
    """The two tables as tabs of a workbook, with the team's own columns after the funders."""
    header, widths, choices = with_team_columns(
        funder_columns, {heading: width for heading, width in FUNDER_WIDTHS.items() if heading in funder_columns})
    funders_name, grants_name = names
    return [
        xlsx.Tab(funders_name, header, funders_table, widths, choices, max_lines=LINES_PER_ROW,
                 formats={h: shown for h, shown in FUNDER_FORMATS.items() if h in header}, team=TEAM_COLUMNS),
        xlsx.Tab(grants_name, GRANT_COLUMNS, grants_table, GRANT_WIDTHS, max_lines=LINES_PER_ROW,
                 formats=GRANT_FORMATS),
    ]


def missing_state_note(rule: Rule, built: List[str]) -> Optional[str]:
    """A warning when the database has no foundations based in the organization's own state."""
    if rule.state in built:
        return None
    return (f"Note: the database holds no foundations based in {rule.state} yet, so the results below "
            f"come only from foundations based elsewhere. To add them (10 to 40 minutes): "
            f"python3 -m funders.build --state {rule.state}")


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    folder.add_org_argument(parser)
    org = folder.chosen(parser.parse_args(argv).org)
    try:
        rule = load_rule(org.funder_rule)
    except ValueError as error:
        sys.exit(str(error))

    conn = store.connect()
    if not store.has_filings(conn):
        sys.exit(f"The grants database is empty. Build it first: python3 -m funders.build --state {rule.state}")
    print("Working from:")
    for line in store.coverage(conn):
        print("    " + line)
    note = missing_state_note(rule, store.built_states(conn))
    if note:
        print(note)

    funders_table, grants_table = tables(conn, rule)
    org.out.mkdir(parents=True, exist_ok=True)
    write_csv(org.out / "funders_to_watch.csv", FUNDER_COLUMNS, funders_table)
    write_csv(org.out / "matching_grants.csv", GRANT_COLUMNS, grants_table)
    xlsx.write_workbook(org.out / "funders_to_watch.xlsx", tabs(funders_table, grants_table))
    print(f"{len(funders_table):,} funders, {len(grants_table):,} matching grants -> {org.out}")


if __name__ == "__main__":
    main()
