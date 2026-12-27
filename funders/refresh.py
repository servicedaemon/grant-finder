"""Refresh the funders list in an organization's Google Sheet without losing what its team typed.

"Funders to watch" ends with four columns the team types in. A refresh rebuilds
the list from the newest filings in the database, so funders change places,
some arrive and some leave. Each row is matched by its EIN, the foundation's
permanent IRS number, and Google itself moves the four cells to the funder's
new row, the way copy and paste does. Dates, links, formulas and dropdown
choices arrive exactly as they were; no program retypes what the team wrote.

- A funder in both lists gets the newest filing's facts, and its four cells
  move with it.
- A funder new to the list goes in its ranked place, marked "New".
- A funder that left the list but that the team wrote about stays, at the
  bottom, with the facts it had, marked as kept for the team's notes.
- A funder that left the list with nothing typed beside it is dropped.

The old tabs are kept, hidden, as a backup. Nothing is deleted.

Claude runs this in steps with the Google Sheets tools, following
funders/refresh_steps.md. Every step reads and writes
files in the organization's out/refresh/ folder:

    python3 -m funders.refresh plan --org orgs/example-park
    python3 -m funders.refresh requests --org orgs/example-park
    python3 -m funders.refresh check --org orgs/example-park
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import sqlite3
import sys
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from funders import report, store, xlsx
from funders.fit import load_rule
from funders.report import EIN_AT, KEPT_MARK, NEW_MARK
from funders.xlsx import Cell, column_letters
from organization import folder
from organization.sheet import STATUS, TEAM_COLUMNS


# The refreshed tabs arrive in the Sheet under these names, and take the real
# names only once the team's cells are on them.
STAGING_FUNDERS = "Refreshed funders"
STAGING_GRANTS = "Refreshed grants"
WORKBOOK = "refreshed_funders.xlsx"

# The layouts "Funders to watch" can have: as setup made it, and once a refresh
# has added its column.
SETUP_LAYOUT = tuple(report.FUNDER_COLUMNS + TEAM_COLUMNS)
REFRESHED_LAYOUT = tuple(report.REFRESHED_FUNDER_COLUMNS + TEAM_COLUMNS)
# Sheets made before 21 December 2026 have no "Website" column. A refresh gives them one.
SETUP_LAYOUT_WITHOUT_WEBSITES = tuple(h for h in SETUP_LAYOUT if h != "Website")
REFRESHED_LAYOUT_WITHOUT_WEBSITES = tuple(h for h in REFRESHED_LAYOUT if h != "Website")
LAYOUTS = (SETUP_LAYOUT, REFRESHED_LAYOUT, SETUP_LAYOUT_WITHOUT_WEBSITES, REFRESHED_LAYOUT_WITHOUT_WEBSITES)

# What Claude reads from the tab, each saved as the tool returned it. The
# header is the whole first row, so a column someone added shows up.
FIRST_TEAM_READ = min(layout.index(STATUS) for layout in LAYOUTS)  # column Q, the earliest the team's can start
READS = {
    "header.json": "1:1",
    "eins.json": f"{column_letters(EIN_AT)}1:{column_letters(EIN_AT)}",
    # Far past any real tab: Google gives back everything up to the tab's last column, and says which that was.
    "team.json": f"{column_letters(FIRST_TEAM_READ)}1:ZZ",
}
# The same reads are saved three times: before the plan, again just before the
# change (to see that nobody typed in between) and after it, to check.
BEFORE, AGAIN, AFTER = "before", "again", "after"
PLAN = "plan.json"
TABS = "tabs.json"
REQUESTS = "requests.json"

# A kept row's long text would make it fill the screen, so it is cut like the
# workbook's rows, to report.LINES_PER_ROW lines.
PIXELS_PER_POINT = 4 / 3  # Sheets sizes rows in pixels; the workbook sizes them in points
KEPT_ROW_PIXELS = round(xlsx.cut_row_height(report.LINES_PER_ROW) * PIXELS_PER_POINT)


class Fate(Enum):
    """What happens to a funder's row in a refresh."""
    CARRIED = "in both lists"
    NEW = "new to the list"
    KEPT = "left the list, kept for the team's notes"


@dataclass(frozen=True)
class SheetRow:
    """One row of "Funders to watch" as the Sheet showed it."""
    number: int  # its row number in the Sheet; the header is row 1
    ein_text: str  # column B, as shown
    team: Tuple[str, ...]  # the team's four cells, as shown

    @property
    def ein(self) -> Optional[str]:
        return ein_of(self.ein_text)

    @property
    def written_on(self) -> bool:
        return any(cell.strip() for cell in self.team)


@dataclass(frozen=True)
class TabRead:
    header: Tuple[str, ...]
    rows: Tuple[SheetRow, ...]  # only rows with an EIN or team text

    @property
    def team_start(self) -> int:
        return self.header.index(STATUS)


@dataclass(frozen=True)
class Placement:
    """One row of the refreshed tab."""
    fate: Fate
    cells: Tuple[Cell, ...]  # what the program writes, left of the team's columns
    old: Optional[SheetRow]  # the row it was on before, if any

    def __post_init__(self) -> None:
        if (self.old is None) != (self.fate is Fate.NEW):
            raise ValueError("Only a new funder comes without an earlier row")
        if self.fate is Fate.KEPT and not self.old.written_on:
            raise ValueError("A funder that left the list is kept only for what the team wrote")


@dataclass(frozen=True)
class Move:
    """The team's cells on one old row, and the row of the refreshed tab they go to."""
    old_row: int
    new_row: int
    team: Tuple[str, ...]
    whole_row: bool  # a kept funder: its other columns come over too


@dataclass(frozen=True)
class Plan:
    made_on: str
    old_header: Tuple[str, ...]
    snapshot: Tuple[SheetRow, ...]  # the tab as it was read for the plan
    moves: Tuple[Move, ...]
    eins: Tuple[Optional[str], ...]  # the EIN each row of the refreshed tab should show, from row 2

    def to_json(self) -> str:
        return json.dumps({
            "made_on": self.made_on, "old_header": list(self.old_header),
            "snapshot": [[row.number, row.ein_text, list(row.team)] for row in self.snapshot],
            "moves": [[m.old_row, m.new_row, list(m.team), m.whole_row] for m in self.moves],
            "eins": list(self.eins),
        }, indent=1)

    @classmethod
    def from_json(cls, text: str) -> "Plan":
        data = json.loads(text)
        return cls(data["made_on"], tuple(data["old_header"]),
                   tuple(SheetRow(n, ein, tuple(team)) for n, ein, team in data["snapshot"]),
                   tuple(Move(old, new, tuple(team), whole) for old, new, team, whole in data["moves"]),
                   tuple(data["eins"]))


@dataclass(frozen=True)
class TabInfo:
    sheet_id: int
    title: str
    index: int


def ein_of(text: str) -> Optional[str]:
    """The nine digits of an EIN, however it is written, or None if the text is not one."""
    if re.search(r"[^\d\s-]", text):
        return None
    digits = re.sub(r"\D", "", text)
    # A spreadsheet that took an EIN for a number drops its leading zeros.
    return digits.zfill(9) if 0 < len(digits) <= 9 else None


# ---- Reading what Claude saved from the Sheet ------------------------------------------------

def _unwrapped(path: Path) -> object:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValueError(f"There is no {path}. Save the tool's result there first.") from None
    except json.JSONDecodeError as error:
        raise ValueError(f"{path} is not the tool's result as it returned it: {error}") from None
    # A long tool result saved by the app arrives as a list of text blocks.
    if isinstance(data, list) and data and isinstance(data[0], dict) and "text" in data[0]:
        return json.loads(data[0]["text"])
    return data


def _shown(cell: object) -> str:
    if isinstance(cell, float) and cell.is_integer():
        return str(int(cell))
    return cell if isinstance(cell, str) else str(cell)


@dataclass(frozen=True)
class SavedRange:
    values: List[List[str]]
    last_column: str  # where the range stopped: the tab's own edge, when it was asked for with no end
    last_row: str


def saved_range(path: Path, asked: str) -> SavedRange:
    """One range of "Funders to watch", checked to start where the one that was asked for starts."""
    data = _unwrapped(path)
    if not isinstance(data, dict) or "range" not in data:
        raise ValueError(f"{path} does not hold a range read from the Sheet.")
    tab, _, cells = str(data["range"]).rpartition("!")
    start = re.match(r"[A-Z]*\d*", asked).group()
    first_cell = "A1" if start == "1" else start  # a whole row comes back as A1:Z1
    if tab.strip("'") != report.FUNDERS_TAB or cells.split(":")[0] != first_cell:
        raise ValueError(f"{path} holds {data['range']}, where it should hold "
                         f"'{report.FUNDERS_TAB}'!{asked}. Read that range and save it there.")
    values = data.get("values", [])  # an empty range comes back with no values at all
    last_column, last_row = re.match(r"([A-Z]*)(\d*)$", cells.split(":")[-1]).groups()
    return SavedRange([[_shown(cell) for cell in row] for row in values], last_column, last_row)


def _refuse_a_short_team_read(saved: Dict[str, SavedRange]) -> None:
    """Notes past the end of a short read would be left behind without a word."""
    team, header, eins = saved["team.json"], saved["header.json"], saved["eins.json"]
    for what, got, edge in (("column", team.last_column, header.last_column), ("row", team.last_row, eins.last_row)):
        if got != edge:
            raise ValueError(f"team.json stops at {what} {got}, and the tab goes on to {what} {edge}. Read "
                             f"'{report.FUNDERS_TAB}'!{READS['team.json']} again and save it there.")


def _layout_problem(header: Tuple[str, ...]) -> str:
    # Compared with the layout it is closest to, so the message names the column that differs.
    expected = max(LAYOUTS, key=lambda layout: sum(a == b for a, b in zip(layout, header)))
    for i in range(max(len(header), len(expected))):
        got = header[i] if i < len(header) else ""
        want = expected[i] if i < len(expected) else ""
        if got != want:
            where = f'Column {column_letters(i)} of "{report.FUNDERS_TAB}"'
            if not want:
                return f'{where} is headed "{got}", where the grant finder expects no column at all.'
            return f'{where} is headed "{got}", where the grant finder expects "{want}".'
    return ""


def read_tab(saved: Path) -> TabRead:
    """The tab as three saved reads show it. Refuses a layout the grant finder did not make."""
    ranges = {name: saved_range(saved / name, asked) for name, asked in READS.items()}
    values = {name: read.values for name, read in ranges.items()}
    header = tuple(values["header.json"][0]) if values["header.json"] else ()
    while header and not header[-1]:
        header = header[:-1]
    if header not in LAYOUTS:
        raise ValueError(_layout_problem(header) + " Put the columns back the way they were, or tell the "
                         "person what differs and stop: the refresh matches columns by place.")
    _refuse_a_short_team_read(ranges)
    offset = header.index(STATUS) - FIRST_TEAM_READ
    eins, team = values["eins.json"], values["team.json"]
    if not team or tuple(team[0][offset:offset + len(TEAM_COLUMNS)]) != tuple(TEAM_COLUMNS):
        raise ValueError(f"{saved / 'team.json'} does not start with the team's headings. Read "
                         f"'{report.FUNDERS_TAB}'!{READS['team.json']} again and save it there.")
    beyond = offset + len(TEAM_COLUMNS)
    for i, cells in enumerate(team[1:], start=2):
        stray = [j for j, cell in enumerate(cells[beyond:], start=FIRST_TEAM_READ + beyond) if cell.strip()]
        if stray:
            raise ValueError(f'Row {i} of "{report.FUNDERS_TAB}" has something in column {column_letters(stray[0])}, '
                             f"which has no heading, so a refresh would leave it behind. Ask the person to move it "
                             f'into "Notes", then start again.')
    rows = []
    for i in range(1, max(len(eins), len(team))):
        ein_text = eins[i][0] if i < len(eins) and eins[i] else ""
        cells = team[i][offset:offset + len(TEAM_COLUMNS)] if i < len(team) else []
        row = SheetRow(i + 1, ein_text, tuple(cells) + ("",) * (len(TEAM_COLUMNS) - len(cells)))
        if row.ein_text.strip() or row.written_on:
            rows.append(row)
    return TabRead(header, tuple(rows))


def tab_infos(path: Path) -> List[TabInfo]:
    """Every tab of the spreadsheet, from the tool's reply listing their properties."""
    data = _unwrapped(path)
    if isinstance(data, dict) and "content" in data:
        data = data["content"]
    try:
        return [TabInfo(int(sheet["properties"]["sheetId"]), sheet["properties"]["title"],
                        int(sheet["properties"].get("index", 0)))
                for sheet in data["sheets"]]
    except (KeyError, TypeError, ValueError):
        raise ValueError(f"{path} does not list the spreadsheet's tabs with their ids, titles and places.") from None


# ---- The merge ----------------------------------------------------------------------------------

def merge(new_table: Sequence[report.Row], old: TabRead) -> Tuple[List[Placement], List[SheetRow]]:
    """The refreshed tab's rows in order, and the old rows that are dropped."""
    chosen: Dict[str, SheetRow] = {}  # one old row per EIN: the one the team wrote on
    for row in old.rows:
        if row.ein is None:
            continue
        held = chosen.get(row.ein)
        if held is not None and held.written_on and row.written_on:
            raise ValueError(f"Rows {held.number} and {row.number} are both the funder with EIN {row.ein}, and "
                             f"both have something in the team's columns. Ask the person to move what is on one "
                             f"row into the other and clear the first, then start again.")
        if held is None or (row.written_on and not held.written_on):
            chosen[row.ein] = row

    listed = {cells[EIN_AT] for cells in new_table}
    placements = [Placement(Fate.CARRIED, (*cells, ""), chosen[cells[EIN_AT]]) if cells[EIN_AT] in chosen
                  else Placement(Fate.NEW, (*cells, NEW_MARK), None)
                  for cells in new_table]
    dropped = []
    for row in old.rows:
        if row.ein in listed and chosen[row.ein] is row:
            continue
        if row.written_on:
            # Its other columns are copied over from the old row as they were.
            placements.append(Placement(Fate.KEPT, ("",) * len(report.FUNDER_COLUMNS) + (KEPT_MARK,), row))
        else:
            dropped.append(row)
    return placements, dropped


def make_plan(placements: Sequence[Placement], old: TabRead, made_on: str) -> Plan:
    moves = tuple(Move(p.old.number, new_row, p.old.team, p.fate is Fate.KEPT)
                  for new_row, p in enumerate(placements, start=2) if p.old is not None and p.old.written_on)
    eins = tuple(p.old.ein if p.fate is Fate.KEPT else p.cells[EIN_AT] for p in placements)
    return Plan(made_on, old.header, old.rows, moves, eins)


# ---- The change, as one batch of Sheets requests ----------------------------------------------

def _runs(pairs: Iterable[Tuple[int, int]]) -> List[Tuple[int, int, int]]:
    """(from, to) pairs of rows or columns gathered into (first from, first to, count) wherever both run on together."""
    runs: List[List[int]] = []
    for old_row, new_row in sorted(pairs):
        if runs and runs[-1][0] + runs[-1][2] == old_row and runs[-1][1] + runs[-1][2] == new_row:
            runs[-1][2] += 1
        else:
            runs.append([old_row, new_row, 1])
    return [(a, b, n) for a, b, n in runs]


def _grid(sheet_id: int, row: int, count: int, first_column: int, columns: int) -> dict:
    return {"sheetId": sheet_id, "startRowIndex": row - 1, "endRowIndex": row - 1 + count,
            "startColumnIndex": first_column, "endColumnIndex": first_column + columns}


def _one(tabs: Sequence[TabInfo], what: str, fits) -> TabInfo:
    found = [tab for tab in tabs if fits(tab.title)]
    if len(found) != 1:
        raise ValueError(f"Expected one tab {what}, and the spreadsheet has {len(found)}: "
                         f"{[tab.title for tab in found]}. A tab left from an earlier try has to go first.")
    return found[0]


def _is_copy_of(staging: str, title: str) -> bool:
    """Google names a copy "Copy of X" or "Copy of X 2". A team's own "X budget" is not one."""
    return re.search(rf"(^|\s){re.escape(staging)}( \d+)?$", title) is not None


def backup_title(tab: str, made_on: str, titles: Sequence[str]) -> str:
    """The name an old tab is kept under, hidden, unlike any tab already there."""
    title, n = f"{tab} before {made_on}", 2
    while title in titles:
        title, n = f"{tab} before {made_on} ({n})", n + 1
    return title


def requests(plan: Plan, tabs: Sequence[TabInfo]) -> List[dict]:
    """Everything that changes in the Sheet, in order. Google applies all of it or none of it."""
    old = _one(tabs, f'named "{report.FUNDERS_TAB}"', lambda title: title == report.FUNDERS_TAB)
    old_grants = _one(tabs, f'named "{report.GRANTS_TAB}"', lambda title: title == report.GRANTS_TAB)
    new = _one(tabs, f'copied from "{STAGING_FUNDERS}"', lambda title: _is_copy_of(STAGING_FUNDERS, title))
    new_grants = _one(tabs, f'copied from "{STAGING_GRANTS}"', lambda title: _is_copy_of(STAGING_GRANTS, title))
    old_team = plan.old_header.index(STATUS)
    new_team = REFRESHED_LAYOUT.index(STATUS)
    batch = [
        {"copyPaste": {"source": _grid(old.sheet_id, a, n, old_team, len(TEAM_COLUMNS)),
                       "destination": _grid(new.sheet_id, b, n, new_team, len(TEAM_COLUMNS)),
                       "pasteType": "PASTE_NORMAL"}}
        for a, b, n in _runs((m.old_row, m.new_row) for m in plan.moves)
    ]
    kept = [m for m in plan.moves if m.whole_row]
    # Column by column under the same heading: the old tab may lack one the new tab has.
    columns = _runs((plan.old_header.index(heading), i) for i, heading in enumerate(report.FUNDER_COLUMNS)
                    if heading in plan.old_header)
    for a, b, n in _runs((m.old_row, m.new_row) for m in kept):
        batch += [{"copyPaste": {"source": _grid(old.sheet_id, a, n, from_column, width),
                                 "destination": _grid(new.sheet_id, b, n, to_column, width),
                                 "pasteType": "PASTE_NORMAL"}}
                  for from_column, to_column, width in columns]
    for _, b, n in _runs((m.new_row, m.new_row) for m in kept):
        batch.append({"updateDimensionProperties": {
            "range": {"sheetId": new.sheet_id, "dimension": "ROWS", "startIndex": b - 1, "endIndex": b - 1 + n},
            "properties": {"pixelSize": KEPT_ROW_PIXELS}, "fields": "pixelSize"}})
    titles = [tab.title for tab in tabs]
    batch += [
        {"updateSheetProperties": {
            "properties": {"sheetId": tab.sheet_id, "title": backup_title(tab.title, plan.made_on, titles),
                           "hidden": True},
            "fields": "title,hidden"}}
        for tab in (old, old_grants)
    ]
    # The copies arrived at the end, so both move left: into the old funders tab's place, pushing it on.
    batch += [
        {"updateSheetProperties": {"properties": {"sheetId": new.sheet_id, "title": report.FUNDERS_TAB,
                                                  "index": old.index}, "fields": "title,index"}},
        {"updateSheetProperties": {"properties": {"sheetId": new_grants.sheet_id, "title": report.GRANTS_TAB,
                                                  "index": old.index + 1}, "fields": "title,index"}},
    ]
    return batch


def changed_since(plan: Plan, again: TabRead) -> str:
    """Where the tab now differs from how it was read for the plan, or "" if it does not."""
    if again.header != plan.old_header:
        return "Its headings changed."
    before = {row.number: row for row in plan.snapshot}
    now = {row.number: row for row in again.rows}
    for number in sorted(set(before) | set(now)):
        if before.get(number) != now.get(number):
            return f"Row {number} changed."
    return ""


def check(plan: Plan, after: TabRead) -> List[str]:
    """Every way the refreshed tab differs from the plan. Empty when all is where it should be."""
    if after.header != REFRESHED_LAYOUT:
        return [_layout_problem(after.header) or "The refreshed tab's headings are not the expected ones."]
    problems = []
    rows = {row.number: row for row in after.rows}
    for number, ein in enumerate(plan.eins, start=2):
        shown = rows[number].ein if number in rows else None
        if shown != ein:
            problems.append(f"Row {number} shows EIN {shown}, where the plan put {ein}.")
    for row in after.rows:
        if row.number > len(plan.eins) + 1 and row.ein_text.strip():
            problems.append(f"Row {row.number} shows EIN {row.ein_text}, below the last row the plan made.")
    moved = {move.new_row: move for move in plan.moves}
    for number in sorted(set(moved) | {row.number for row in after.rows if row.written_on}):
        expected = moved[number].team if number in moved else ("",) * len(TEAM_COLUMNS)
        found = rows[number].team if number in rows else ("",) * len(TEAM_COLUMNS)
        if found != expected:
            problems.append(f"Row {number} holds {list(found)} in the team's columns, where it should hold "
                            f"{list(expected)}.")
    return problems


# ---- The three steps ----------------------------------------------------------------------------

def _listed(names: List[str], most: int = 10) -> str:
    shown = "; ".join(names[:most])
    return shown + (f"; and {len(names) - most} more" if len(names) > most else "")


def plan_step(org: folder.OrgFolder, work: Path, today: str, conn: sqlite3.Connection) -> None:
    rule = load_rule(org.funder_rule)
    if rule.state not in store.built_states(conn):
        raise ValueError(f"The database has not finished reading {rule.state}'s foundations, so a refresh would "
                         f"drop most of the list. Build it first: python3 -m funders.build --state {rule.state}")
    old = read_tab(work / BEFORE)
    funders_table, grants_table = report.tables(conn, rule)
    placements, dropped = merge(funders_table, old)
    plan = make_plan(placements, old, today)
    (work / PLAN).write_text(plan.to_json(), encoding="utf-8")
    xlsx.write_workbook(work / WORKBOOK, report.tabs([p.cells for p in placements], grants_table,
                                                     report.REFRESHED_FUNDER_COLUMNS,
                                                     (STAGING_FUNDERS, STAGING_GRANTS)))

    known = {funder.ein: funder.name for funder, _ in store.funders(conn)}

    def name_of(row: SheetRow) -> str:
        return known.get(row.ein or "", f"row {row.number}")

    new_names = [str(p.cells[0]) for p in placements if p.fate is Fate.NEW]
    kept_names = [name_of(p.old) for p in placements if p.fate is Fate.KEPT]
    counts = {fate: sum(1 for p in placements if p.fate is fate) for fate in Fate}
    print("Working from:")
    for line in store.coverage(conn):
        print("    " + line)
    print(f"Before: {sum(1 for row in old.rows if row.ein):,} funders. After: {len(funders_table):,} funders "
          f"and {len(grants_table):,} matching grants, plus {counts[Fate.KEPT]} kept for the team's notes.")
    print(f"In both lists: {counts[Fate.CARRIED]:,}. The team wrote on {sum(1 for m in plan.moves if not m.whole_row)} "
          f"of them; those cells move with their funder.")
    print(f"Rows with something in the team's columns, as read: {len(plan.moves)}: "
          f"{', '.join(str(m.old_row) for m in sorted(plan.moves, key=lambda m: m.old_row)) or 'none'}")
    print(f"New, marked \"{NEW_MARK}\": {counts[Fate.NEW]:,}. {_listed(new_names)}".rstrip())
    print(f"Left the list but kept at the bottom for the team's notes: {counts[Fate.KEPT]}. "
          f"{_listed(kept_names, most=50)}".rstrip())
    print(f"Left the list with nothing typed beside them, so dropped: {len(dropped):,}. "
          f"{_listed([name_of(row) for row in dropped])}".rstrip())
    for row in old.rows:
        if row.ein is None and row.ein_text.strip():
            print(f"Note: row {row.number} has {row.ein_text!r} where its EIN should be.")
        elif row.ein is None:
            print(f"Note: row {row.number} has something in the team's columns but no EIN; it is kept as it is.")
        elif row.ein not in known:
            print(f"Note: row {row.number}'s EIN {row.ein} is not a foundation in the database. "
                  f"If someone added the row by hand, that is expected.")
    print(f"Wrote {work / WORKBOOK} and {work / PLAN}")


def load_plan(work: Path) -> Plan:
    try:
        return Plan.from_json((work / PLAN).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValueError(f"There is no {work / PLAN}. Run the plan step first.") from None


def requests_step(work: Path) -> None:
    plan = load_plan(work)
    changed = changed_since(plan, read_tab(work / AGAIN))
    if changed:
        raise ValueError(f'"{report.FUNDERS_TAB}" changed after the plan was made. {changed} Nothing was changed '
                         f"in the Sheet. Make sure nobody is typing in it, then start again from the plan.")
    batch = requests(plan, tab_infos(work / TABS))
    (work / REQUESTS).write_text(json.dumps(batch), encoding="utf-8")
    print(f"{len(batch)} requests, in {work / REQUESTS}. Send them in one call, as they are:")
    print(json.dumps(batch))


def check_step(work: Path) -> None:
    plan = load_plan(work)
    problems = check(plan, read_tab(work / AFTER))
    if problems:
        raise ValueError("The refreshed tab is not as planned:\n" + "\n".join(problems[:20]) +
                         f'\nThe old tab is still there, hidden, under a name that starts "{report.FUNDERS_TAB} before".')
    print(f"All {len(plan.eins):,} rows are in place, and the team's cells on all {len(plan.moves)} rows they "
          f"wrote on are beside the same funder, word for word.")


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("step", choices=["plan", "requests", "check"])
    folder.add_org_argument(parser)
    args = parser.parse_args(argv)
    org = folder.chosen(args.org)
    work = org.out / "refresh"
    try:
        if args.step == "plan":
            work.mkdir(parents=True, exist_ok=True)
            plan_step(org, work, datetime.date.today().isoformat(), store.connect())
        elif args.step == "requests":
            requests_step(work)
        else:
            check_step(work)
    except ValueError as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
