"""Write tables to an .xlsx workbook using only Python's standard library.

Why .xlsx and not .csv for the Google Sheet: a CSV has no types, so a
spreadsheet guesses, and text such as "MAY 1" or "=..." from a filing can turn
into a date or a formula. An .xlsx says outright which cells are text and
which are numbers, so nothing is guessed.
"""
from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Collection, Iterable, List, Mapping, Sequence, Union
from xml.sax.saxutils import escape, quoteattr

Cell = Union[str, int]


# What a spreadsheet will not take without asking to "repair" the file.
TAB_NAME_LENGTH = 31
TAB_NAME_FORBIDDEN = set("[]:*?/\\")
CHOICES_LENGTH = 255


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
        for heading in (*self.widths, *self.choices):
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
        if self.max_lines < 0:
            raise ValueError("max_lines cannot be less than 0")


MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
STYLES_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"
PACKAGE_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
XML_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'

# Characters XML 1.0 does not allow at all.
UNWRITABLE = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def column_letters(index: int) -> str:
    """0 -> A, 25 -> Z, 26 -> AA."""
    letters = ""
    index += 1
    while index:
        index, remainder = divmod(index - 1, 26)
        letters = chr(ord("A") + remainder) + letters
    return letters


# How a cell looks: its number is its place in the styles file below.
HEADER, WRAPPED, PLAIN = 1, 2, 3
# A dropdown reaches at least this far down, so rows added later have it too.
ROWS_WITH_CHOICES = 1000
LINE_HEIGHT = 15  # points, for one line of 10-point text

_TOP = '<alignment vertical="top"/>'
_TOP_WRAPPED = '<alignment vertical="top" wrapText="1"/>'
STYLES = (
    f'{XML_HEAD}<styleSheet xmlns="{MAIN_NS}">'
    '<fonts count="2"><font><sz val="10"/><name val="Arial"/></font>'
    '<font><b/><sz val="10"/><name val="Arial"/></font></fonts>'
    '<fills count="2"><fill><patternFill patternType="none"/></fill>'
    '<fill><patternFill patternType="gray125"/></fill></fills>'
    '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="4">'
    '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
    f'<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1" applyAlignment="1">{_TOP_WRAPPED}</xf>'
    f'<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1">{_TOP_WRAPPED}</xf>'
    f'<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1">{_TOP}</xf>'
    '</cellXfs></styleSheet>'
)


def _cell_xml(ref: str, cell: Cell, style: int) -> str:
    if isinstance(cell, str):
        if not cell:
            return ""
        text = escape(UNWRITABLE.sub(" ", cell))
        return f'<c r="{ref}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>'
    return f'<c r="{ref}" s="{style}"><v>{cell}</v></c>'


def _lines_needed(tab: Tab, row: Sequence[Cell]) -> int:
    """Roughly how many lines the row's longest wrapped text takes at its column's width."""
    return max((-(-len(cell) // tab.widths[heading])
                for heading, cell in zip(tab.header, row) if heading in tab.widths and isinstance(cell, str)),
               default=1)


def _sheet_xml(tab: Tab) -> str:
    rows = tab.rows
    wide = {tab.header.index(heading) for heading in tab.widths}
    bold = {1, *(row + 2 for row in tab.bold_rows)}  # as sheet row numbers; the header is row 1
    lines: List[str] = []
    for row_number, row in enumerate([tab.header, *rows], start=1):
        cells = "".join(
            _cell_xml(f"{column_letters(i)}{row_number}", cell,
                      HEADER if row_number in bold else WRAPPED if i in wide else PLAIN)
            for i, cell in enumerate(row))
        height = ""
        if tab.max_lines and row_number > 1 and _lines_needed(tab, row) > tab.max_lines:
            height = f' ht="{tab.max_lines * LINE_HEIGHT}" customHeight="1"'
        lines.append(f'<row r="{row_number}"{height}>{cells}</row>')
    frozen_header = ('<sheetViews><sheetView workbookViewId="0">'
                     '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
                     '</sheetView></sheetViews>')
    columns = "".join(
        f'<col min="{i + 1}" max="{i + 1}" width="{tab.widths[heading]}" style="{WRAPPED}" customWidth="1"/>'
        for i, heading in enumerate(tab.header) if heading in tab.widths)
    last_row = max(len(rows) + 1, ROWS_WITH_CHOICES)
    dropdowns = "".join(
        f'<dataValidation type="list" allowBlank="1" showErrorMessage="0" '
        f'sqref="{column_letters(tab.header.index(heading))}2:{column_letters(tab.header.index(heading))}{last_row}">'
        f'<formula1>{escape(chr(34) + ",".join(offered) + chr(34))}</formula1></dataValidation>'
        for heading, offered in tab.choices.items())
    return (f'{XML_HEAD}<worksheet xmlns="{MAIN_NS}">{frozen_header}'
            + (f"<cols>{columns}</cols>" if columns else "")
            + f'<sheetData>{"".join(lines)}</sheetData>'
            + (f'<dataValidations count="{len(tab.choices)}">{dropdowns}</dataValidations>' if dropdowns else "")
            + "</worksheet>")


def write_workbook(path: Path, sheets: Sequence[Tab]) -> None:
    names = [tab.name.lower() for tab in sheets]
    if len(set(names)) != len(names):
        raise ValueError("Two tabs of a workbook cannot have the same name")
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
