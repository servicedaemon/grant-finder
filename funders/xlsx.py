"""Write tables to an .xlsx workbook using only Python's standard library.

Why .xlsx and not .csv for the Google Sheet: a CSV has no types, so a
spreadsheet guesses, and text such as "MAY 1" or "=..." from a filing can turn
into a date or a formula. An .xlsx says outright which cells are text and
which are numbers, so nothing is guessed.
"""
from __future__ import annotations

import datetime
import re
import zipfile
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Collection, Iterable, List, Mapping, Sequence, Union
from xml.sax.saxutils import escape, quoteattr

Cell = Union[str, int]


# What a spreadsheet will not take without asking to "repair" the file.
TAB_NAME_LENGTH = 31
TAB_NAME_FORBIDDEN = set("[]:*?/\\")
CHOICES_LENGTH = 255

# What a column's cells can show besides text, and the look each one takes:
#   money  whole dollars: $29,608
#   date   a date the team reads easily: Feb 3, 2027 (a cell of words stays words)
#   days   a count of days, centered; gold from 0 to 14, grey once it has passed
#   link   a web address, kept on one line so it never makes a row taller
LOOK_OF_FORMAT = {"money": "money", "date": "date", "days": "days", "link": "one line"}
FORMATS = tuple(LOOK_OF_FORMAT)


@dataclass(frozen=True)
class Tab:
    """One tab of the workbook. Its first row is the header: bold, and frozen in place."""
    name: str
    header: Sequence[str]
    rows: Iterable[Sequence[Cell]]
    # Width in characters for the columns that need more room than a
    # spreadsheet's default, by heading. Text in those columns wraps.
    widths: Mapping[str, int] = field(default_factory=dict)
    # The choices a column offers as a dropdown, by heading. They are a help,
    # not a rule: people can still type something else.
    choices: Mapping[str, Sequence[str]] = field(default_factory=dict)
    # Rows to print in bold like the header, counted from 0: the headings
    # inside a tab that is read as a page.
    bold_rows: Collection[int] = ()
    # In a long list, one cell of long text would make its row fill the
    # screen. A row is kept to this many lines; the rest of the text is still
    # in the cell and shows when it is clicked. 0 lets every row grow.
    max_lines: int = 0
    # What a column shows, by heading: one of FORMATS.
    formats: Mapping[str, str] = field(default_factory=dict)
    # The team's own columns, by heading. Their headings are tinted coral, the
    # person's color, so it is plain which columns are for the team to fill in.
    team: Collection[str] = ()
    # A tab that is read like a page rather than scanned like a list: larger
    # type, a paper margin on either side, light lines between its rows and
    # after its first column, each row as tall as its text, and a thin black
    # bar above each bold row, whose first cell is its heading. A list keeps
    # its first column in view as well as its header, and has a filter, so any
    # column can be sorted from its heading. A page has no dropdowns, formats
    # or line limits: those are for lists.
    page: bool = False
    # On a page, links from a row's first cell to another tab, by row (counted
    # from 0). The cell keeps its words; they become the link.
    links: Mapping[int, str] = field(default_factory=dict)
    # The tab's color in the row of tabs, as RRGGBB, or "" for none.
    color: str = ""
    # Rows not written yet are made this many lines tall, so the rows the
    # weekly check adds later are as short as the rest. 0 leaves them to fit.
    # Rows written now are sized by max_lines, as before.
    blank_row_lines: int = 0

    def __post_init__(self) -> None:
        if not self.name or len(self.name) > TAB_NAME_LENGTH or TAB_NAME_FORBIDDEN & set(self.name):
            raise ValueError(f"A tab's name must be 1 to {TAB_NAME_LENGTH} characters with none of "
                             f"[ ] : * ? / \\, not {self.name!r}")
        if len(set(self.header)) != len(self.header):
            raise ValueError(f'The tab "{self.name}" has two columns with the same heading')
        # Kept as a tuple so the rows can be read more than once, whatever they arrived as.
        object.__setattr__(self, "rows", tuple(tuple(row) for row in self.rows))
        for row in self.rows:
            if len(row) > len(self.header):
                raise ValueError(f'A row of the tab "{self.name}" has more cells than the tab has columns')
            if any(type(cell) not in (str, int) for cell in row):
                raise ValueError(f'Every cell of the tab "{self.name}" must be text or a whole number')
        for heading in (*self.widths, *self.choices, *self.formats, *self.team):
            if heading not in self.header:
                raise ValueError(f'The tab "{self.name}" has no column "{heading}"')
        for heading, offered in self.choices.items():
            if any('"' in choice or "," in choice for choice in offered):
                raise ValueError(f'The choices for "{heading}" cannot contain a comma or a double quote')
            if len(",".join(offered)) > CHOICES_LENGTH:
                raise ValueError(f'The choices for "{heading}" are too long for a dropdown: '
                                 f"keep them to {CHOICES_LENGTH} characters in all")
        if any(not 0 <= row < len(self.rows) for row in self.bold_rows):
            raise ValueError(f'The tab "{self.name}" has no such row to print in bold')
        if self.max_lines < 0 or self.blank_row_lines < 0:
            raise ValueError("A number of lines cannot be less than 0")
        for heading, shown in self.formats.items():
            if shown not in FORMATS:
                raise ValueError(f'"{heading}" asks for "{shown}"; a column can show one of {", ".join(FORMATS)}')
        if self.page and (self.max_lines or self.blank_row_lines or self.formats or self.choices):
            raise ValueError(f'The tab "{self.name}" is a page: line limits, formats and dropdowns are for lists')
        if self.links and not self.page:
            raise ValueError(f'The tab "{self.name}" is a list: only a page links to other tabs')
        for row in self.links:
            if not 0 <= row < len(self.rows) or row in self.bold_rows:
                raise ValueError(f'The tab "{self.name}" has no such row to link from: a link needs a row '
                                 "that is not a heading")
            if not self.rows[row] or not isinstance(self.rows[row][0], str) or not self.rows[row][0]:
                raise ValueError(f'Row {row} of the tab "{self.name}" has no words in its first cell to link')
        if self.color and not re.fullmatch("[0-9A-F]{6}", self.color):
            raise ValueError(f"A tab's color is six hex digits in capitals, not {self.color!r}")


MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
STYLES_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"
PACKAGE_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
XML_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'

# Characters XML 1.0 does not allow at all.
UNWRITABLE = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def date_cell(day: datetime.date) -> int:
    """A date as a spreadsheet stores one: days since December 30, 1899. Its column needs the "date" format."""
    return (day - datetime.date(1899, 12, 30)).days


def column_letters(index: int) -> str:
    """0 -> A, 25 -> Z, 26 -> AA."""
    letters = ""
    index += 1
    while index:
        index, remainder = divmod(index - 1, 26)
        letters = chr(ord("A") + remainder) + letters
    return letters


# The palette is the demo film's: warm paper for headings, coral (the
# person's color) for the team's columns, gold for a deadline that is close.
# A page adds a light grey for the lines between its rows and black for the
# bars between its sections, as they were drawn by hand on a Start here tab
# (2026-12-16).
PAPER, CORAL_TINT, GOLD, PASSED, LINE, INK = "F3EEE4", "F8E0D8", "FBE3A1", "9A948A", "D9D9D9", "000000"
FONTS = ['<font><sz val="11"/><name val="Arial"/></font>',
         '<font><b/><sz val="11"/><name val="Arial"/></font>',
         '<font><sz val="12"/><name val="Arial"/></font>',
         '<font><b/><sz val="12"/><name val="Arial"/></font>',
         '<font><u/><sz val="12"/><name val="Arial"/></font>']
BODY, BOLD, PAGE, PAGE_BOLD, PAGE_LINK = range(len(FONTS))
# The first two fills are the ones every workbook starts with.
FILLS = ['<fill><patternFill patternType="none"/></fill>', '<fill><patternFill patternType="gray125"/></fill>',
         *(f'<fill><patternFill patternType="solid"><fgColor rgb="FF{color}"/></patternFill></fill>'
           for color in (PAPER, CORAL_TINT, INK))]
NO_FILL, _, PAPER_FILL, CORAL_FILL, INK_FILL = range(len(FILLS))


def _border(*sides: str) -> str:
    """A thin light line on each side named. Every side is listed, in the order the file format requires."""
    return "<border>" + "".join(f'<{side} style="thin"><color rgb="FF{LINE}"/></{side}>' if side in sides
                                else f"<{side}/>" for side in ("left", "right", "top", "bottom", "diagonal")) + "</border>"


BORDERS = [_border(), _border("top", "bottom"), _border("top", "bottom", "right"), _border("bottom"),
           _border("right"), _border("left")]
NO_LINES, ROW_LINES, ROW_AND_COLUMN_LINES, LINE_BELOW, LINE_RIGHT, LINE_LEFT = range(len(BORDERS))
# Ids below 164 are a spreadsheet's own formats.
NUMBER_FORMATS = ['"$"#,##0', "mmm d, yyyy"]
MONEY_FORMAT, DATE_FORMAT = range(164, 164 + len(NUMBER_FORMATS))

_TOP = '<alignment vertical="top"/>'
_TOP_WRAPPED = '<alignment vertical="top" wrapText="1"/>'
_MIDDLE_WRAPPED = '<alignment vertical="center" wrapText="1"/>'
# Each look: (font, fill, number format, alignment, lines). Its place in this
# table is its number in the styles file.
LOOKS = {
    "default": (BODY, NO_FILL, 0, "", NO_LINES),
    "header": (BOLD, PAPER_FILL, 0, _MIDDLE_WRAPPED, NO_LINES),
    "team header": (BOLD, CORAL_FILL, 0, _MIDDLE_WRAPPED, NO_LINES),
    "wrapped": (BODY, NO_FILL, 0, _TOP_WRAPPED, NO_LINES),
    "one line": (BODY, NO_FILL, 0, _TOP, NO_LINES),
    "money": (BODY, NO_FILL, MONEY_FORMAT, _TOP, NO_LINES),
    "date": (BODY, NO_FILL, DATE_FORMAT, '<alignment horizontal="left" vertical="top" wrapText="1"/>', NO_LINES),
    "days": (BODY, NO_FILL, 0, '<alignment horizontal="center" vertical="top"/>', NO_LINES),
    # A page's columns, then its header, rows, section bars and margins.
    "page": (PAGE, NO_FILL, 0, _TOP_WRAPPED, NO_LINES),
    "page header": (BOLD, PAPER_FILL, 0, _MIDDLE_WRAPPED, LINE_BELOW),
    "page text": (PAGE, NO_FILL, 0, _TOP_WRAPPED, ROW_LINES),
    "page topic": (PAGE, NO_FILL, 0, _TOP_WRAPPED, ROW_AND_COLUMN_LINES),
    "page heading": (PAGE_BOLD, NO_FILL, 0, _TOP_WRAPPED, ROW_AND_COLUMN_LINES),
    "page link": (PAGE_LINK, NO_FILL, 0, _TOP_WRAPPED, ROW_AND_COLUMN_LINES),
    "page bar": (BODY, INK_FILL, 0, "", NO_LINES),
    "left margin": (BODY, PAPER_FILL, 0, "", LINE_RIGHT),
    "right margin": (BODY, PAPER_FILL, 0, "", LINE_LEFT),
}
STYLE = {name: number for number, name in enumerate(LOOKS)}
WRAPPING = {name for name, (_, _, _, alignment, _) in LOOKS.items() if 'wrapText="1"' in alignment}
# The looks a "days" column takes on as its number changes: a deadline within
# 14 days, and one gone by. Their place in this table is their number.
CONDITIONAL_LOOKS = {
    "soon": f'<dxf><font><b/></font><fill><patternFill patternType="solid"><bgColor rgb="FF{GOLD}"/>'
            "</patternFill></fill></dxf>",
    "passed": f'<dxf><font><color rgb="FF{PASSED}"/></font></dxf>',
}
CONDITIONAL_STYLE = {name: number for number, name in enumerate(CONDITIONAL_LOOKS)}
SOON_DAYS = 14


def _xf(font: int, fill: int, number_format: int, alignment: str, lines: int) -> str:
    applied = "".join((' applyFont="1"' if font else "", ' applyFill="1"' if fill else "",
                       ' applyBorder="1"' if lines else "",
                       ' applyNumberFormat="1"' if number_format else "", ' applyAlignment="1"' if alignment else ""))
    return (f'<xf numFmtId="{number_format}" fontId="{font}" fillId="{fill}" borderId="{lines}" xfId="0"{applied}>'
            f"{alignment}</xf>")


STYLES = (
    f'{XML_HEAD}<styleSheet xmlns="{MAIN_NS}">'
    f'<numFmts count="{len(NUMBER_FORMATS)}">'
    + "".join(f"<numFmt numFmtId={quoteattr(str(n))} formatCode={quoteattr(code)}/>"
              for n, code in zip((MONEY_FORMAT, DATE_FORMAT), NUMBER_FORMATS))
    + f'</numFmts><fonts count="{len(FONTS)}">{"".join(FONTS)}</fonts>'
    f'<fills count="{len(FILLS)}">{"".join(FILLS)}</fills>'
    f'<borders count="{len(BORDERS)}">{"".join(BORDERS)}</borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    f'<cellXfs count="{len(LOOKS)}">{"".join(_xf(*look) for look in LOOKS.values())}</cellXfs>'
    f'<dxfs count="{len(CONDITIONAL_LOOKS)}">{"".join(CONDITIONAL_LOOKS.values())}</dxfs></styleSheet>'
)

# A dropdown, a filter and a format reach at least this far down, so rows added later have them too.
ROWS_WITH_CHOICES = 1000
HEADER_HEIGHT = 32  # points: room for a heading of two lines
# Google Sheets draws the 12-point body's lines 18 px (13.5 points) apart, the
# first starting just below the row's top (measured in Chrome, 2026-12-16). A
# row cut to some lines gets 2 px more than they take, so its last line shows
# whole and the next line's tops stay hidden.
LINE_PITCH, CUT_ROW_ROOM = 13.5, 1.5  # points
# Widths are given in characters of the body text. The workbook measures
# columns in characters of 10-point type, and the body is 11-point.
WIDTH_PER_CHARACTER = 1.1
# A page's rows are sized here, since Google keeps a row at the height the
# workbook gives it. Google fit about 95 characters of 12-point text on a line
# of a 90-wide column and drew a line every 14 points or so, so these err
# toward rows a little too tall, never too short to show their text.
PAGE_CHARACTERS_PER_WIDTH = 1.0
PAGE_LINE_HEIGHT, PAGE_ROW_ROOM = 15, 9
# The bar between a page's sections is 8 pixels tall (6 points), and each
# margin about 40 pixels wide: Google draws a column 7 pixels for each unit of
# width. Both are the sizes in that hand-drawn tab.
PAGE_SPACER, PAGE_MARGIN = 6, 5.8


def _clean(text: str) -> str:
    """Text with the characters XML cannot hold turned into spaces."""
    return UNWRITABLE.sub(" ", text)


def _first_column(tab: Tab) -> int:
    """Where the tab's own columns begin: a page's first column is its left margin."""
    return 1 if tab.page else 0


def _cell_xml(ref: str, cell: Cell, style: int, keep_empty: bool = False) -> str:
    """A cell. An empty one is left out, unless it is kept for its look (its lines or its fill)."""
    if isinstance(cell, str):
        if not cell:
            return f'<c r="{ref}" s="{style}"/>' if keep_empty else ""
        return (f'<c r="{ref}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{escape(_clean(cell))}'
                "</t></is></c>")
    return f'<c r="{ref}" s="{style}"><v>{cell}</v></c>'


def _body_look(tab: Tab, heading: str) -> str:
    """How the cells under a heading look, in rows written now and in rows added later."""
    if tab.page:
        return "page"
    if heading in tab.formats:
        return LOOK_OF_FORMAT[tab.formats[heading]]
    return "wrapped" if heading in tab.widths else "one line"


def _lines_needed(tab: Tab, row: Sequence[Cell], characters_per_width: float = 1.0) -> int:
    """Roughly how many lines the row's longest wrapped text takes at its column's width.
    Only columns that wrap count: text kept to one line never makes a row taller."""
    def lines(text: str, per_line: int) -> int:
        return sum(max(1, -(-len(part) // per_line)) for part in text.split("\n"))
    return max((lines(cell, max(1, int(tab.widths[heading] * characters_per_width)))
                for heading, cell in zip(tab.header, row)
                if heading in tab.widths and _body_look(tab, heading) in WRAPPING and isinstance(cell, str)),
               default=1)


def cut_row_height(lines: int) -> float:
    """Points for a list row that shows this many lines of its text and none of the rest."""
    return lines * LINE_PITCH + CUT_ROW_ROOM


def _row_height(tab: Tab, index: int, row: Sequence[Cell]) -> str:
    """The row's height attribute: "" leaves the row to fit its text."""
    points: float = 0
    if index == 0:
        points = HEADER_HEIGHT
    elif tab.page:
        points = _lines_needed(tab, row, PAGE_CHARACTERS_PER_WIDTH) * PAGE_LINE_HEIGHT + PAGE_ROW_ROOM
    elif tab.max_lines and _lines_needed(tab, row) > tab.max_lines:
        points = cut_row_height(tab.max_lines)
    return f' ht="{points:g}" customHeight="1"' if points else ""


def _row_numbers(tab: Tab) -> List[int]:
    """The worksheet row each of the tab's rows lands on, header first. On a
    page, an empty row goes above each bold row and pushes the rest down."""
    numbers, number = [1], 1
    for index in range(len(tab.rows)):
        number += 2 if tab.page and index in tab.bold_rows else 1
        numbers.append(number)
    return numbers


def _row_looks(tab: Tab, index: int, body: List[int]) -> List[int]:
    """The look of each cell of a row: index 0 is the header, 1 the first row under it."""
    if tab.page:
        if index == 0:
            return [STYLE["page header"]] * len(tab.header)
        first = ("page heading" if index - 1 in tab.bold_rows else "page link" if index - 1 in tab.links
                 else "page topic")
        return [STYLE[first]] + [STYLE["page text"]] * (len(tab.header) - 1)
    if index == 0:
        return [STYLE["team header" if heading in tab.team else "header"] for heading in tab.header]
    if index - 1 in tab.bold_rows:
        return [STYLE["header"]] * len(tab.header)
    return body


def _cells(tab: Tab, row_number: int, row: Sequence[Cell], looks: List[int], margin_look: str = "") -> str:
    """A row's cells. On a page they sit between the margins, which take margin_look in the header
    row and their own edged paper below it."""
    first = _first_column(tab)
    cells = "".join(_cell_xml(f"{column_letters(first + i)}{row_number}", cell, looks[i], keep_empty=tab.page)
                    for i, cell in enumerate(row))
    if not tab.page:
        return cells
    left, right = (margin_look, margin_look) if margin_look else ("left margin", "right margin")
    return (f'<c r="A{row_number}" s="{STYLE[left]}"/>{cells}'
            f'<c r="{column_letters(first + len(tab.header))}{row_number}" s="{STYLE[right]}"/>')


def _sheet_data(tab: Tab, numbers: List[int], body: List[int], last_row: int) -> str:
    lines: List[str] = []
    for index, row in enumerate([tab.header, *tab.rows]):
        row_number = numbers[index]
        if row_number - (numbers[index - 1] if index else 0) > 1:
            bar = _cells(tab, row_number - 1, [""] * len(tab.header), [STYLE["page bar"]] * len(tab.header))
            lines.append(f'<row r="{row_number - 1}" ht="{PAGE_SPACER}" customHeight="1">{bar}</row>')
        cells = _cells(tab, row_number, row, _row_looks(tab, index, body), "header" if index == 0 else "")
        lines.append(f'<row r="{row_number}"{_row_height(tab, index, row)}>{cells}</row>')
    if tab.blank_row_lines:
        lines += [f'<row r="{n}" ht="{cut_row_height(tab.blank_row_lines):g}" customHeight="1"/>'
                  for n in range(numbers[-1] + 1, last_row + 1)]
    return f'<sheetData>{"".join(lines)}</sheetData>'


def _views(tab: Tab) -> str:
    color = f'<sheetPr><tabColor rgb="FF{tab.color}"/></sheetPr>' if tab.color else ""
    if tab.page:
        view = ('<sheetView workbookViewId="0" showGridLines="0">'
                '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView>')
    else:
        view = ('<sheetView workbookViewId="0">'
                '<pane xSplit="1" ySplit="1" topLeftCell="B2" activePane="bottomRight" state="frozen"/></sheetView>')
    return f"{color}<sheetViews>{view}</sheetViews>"


def _columns(tab: Tab, body: List[int]) -> str:
    """Widths, and the look rows added later take from their column."""
    first = _first_column(tab)
    columns = "".join(
        f'<col min="{first + i + 1}" max="{first + i + 1}" width="{round(tab.widths[heading] * WIDTH_PER_CHARACTER, 1)}" '
        f'style="{body[i]}" customWidth="1"/>' if heading in tab.widths else
        f'<col min="{first + i + 1}" max="{first + i + 1}" width="13" style="{body[i]}"/>'
        for i, heading in enumerate(tab.header) if heading in tab.widths or body[i] != STYLE["one line"])
    if tab.page:
        def margin(number: int, look: str) -> str:
            return f'<col min="{number}" max="{number}" width="{PAGE_MARGIN:g}" style="{STYLE[look]}" customWidth="1"/>'
        columns = margin(1, "left margin") + columns + margin(first + len(tab.header) + 1, "right margin")
    return f"<cols>{columns}</cols>" if columns else ""


def _days_colors(tab: Tab, last_row: int) -> str:
    """Gold for a deadline close at hand, grey for one gone by, in each "days" column."""
    blocks, priority = [], 0
    for i, heading in enumerate(tab.header):
        if tab.formats.get(heading) != "days":
            continue
        first = f"{column_letters(i)}2"
        rules = []
        # A rule that matches stops the ones after it, so a passed deadline is grey and never gold.
        for look, test in (("passed", f"{first}&lt;0"), ("soon", f"{first}&lt;={SOON_DAYS}")):
            priority += 1
            rules.append(f'<cfRule type="expression" dxfId="{CONDITIONAL_STYLE[look]}" priority="{priority}" '
                         f'stopIfTrue="1"><formula>AND(ISNUMBER({first}),{test})</formula></cfRule>')
        blocks.append(f'<conditionalFormatting sqref="{first}:{column_letters(i)}{last_row}">'
                      f'{"".join(rules)}</conditionalFormatting>')
    return "".join(blocks)


def _dropdowns(tab: Tab, last_row: int) -> str:
    dropdowns = "".join(
        f'<dataValidation type="list" allowBlank="1" showErrorMessage="0" '
        f'sqref="{column_letters(tab.header.index(heading))}2:{column_letters(tab.header.index(heading))}{last_row}">'
        f'<formula1>{escape(chr(34) + ",".join(offered) + chr(34))}</formula1></dataValidation>'
        for heading, offered in tab.choices.items())
    return f'<dataValidations count="{len(tab.choices)}">{dropdowns}</dataValidations>' if dropdowns else ""


def _quoted_tab(name: str) -> str:
    """A tab's name as a formula writes it: in single quotes, with any quote in it doubled."""
    return "'" + name.replace("'", "''") + "'"


def _links(tab: Tab, numbers: List[int]) -> str:
    """Each link names its cell's words as display, or Google shows the link's address in their place."""
    links = "".join(
        f'<hyperlink ref="{column_letters(_first_column(tab))}{numbers[row + 1]}" '
        f'display={quoteattr(_clean(str(tab.rows[row][0])))} '
        f'location={quoteattr(_quoted_tab(target) + "!A1")}/>'
        for row, target in sorted(tab.links.items()))
    return f"<hyperlinks>{links}</hyperlinks>" if links else ""


def _sheet_xml(tab: Tab) -> str:
    """One tab as a worksheet, its parts in the order the file format requires."""
    numbers = _row_numbers(tab)
    last_row = max(numbers[-1], ROWS_WITH_CHOICES)
    body = [STYLE[_body_look(tab, heading)] for heading in tab.header]
    a_filter = "" if tab.page else f'<autoFilter ref="A1:{column_letters(len(tab.header) - 1)}{last_row}"/>'
    return (f'{XML_HEAD}<worksheet xmlns="{MAIN_NS}">{_views(tab)}{_columns(tab, body)}'
            f"{_sheet_data(tab, numbers, body, last_row)}{a_filter}{_days_colors(tab, last_row)}"
            f"{_dropdowns(tab, last_row)}{_links(tab, numbers)}</worksheet>")


def write_workbook(path: Path, sheets: Sequence[Tab]) -> None:
    names = [tab.name.lower() for tab in sheets]
    if len(set(names)) != len(names):
        raise ValueError("Two tabs of a workbook cannot have the same name")
    # A link names its tab as the tab is spelled, whatever case it was asked for in.
    spelled = {tab.name.lower(): tab.name for tab in sheets}
    for tab in sheets:
        for target in tab.links.values():
            if target.lower() not in spelled:
                raise ValueError(f'The tab "{tab.name}" links to a tab the workbook does not have: "{target}"')
    sheets = [replace(tab, links={row: spelled[target.lower()] for row, target in tab.links.items()})
              if tab.links else tab for tab in sheets]
    numbers = range(1, len(sheets) + 1)
    content_types = (
        f'{XML_HEAD}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType='
        '"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        + "".join(
            f'<Override PartName="/xl/worksheets/sheet{n}.xml" ContentType='
            '"application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            for n in numbers)
        + f'<Override PartName="/xl/styles.xml" ContentType="{STYLES_TYPE}"/>'
        + "</Types>"
    )
    package_rels = (
        f'{XML_HEAD}<Relationships xmlns="{PACKAGE_REL_NS}">'
        f'<Relationship Id="rId1" Type="{REL_NS}/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    workbook = (
        f'{XML_HEAD}<workbook xmlns="{MAIN_NS}" xmlns:r="{REL_NS}">'
        "<bookViews><workbookView/></bookViews><sheets>"
        + "".join(f'<sheet name={quoteattr(tab.name)} sheetId="{n}" r:id="rId{n}"/>'
                  for n, tab in zip(numbers, sheets))
        + "</sheets></workbook>"
    )
    workbook_rels = (
        f'{XML_HEAD}<Relationships xmlns="{PACKAGE_REL_NS}">'
        + "".join(f'<Relationship Id="rId{n}" Type="{REL_NS}/worksheet" Target="worksheets/sheet{n}.xml"/>'
                  for n in numbers)
        + f'<Relationship Id="rId{len(sheets) + 1}" Type="{REL_NS}/styles" Target="styles.xml"/>'
        + "</Relationships>"
    )
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", package_rels)
        archive.writestr("xl/workbook.xml", workbook)
        archive.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        archive.writestr("xl/styles.xml", STYLES)
        for n, tab in zip(numbers, sheets):
            archive.writestr(f"xl/worksheets/sheet{n}.xml", _sheet_xml(tab))
