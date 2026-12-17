"""Build the workbook that becomes an organization's Google Sheet.

Run from the project folder:  python3 -m new_org.workbook orgs/example-park

Writes orgs/example-park/out/grant_finder.xlsx with five tabs: "Start here",
which tells the team what to do with each lead; an empty "Open grants" for the
weekly check to fill; "Funders to watch" and "Matching grants" from the
foundation filings; and an empty "Run log". Uploading it to Google Drive and
opening it as a Google Sheet gives the team its sheet in one step.
"""
from __future__ import annotations

import sys
from typing import List

from funders import report, store, xlsx
from funders.fit import load_rule
from new_org import start_here
from open_grants import sheet_layout
from organization import folder

WORKBOOK_FILE = "grant_finder.xlsx"


def sheets(funders_table: List[report.Row], grants_table: List[report.Row]) -> List[xlsx.Tab]:
    return [
        xlsx.Tab(start_here.TAB, start_here.COLUMNS, start_here.ROWS, start_here.WIDTHS,
                 bold_rows=start_here.SECTION_ROWS, page=True, links=start_here.LINKS, color=start_here.COLOR),
        xlsx.Tab(sheet_layout.OPEN_GRANTS_TAB, sheet_layout.OPEN_GRANTS_COLUMNS, [],
                 sheet_layout.OPEN_GRANTS_WIDTHS, sheet_layout.OPEN_GRANTS_CHOICES,
                 formats=sheet_layout.OPEN_GRANTS_FORMATS, team=sheet_layout.OPEN_GRANTS_TEAM,
                 blank_row_lines=report.LINES_PER_ROW),
        *report.tabs(funders_table, grants_table),
        xlsx.Tab(sheet_layout.RUN_LOG_TAB, sheet_layout.RUN_LOG_COLUMNS, [], sheet_layout.RUN_LOG_WIDTHS,
                 formats=sheet_layout.RUN_LOG_FORMATS),
    ]


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    org = folder.chosen(sys.argv[1])
    try:
        rule = load_rule(org.funder_rule)
    except ValueError as error:
        sys.exit(str(error))
    funders_table, grants_table = report.tables(store.connect(), rule)
    org.out.mkdir(parents=True, exist_ok=True)
    destination = org.out / WORKBOOK_FILE
    xlsx.write_workbook(destination, sheets(funders_table, grants_table))
    print(f"{len(funders_table):,} funders, {len(grants_table):,} matching grants -> {destination}")


if __name__ == "__main__":
    main()
