"""The tabs and columns of the Google Sheet the weekly check writes to.

The weekly instructions (new_org/templates/weekly_run_prompt.md) and the setup
instructions name these same tabs, columns and the formula; tests keep them
in step.
"""
from organization.sheet import TEAM_COLUMNS, with_team_columns

OPEN_GRANTS_TAB = "Open grants"
# A to I are written by the weekly check.
WRITTEN_COLUMNS = ["Opportunity", "Funder", "Amount", "Deadline", "Who can apply", "Why it might fit",
                   "Link", "Source", "First seen"]
DAYS_LEFT = "Days left"
# Column J counts down to each deadline in column D. One formula does it for
# every row, and it sits in the header cell (J1): the header row is frozen, so
# the formula stays put when someone sorts the rows under it.
DAYS_LEFT_FORMULA = '={"Days left";ARRAYFORMULA(IF(ISNUMBER(D2:D),D2:D-TODAY(),))}'
# The columns after J belong to the team. The first column stays in view as
# people scroll right, so it is kept narrow enough to leave room on a phone.
OPEN_GRANTS_COLUMNS, OPEN_GRANTS_WIDTHS, OPEN_GRANTS_CHOICES = with_team_columns(
    WRITTEN_COLUMNS + [DAYS_LEFT],
    {"Opportunity": 28, "Funder": 26, "Amount": 22, "Deadline": 14, "Who can apply": 46,
     "Why it might fit": 46, "Link": 30, "Source": 14, "First seen": 12, DAYS_LEFT: 10})
OPEN_GRANTS_FORMATS = {"Deadline": "date", "First seen": "date", DAYS_LEFT: "days", "Link": "link"}
OPEN_GRANTS_TEAM = TEAM_COLUMNS

RUN_LOG_TAB = "Run log"
RUN_LOG_COLUMNS = ["Run date", "Rows added", "Notes"]
RUN_LOG_WIDTHS = {"Run date": 12, "Rows added": 12, "Notes": 110}
RUN_LOG_FORMATS = {"Run date": "date"}
