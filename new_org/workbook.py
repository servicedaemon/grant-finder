"""Build the workbook that becomes an organization's Google Sheet.

Run from the project folder:  python3 -m new_org.workbook orgs/example-park
Add --handed-over when someone else will run the weekly check for the group, or
--one-time when nobody will, so "Start here" doesn't send them to a folder they
don't have or a check that never runs.

Writes orgs/example-park/out/grant_finder.xlsx with five tabs: "Start here",
which opens with the few leads in first_leads.json and tells the team what to
do with each kind; "Open grants", which starts with those same leads and is
filled by the weekly check; "Funders to watch" and "Matching grants" from the
foundation filings; and an empty "Run log". Uploading it to Google Drive and
opening it as a Google Sheet gives the team its sheet in one step.
"""
from __future__ import annotations

import argparse
import sys
from typing import List, Optional, Sequence

from funders import report, store, xlsx
from funders.fit import load_rule
from new_org import first_leads, start_here
from new_org.start_here import RunBy
from open_grants import sheet_layout
from organization import folder

WORKBOOK_FILE = "grant_finder.xlsx"


def sheets(funders_table: List[report.Row], grants_table: List[report.Row],
           run_by: RunBy = RunBy.THE_GROUP, first: Sequence[first_leads.Lead] = ()) -> List[xlsx.Tab]:
    guide = start_here.guide(run_by, first)
    run_log = xlsx.Tab(sheet_layout.RUN_LOG_TAB, sheet_layout.RUN_LOG_COLUMNS, [], sheet_layout.RUN_LOG_WIDTHS,
                       formats=sheet_layout.RUN_LOG_FORMATS)
    return [
        xlsx.Tab(start_here.TAB, start_here.COLUMNS, guide.rows, start_here.WIDTHS,
                 bold_rows=guide.section_rows, page=True, links=guide.links, color=start_here.COLOR),
        xlsx.Tab(sheet_layout.OPEN_GRANTS_TAB, sheet_layout.OPEN_GRANTS_COLUMNS,
                 [first_leads.open_grants_row(lead) for lead in first],
                 sheet_layout.OPEN_GRANTS_WIDTHS, sheet_layout.OPEN_GRANTS_CHOICES,
                 formats=sheet_layout.OPEN_GRANTS_FORMATS, team=sheet_layout.OPEN_GRANTS_TEAM,
                 blank_row_lines=report.LINES_PER_ROW),
        *report.tabs(funders_table, grants_table),
        *([] if run_by is RunBy.NOBODY else [run_log]),
    ]


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("org", help="the organization's folder, such as orgs/example-park")
    care = parser.add_mutually_exclusive_group()
    care.add_argument("--handed-over", dest="run_by", action="store_const", const=RunBy.SOMEONE_ELSE,
                      default=RunBy.THE_GROUP, help="you will run the weekly check for the group")
    care.add_argument("--one-time", dest="run_by", action="store_const", const=RunBy.NOBODY,
                      help="the group gets one finished list, with no weekly check")
    args = parser.parse_args(argv)
    org = folder.chosen(args.org)
    try:
        rule = load_rule(org.funder_rule)
        first = first_leads.load(org.first_leads)
    except ValueError as error:
        sys.exit(str(error))
    funders_table, grants_table = report.tables(store.connect(), rule)
    org.out.mkdir(parents=True, exist_ok=True)
    destination = org.out / WORKBOOK_FILE
    xlsx.write_workbook(destination, sheets(funders_table, grants_table, args.run_by, first))
    print(f"{len(funders_table):,} funders, {len(grants_table):,} matching grants, "
          f"{len(first)} to start with -> {destination}")


if __name__ == "__main__":
    main()
