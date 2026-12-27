"""Tests for the parts around the reader: fallback, "newest" choice, and safe cells.

Run from the project folder:  python3 -m unittest discover -s funders -t .
"""
import dataclasses
import datetime
import sqlite3
import tempfile
import unittest
import unittest.mock
import urllib.error
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from funders import build, report, store, xlsx
from funders.build import FILINGS_TO_TRY, published_index_rows, read_foundation, recent_years
from funders.irs_sources import IndexRow
from funders.parse_990pf import PAID, Filing, Grant, parse_filing
from funders.fit import Rule
from funders.report import grant_list_note, missing_state_note, spreadsheet_safe, tables
from funders.test_parse_990pf import SAMPLE

XLSX_NS = "{" + xlsx.MAIN_NS + "}"

NEWEST = IndexRow("123456789", "202600000000000002", "202512")
OLDER = IndexRow("123456789", "202500000000000001", "202412")


def fetch_only(held):
    """A stand-in for the public copy that holds just the given object ids."""
    return lambda object_id: SAMPLE if object_id in held else None


class ReadFoundationTest(unittest.TestCase):
    def test_falls_back_to_an_older_filing_when_the_newest_is_not_published(self):
        attempts = read_foundation([NEWEST, OLDER], set(), fetch_only({OLDER.object_id}))
        self.assertEqual(attempts[0], (NEWEST, store.MISSING))
        self.assertEqual(attempts[1][0], OLDER)
        self.assertIsInstance(attempts[1][1], Filing)

    def test_stops_at_the_first_filing_that_reads(self):
        attempts = read_foundation([NEWEST, OLDER], set(), fetch_only({NEWEST.object_id, OLDER.object_id}))
        self.assertEqual([row for row, _ in attempts], [NEWEST])

    def test_does_not_refetch_a_filing_already_read(self):
        attempts = read_foundation([NEWEST, OLDER], {OLDER.object_id}, fetch_only(set()))
        self.assertEqual(attempts, [(NEWEST, store.MISSING)])

    def test_a_download_that_blows_up_is_recorded_not_raised(self):
        def broken(object_id):
            raise ConnectionResetError("connection reset")

        attempts = read_foundation([NEWEST], set(), broken)
        self.assertTrue(attempts[0][1].startswith(store.ERROR))
        self.assertIn("ConnectionResetError", attempts[0][1])

    def test_gives_up_after_a_few_filings(self):
        many = [IndexRow("123456789", f"20250000000000000{n}", f"20{24 - n}12") for n in range(6)]
        self.assertEqual(len(read_foundation(many, set(), fetch_only(set()))), FILINGS_TO_TRY)


def index_published_for(*years):
    """A stand-in for the IRS index that has one filing for each published year, and answers 404 for others."""
    def read(eins, year):
        if year not in years:
            raise urllib.error.HTTPError(f"index_{year}.csv", 404, "Not Found", {}, None)
        return [IndexRow("123456789", f"{year}00000000000001", f"{year - 1}12")]
    return read


class IndexYearsTest(unittest.TestCase):
    def test_the_years_read_move_on_with_the_calendar(self):
        self.assertEqual(recent_years(datetime.date(2028, 1, 3)), [2028, 2027, 2026])

    def test_a_year_the_irs_has_not_published_yet_is_left_out(self):
        rows, unpublished = published_index_rows({"123456789"}, [2027, 2026], index_published_for(2026))
        self.assertEqual([row.tax_period for row in rows], ["202512"])
        self.assertEqual(unpublished, [2027])

    def test_when_no_year_is_published_nothing_is_built(self):
        with self.assertRaises(SystemExit):
            published_index_rows({"123456789"}, [2031, 2030], index_published_for())

    def test_any_other_answer_from_the_irs_is_not_taken_for_an_unpublished_year(self):
        def refused(eins, year):
            raise urllib.error.HTTPError("index.csv", 500, "Server Error", {}, None)
        with self.assertRaises(urllib.error.HTTPError):
            published_index_rows({"123456789"}, [2026], refused)


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.conn = store.connect(Path(self.folder.name) / "grants.sqlite")
        self.addCleanup(self.conn.close)

    def test_a_missing_newer_filing_does_not_hide_the_older_readable_one(self):
        store.save_unreadable(self.conn, NEWEST, store.MISSING)
        store.save_filing(self.conn, OLDER, parse_filing(SAMPLE))
        grants = list(store.paid_grants(self.conn))
        self.assertEqual(len(grants), 2)
        self.assertEqual(grants[0][0].name, "THE EXAMPLE FOUNDATION CO A TRUSTEE")

    def test_only_the_newest_readable_filing_is_reported(self):
        store.save_filing(self.conn, OLDER, parse_filing(SAMPLE))
        store.save_filing(self.conn, NEWEST, parse_filing(SAMPLE.replace(b"<Amt>25000</Amt>", b"<Amt>40000</Amt>")))
        amounts = sorted(grant.amount for _, grant in store.paid_grants(self.conn))
        self.assertEqual(amounts, [5000, 40000])

    def test_a_database_from_before_websites_were_read_is_brought_up_to_date(self):
        path = Path(self.folder.name) / "earlier.sqlite"
        website_line, = [line for line in store.SCHEMA.splitlines() if line.strip().startswith("website TEXT")]
        earlier = sqlite3.connect(str(path))
        earlier.executescript(store.SCHEMA.replace(website_line, "").replace("declared_total_paid INTEGER,", "declared_total_paid INTEGER"))
        earlier.execute("INSERT INTO filings VALUES (?,?,?,'ok','THE EXAMPLE FOUNDATION','NEW YORK','NY',2024,"
                        "'preselected_only','','','','',NULL)", (OLDER.object_id, OLDER.ein, OLDER.tax_period))
        earlier.commit()
        earlier.close()

        conn = store.connect(path)
        self.addCleanup(conn.close)
        self.assertTrue(store.has_filings(conn))
        self.assertEqual(store.fully_read_object_ids(conn), set())  # so the next build reads it once more
        (funder, _), = store.funders(conn)
        self.assertEqual(funder.website, "")
        store.save_filing(conn, OLDER, parse_filing(SAMPLE))
        self.assertEqual(store.fully_read_object_ids(conn), {OLDER.object_id})
        (funder, _), = store.funders(conn)
        self.assertEqual(funder.website, "https://www.examplefoundation.org")

    def test_grants_read_before_people_were_told_apart_are_read_once_more(self):
        path = Path(self.folder.name) / "earlier.sqlite"
        person_line, = [line for line in store.SCHEMA.splitlines() if line.strip().startswith("to_person INTEGER")]
        earlier = sqlite3.connect(str(path))
        earlier.executescript(store.SCHEMA.replace(person_line, "").replace("purpose TEXT, kind TEXT,", "purpose TEXT, kind TEXT"))
        for row in (OLDER, IndexRow("999999999", "202500000000000009", "202412")):  # the second lists no grants
            earlier.execute("INSERT INTO filings VALUES (?,?,?,'ok','THE EXAMPLE FOUNDATION','NEW YORK','NY',2024,"
                            "'preselected_only','','','','',NULL,'')", (row.object_id, row.ein, row.tax_period))
        earlier.execute("INSERT INTO grants VALUES (?,'PARK JANE','NEW YORK','NY',1000,'','paid')", (OLDER.object_id,))
        earlier.commit()
        earlier.close()

        conn = store.connect(path)
        self.addCleanup(conn.close)
        self.assertEqual(store.fully_read_object_ids(conn), {"202500000000000009"})
        (_, unread), = store.paid_grants(conn)
        self.assertFalse(unread.to_person)  # until then it shows as before
        store.save_filing(conn, OLDER, parse_filing(SAMPLE))
        self.assertIn(OLDER.object_id, store.fully_read_object_ids(conn))

    def test_a_failed_second_reading_does_not_lose_a_filing_already_read(self):
        store.save_filing(self.conn, OLDER, parse_filing(SAMPLE))
        store.save_unreadable(self.conn, OLDER, store.MISSING)
        self.assertEqual(len(list(store.funders(self.conn))), 1)

    def test_coverage_counts_foundations_we_could_not_read(self):
        store.save_unreadable(self.conn, NEWEST, store.MISSING)
        lines = store.coverage(self.conn)
        self.assertIn("0 foundations have a readable filing", lines[0])
        self.assertIn("1 foundations have none we could read", lines[1])

    def test_a_state_counts_as_built_only_once_its_build_has_finished(self):
        store.save_filing(self.conn, OLDER, parse_filing(SAMPLE))
        self.assertEqual(store.built_states(self.conn), [])
        self.assertEqual(store.coverage(self.conn)[-1],
                         "No state has been built yet: run python3 -m funders.build --state XX")
        store.mark_state_built(self.conn, "WY", "2026-12-09")
        store.mark_state_built(self.conn, "NY", "2026-12-08")
        store.mark_state_built(self.conn, "NY", "2026-12-09")
        self.assertEqual(store.built_states(self.conn), ["NY", "WY"])
        self.assertEqual(store.coverage(self.conn)[-1], "States built: NY, WY")

    def build(self, **stand_ins):
        """Run a full build over one foundation, with the downloads replaced."""
        filing = parse_filing(SAMPLE)
        replaced = {"published_index_rows": lambda eins, years: ([OLDER], []),
                    "read_foundation": lambda rows, already_read: [(OLDER, filing)], **stand_ins}
        with unittest.mock.patch.multiple(build, **replaced), \
                unittest.mock.patch.object(build.irs_sources, "private_foundation_eins", lambda state: {OLDER.ein}), \
                unittest.mock.patch.object(store, "connect", lambda: self.conn), \
                unittest.mock.patch("builtins.print"):
            build.main(["--state", "NY"])

    def test_a_build_cut_off_while_saving_keeps_what_was_there_before(self):
        store.save_filing(self.conn, OLDER, parse_filing(SAMPLE))
        self.conn.execute("UPDATE filings SET website = NULL")  # read before websites were, so it is read again
        self.conn.commit()
        before = len(list(store.paid_grants(self.conn)))
        self.conn.execute("CREATE TRIGGER full BEFORE INSERT ON grants BEGIN SELECT RAISE(ABORT, 'disk full'); END")
        with self.assertRaisesRegex(sqlite3.Error, "disk full"):
            self.build()
        self.assertEqual(len(list(store.paid_grants(self.conn))), before)
        self.assertEqual(store.fully_read_object_ids(self.conn), set())  # the next build still reads it

    def test_a_state_counts_as_built_only_once_its_latest_build_has_finished(self):
        self.build()
        self.assertEqual(store.built_states(self.conn), ["NY"])

        def offline(eins, years):
            raise OSError("offline")
        with self.assertRaises(OSError):
            self.build(published_index_rows=offline)
        self.assertEqual(store.built_states(self.conn), [])

    def test_a_grant_list_shorter_than_the_declared_total_is_called_partial(self):
        hidden = SAMPLE.replace(b"<TotalGrantOrContriPdDurYrAmt>30000<", b"<TotalGrantOrContriPdDurYrAmt>90000<")
        store.save_filing(self.conn, OLDER, parse_filing(hidden))
        (funder, listed), = store.funders(self.conn)
        self.assertEqual(grant_list_note(listed, funder), "Only $30,000 of the $90,000 paid is listed")
        self.assertIn("1 readable filings list fewer grants", store.coverage(self.conn)[2])


class TablesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.conn = store.connect(Path(folder.name) / "grants.sqlite")
        self.addCleanup(self.conn.close)
        store.save_filing(self.conn, OLDER, parse_filing(SAMPLE))

    def test_only_grants_the_rule_matches_reach_the_tables(self):
        funders_table, grants_table = tables(self.conn, Rule(state="NY", cause_words=("soup kitchen",)))
        self.assertEqual([row[3] for row in grants_table], ["NEIGHBORHOOD SOUP KITCHEN"])
        (funder_row,) = funders_table
        shown = dict(zip(report.FUNDER_COLUMNS, funder_row))
        self.assertEqual((shown["Grants like ours"], shown["Total to those"]), (1, 25000))
        self.assertEqual(shown["Website"], "https://www.examplefoundation.org")

    def test_a_grant_to_a_person_stays_out_of_the_tables_and_in_the_totals(self):
        student = SAMPLE.replace(b"A SCHOLARSHIP STUDENT", b"KITCHEN JANE").replace(b"<CountryCd>CA</CountryCd>", b"")
        student = student.replace(b"RecipientForeignAddress", b"RecipientUSAddress").replace(
            b"<CityNm>TORONTO</CityNm>", b"<CityNm>ALBANY</CityNm><StateAbbreviationCd>NY</StateAbbreviationCd>")
        store.save_filing(self.conn, OLDER, parse_filing(student))
        funders_table, grants_table = tables(self.conn, Rule(state="NY", cause_words=("kitchen",)))
        self.assertEqual([row[3] for row in grants_table], ["NEIGHBORHOOD SOUP KITCHEN"])
        shown = dict(zip(report.FUNDER_COLUMNS, funders_table[0]))
        self.assertEqual((shown["Grants like ours"], shown["All giving that year"]), (1, 30000))

    def test_all_giving_is_what_the_return_says_was_paid_when_its_list_comes_up_short(self):
        short = parse_filing(SAMPLE)
        listed = sum(grant.amount for grant in short.grants if grant.kind == PAID)
        store.save_filing(self.conn, OLDER, dataclasses.replace(short, declared_total_paid=listed + 10000))
        rows, _ = tables(self.conn, Rule(state="NY", cause_words=("soup kitchen",)))
        shown = dict(zip(report.FUNDER_COLUMNS, rows[0]))
        self.assertEqual(shown["All giving that year"], listed + 10000)
        self.assertIn(f"Only ${listed:,}", shown["Grant list"])

    def test_a_usual_amount_is_shown_only_when_there_is_more_than_one_grant_to_go_by(self):
        def grants(*amounts):
            return [Grant("A PARK", "NEW YORK", "NY", amount, "", PAID) for amount in amounts]
        self.assertEqual(report.typical_grant(grants(5000)), report.ONE_GRANT)
        self.assertEqual(report.typical_grant(grants(1000, 3000, 9000)), 3000)
        self.assertEqual(report.typical_grant(grants(0, 1000, 3000)), 2000)  # a grant with no amount says nothing
        self.assertEqual(report.typical_grant(grants(0, 0)), report.NO_AMOUNT)

    def test_funders_whose_grants_are_too_big_for_the_group_come_after_the_rest(self):
        big = SAMPLE.replace(b"<Amt>25000</Amt>", b"<Amt>90000</Amt>")
        store.save_filing(self.conn, IndexRow("999999999", "202600000000000009", "202512"), parse_filing(big))
        def order(**income):
            rows, _ = tables(self.conn, Rule(state="NY", cause_words=("soup kitchen",), **income))
            return [row[report.EIN_AT] for row in rows]
        self.assertEqual(order(), ["999999999", OLDER.ein])  # income not known: the most money first, as before
        self.assertEqual(order(yearly_income=100000), [OLDER.ein, "999999999"])

    def test_says_so_when_the_organizations_own_state_has_not_been_built(self):
        note = missing_state_note(Rule(state="CA", cause_words=("park",)), built=["NY"])
        self.assertIn("python3 -m funders.build --state CA", note)
        self.assertIsNone(missing_state_note(Rule(state="NY", cause_words=("park",)), built=["NY"]))

    def test_a_grant_only_promised_for_a_later_year_is_not_counted(self):
        # The sample filing's pantry grant is approved for the future, not paid.
        self.assertEqual(tables(self.conn, Rule(state="NY", cause_words=("pantry",))), ([], []))


class WorkbookTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "book.xlsx"
        xlsx.write_workbook(path, [
            xlsx.Tab("Funders & more", ["Funder", "Deadline", "Total", "Status"],
                     [["A <B> & C FOUNDATION", "MAY 1", 25000], ["=HYPERLINK(\"x\")", "", 0], ["A heading"]],
                     widths={"Funder": 34}, choices={"Status": ["Applied", "Not for us", "R&D <new>"]},
                     bold_rows=[2]),
            xlsx.Tab("Second", ["Only"], (row for row in [["row"]])),
        ])
        with zipfile.ZipFile(path) as archive:
            self.names = archive.namelist()
            self.sheet = ET.fromstring(archive.read("xl/worksheets/sheet1.xml"))
            self.plain_sheet = ET.fromstring(archive.read("xl/worksheets/sheet2.xml"))
            self.workbook = ET.fromstring(archive.read("xl/workbook.xml"))
            self.styles = ET.fromstring(archive.read("xl/styles.xml"))
        self.cells = {cell.get("r"): cell for cell in self.sheet.iter(XLSX_NS + "c")}

    def style(self, ref):
        """How the cell at `ref` looks, as (is bold, wraps its text)."""
        look = self.styles.find(XLSX_NS + "cellXfs")[int(self.cells[ref].get("s"))]
        alignment = look.find(XLSX_NS + "alignment")
        bold = self.styles.find(XLSX_NS + "fonts")[int(look.get("fontId"))].find(XLSX_NS + "b") is not None
        return bold, alignment is not None and alignment.get("wrapText") == "1"

    def test_text_that_looks_like_a_date_or_formula_is_stored_as_text(self):
        for ref, expected in (("B2", "MAY 1"), ("A3", "=HYPERLINK(\"x\")"), ("A2", "A <B> & C FOUNDATION")):
            self.assertEqual(self.cells[ref].get("t"), "inlineStr")
            self.assertEqual(self.cells[ref].find(f"{XLSX_NS}is/{XLSX_NS}t").text, expected)

    def test_numbers_are_stored_as_numbers_and_blanks_are_left_out(self):
        self.assertIsNone(self.cells["C2"].get("t"))
        self.assertEqual(self.cells["C2"].find(XLSX_NS + "v").text, "25000")
        self.assertEqual(self.cells["C3"].find(XLSX_NS + "v").text, "0")
        self.assertNotIn("B3", self.cells)

    def test_each_table_becomes_a_named_tab(self):
        tabs = [sheet.get("name") for sheet in self.workbook.iter(XLSX_NS + "sheet")]
        self.assertEqual(tabs, ["Funders & more", "Second"])
        self.assertIn("xl/worksheets/sheet2.xml", self.names)

    def test_the_header_row_is_bold_and_stays_in_view(self):
        self.assertEqual(self.style("A1"), (True, True))
        self.assertEqual(self.style("C2")[0], False)
        for sheet in (self.sheet, self.plain_sheet):
            pane = sheet.find(f"{XLSX_NS}sheetViews/{XLSX_NS}sheetView/{XLSX_NS}pane")
            self.assertEqual((pane.get("ySplit"), pane.get("state")), ("1", "frozen"))

    def test_a_column_given_a_width_is_that_wide_and_wraps_its_text(self):
        columns = self.sheet.findall(f"{XLSX_NS}cols/{XLSX_NS}col")
        # Widths are given in characters of the 11-point body, and stored in characters of 10-point type.
        self.assertEqual([(c.get("min"), c.get("max"), c.get("width")) for c in columns], [("1", "1", "37.4")])
        self.assertEqual(self.style("A2"), (False, True))
        # Rows added later, by the weekly check or by hand, wrap as well.
        self.assertEqual(columns[0].get("style"), self.cells["A2"].get("s"))
        self.assertEqual(self.style("B2"), (False, False))
        self.assertIsNone(self.plain_sheet.find(XLSX_NS + "cols"))

    def test_choices_become_a_dropdown_that_reaches_past_the_last_row(self):
        (dropdown,) = self.sheet.iter(XLSX_NS + "dataValidation")
        self.assertEqual(dropdown.get("sqref"), "D2:D1000")
        self.assertEqual(dropdown.find(XLSX_NS + "formula1").text, '"Applied,Not for us,R&D <new>"')
        self.assertEqual(dropdown.get("showErrorMessage"), "0")  # other text can still be typed
        self.assertEqual(list(self.plain_sheet.iter(XLSX_NS + "dataValidation")), [])

    def test_a_row_of_long_text_is_kept_short_and_other_rows_are_left_to_fit(self):
        long_ask = "Send a letter. " * 40
        tab = xlsx.Tab("Funders", ["Funder", "How to ask"], [["A FOUNDATION", long_ask], ["B FOUNDATION", "By email."]],
                       widths={"How to ask": 60}, max_lines=4)
        rows = ET.fromstring(xlsx._sheet_xml(tab)).iter(XLSX_NS + "row")
        self.assertEqual([(row.get("ht"), row.get("customHeight")) for row in rows],
                         [(str(xlsx.HEADER_HEIGHT), "1"), ("55.5", "1"), (None, None)])
        uncapped = xlsx.Tab("Funders", ["Funder", "How to ask"], [["A FOUNDATION", long_ask]], widths={"How to ask": 60})
        heights = [row.get("ht") for row in ET.fromstring(xlsx._sheet_xml(uncapped)).iter(XLSX_NS + "row")]
        self.assertEqual(heights, [str(xlsx.HEADER_HEIGHT), None])

    def test_a_row_marked_bold_is_printed_like_the_header(self):
        self.assertEqual(self.style("A4"), (True, True))
        self.assertEqual(self.style("A3")[0], False)

    def test_rows_handed_over_as_a_one_time_stream_are_still_written(self):
        self.assertEqual([c.get("r") for c in self.plain_sheet.iter(XLSX_NS + "c")], ["A1", "A2"])

    def test_a_width_or_choice_for_a_column_that_is_not_there_is_refused(self):
        with self.assertRaisesRegex(ValueError, "Deadline"):
            xlsx.Tab("Open grants", ["Funder"], [], widths={"Deadline": 14})
        with self.assertRaisesRegex(ValueError, "Status"):
            xlsx.Tab("Open grants", ["Funder"], [], choices={"Status": ["Applied"]})
        with self.assertRaisesRegex(ValueError, "comma"):
            xlsx.Tab("Open grants", ["Status"], [], choices={"Status": ["Won, in part"]})

    def test_a_tab_a_spreadsheet_would_ask_to_repair_is_refused(self):
        for name in ("", "x" * 32, "Grants 2026/27", "[Draft]"):
            with self.assertRaisesRegex(ValueError, "name"):
                xlsx.Tab(name, ["Funder"], [])
        with self.assertRaisesRegex(ValueError, "same heading"):
            xlsx.Tab("Open grants", ["Notes", "Notes"], [])
        with self.assertRaisesRegex(ValueError, "more cells"):
            xlsx.Tab("Open grants", ["Funder"], [["A FOUNDATION", "stray"]])
        with self.assertRaisesRegex(ValueError, "text or a whole number"):
            xlsx.Tab("Open grants", ["Funder"], [[True]])
        with self.assertRaisesRegex(ValueError, "too long"):
            xlsx.Tab("Open grants", ["Status"], [], choices={"Status": ["x" * 130, "y" * 130]})
        with self.assertRaisesRegex(ValueError, "no such row"):
            xlsx.Tab("Open grants", ["Funder"], [["A FOUNDATION"]], bold_rows=[1])
        with self.assertRaisesRegex(ValueError, "same name"):
            xlsx.write_workbook(Path("unused.xlsx"), [xlsx.Tab("Notes", ["A"], []), xlsx.Tab("notes", ["A"], [])])

    def test_the_parts_are_in_the_order_a_spreadsheet_expects(self):
        self.assertEqual([part.tag.replace(XLSX_NS, "") for part in self.sheet],
                         ["sheetViews", "cols", "sheetData", "autoFilter", "dataValidations"])
        a_list = xlsx.Tab("Open grants", ["Opportunity", "Days", "Status"], [["Go", 3]], {"Opportunity": 30},
                          {"Status": ["Applied"]}, color="E0A84A", formats={"Days": "days"})
        self.assertEqual([part.tag.replace(XLSX_NS, "") for part in ET.fromstring(xlsx._sheet_xml(a_list))],
                         ["sheetPr", "sheetViews", "cols", "sheetData", "autoFilter", "conditionalFormatting",
                          "dataValidations"])
        a_page = xlsx.Tab("Start", ["Topic"], [["Go"]], {"Topic": 30}, page=True, links={0: "Start"})
        self.assertEqual([part.tag.replace(XLSX_NS, "") for part in ET.fromstring(xlsx._sheet_xml(a_page))],
                         ["sheetViews", "cols", "sheetData", "hyperlinks"])

    def look(self, sheet_xml, ref):
        """The look of one cell of a worksheet written apart from setUp's, as its entry in the styles file."""
        cell = next(c for c in ET.fromstring(sheet_xml).iter(XLSX_NS + "c") if c.get("r") == ref)
        return self.styles.find(XLSX_NS + "cellXfs")[int(cell.get("s"))]

    def test_money_and_dates_are_shown_the_way_people_read_them(self):
        tab = xlsx.Tab("Grants", ["Amount", "Deadline"], [[25000, 46421]], formats={"Amount": "money", "Deadline": "date"})
        shown = {f.get("numFmtId"): f.get("formatCode") for f in self.styles.iter(XLSX_NS + "numFmt")}
        self.assertEqual(shown[self.look(xlsx._sheet_xml(tab), "A2").get("numFmtId")], '"$"#,##0')
        self.assertEqual(shown[self.look(xlsx._sheet_xml(tab), "B2").get("numFmtId")], "mmm d, yyyy")
        # Rows the weekly check adds later take the same look from their column.
        columns = ET.fromstring(xlsx._sheet_xml(tab)).findall(f"{XLSX_NS}cols/{XLSX_NS}col")
        self.assertEqual([c.get("style") for c in columns], [str(xlsx.STYLE["money"]), str(xlsx.STYLE["date"])])

    def test_a_close_deadline_is_gold_and_a_passed_one_is_grey(self):
        tab = xlsx.Tab("Open grants", ["Opportunity", "Days left"], [], formats={"Days left": "days"})
        (block,) = ET.fromstring(xlsx._sheet_xml(tab)).iter(XLSX_NS + "conditionalFormatting")
        self.assertEqual(block.get("sqref"), "B2:B1000")
        rules = [(r.find(XLSX_NS + "formula").text, int(r.get("dxfId"))) for r in block]
        self.assertEqual([formula for formula, _ in rules], ["AND(ISNUMBER(B2),B2<0)", "AND(ISNUMBER(B2),B2<=14)"])
        # What each rule paints, read from the styles file: grey text for a deadline gone by, a gold fill for one close.
        dxfs = self.styles.find(XLSX_NS + "dxfs")
        passed, soon = (dxfs[dxf_id] for _, dxf_id in rules)
        self.assertEqual(passed.find(f"{XLSX_NS}font/{XLSX_NS}color").get("rgb"), "FF" + xlsx.PASSED)
        self.assertEqual(soon.find(f".//{XLSX_NS}bgColor").get("rgb"), "FF" + xlsx.GOLD)
        # Two "days" columns still give every rule its own priority.
        two = xlsx.Tab("Open grants", ["Days", "Days again"], [], formats={"Days": "days", "Days again": "days"})
        priorities = [r.get("priority") for r in ET.fromstring(xlsx._sheet_xml(two)).iter(XLSX_NS + "cfRule")]
        self.assertEqual(len(set(priorities)), 4)

    def test_the_team_columns_have_their_own_heading_color(self):
        tab = xlsx.Tab("Open grants", ["Opportunity", "Your status"], [], team=["Your status"])
        self.assertEqual((self.fill(tab, "A1"), self.fill(tab, "B1")), ("FF" + xlsx.PAPER, "FF" + xlsx.CORAL_TINT))

    def test_a_list_keeps_its_first_column_in_view_and_can_be_sorted(self):
        pane = self.sheet.find(f"{XLSX_NS}sheetViews/{XLSX_NS}sheetView/{XLSX_NS}pane")
        self.assertEqual((pane.get("xSplit"), pane.get("ySplit")), ("1", "1"))
        self.assertEqual(self.sheet.find(XLSX_NS + "autoFilter").get("ref"), "A1:D1000")

    def test_a_page_reads_like_a_page_and_links_to_the_tabs_it_names(self):
        tab = xlsx.Tab("Start here", ["Topic", "What to do"],
                       [["Every week", "About fifteen minutes."], ["1. Check the Run log", "Read the newest row. " * 12]],
                       {"Topic": 34, "What to do": 90}, bold_rows=[0], page=True, links={1: "Run log"}, color="E0A84A")
        sheet = ET.fromstring(xlsx._sheet_xml(tab))
        view = sheet.find(f"{XLSX_NS}sheetViews/{XLSX_NS}sheetView")
        self.assertEqual(view.get("showGridLines"), "0")
        self.assertIsNone(view.find(XLSX_NS + "pane").get("xSplit"))
        self.assertIsNone(sheet.find(XLSX_NS + "autoFilter"))
        self.assertEqual(sheet.find(f"{XLSX_NS}sheetPr/{XLSX_NS}tabColor").get("rgb"), "FFE0A84A")
        # A thin black bar above the heading sets the section apart; the rows after it move down one.
        rows = {row.get("r"): row for row in sheet.iter(XLSX_NS + "row")}
        self.assertEqual(sorted(rows), ["1", "2", "3", "4"])
        self.assertEqual(float(rows["2"].get("ht")), xlsx.PAGE_SPACER)
        self.assertEqual([self.fill(tab, ref) for ref in ("B2", "C2")], ["FF" + xlsx.INK] * 2)
        # The words sit between a paper margin on each side, so they start in the second column.
        self.assertEqual(rows["3"].find(f"{XLSX_NS}c[@r='B3']/{XLSX_NS}is/{XLSX_NS}t").text, "Every week")
        self.assertEqual([self.fill(tab, f"{column}{row}") for column in "AD" for row in "1234"],
                         ["FF" + xlsx.PAPER] * 8)
        widths = [float(col.get("width")) for col in sheet.findall(f"{XLSX_NS}cols/{XLSX_NS}col")]
        self.assertEqual((len(widths), widths[0], widths[-1]), (4, xlsx.PAGE_MARGIN, xlsx.PAGE_MARGIN))
        (link,) = sheet.iter(XLSX_NS + "hyperlink")
        # Without display, Google shows the link's address in place of the cell's words.
        self.assertEqual((link.get("ref"), link.get("location"), link.get("display")),
                         ("B4", "'Run log'!A1", "1. Check the Run log"))
        self.assertGreater(float(rows["4"].get("ht")), float(rows["3"].get("ht")))  # the long row is taller
        # Only the heading itself is bold.
        bold = [self.styles.find(XLSX_NS + "fonts")[int(self.look(xlsx._sheet_xml(tab), ref).get("fontId"))]
                .find(XLSX_NS + "b") is not None for ref in ("B3", "C3")]
        self.assertEqual(bold, [True, False])
        # Light lines run under each row and between the two columns of words; the margins are edged too.
        self.assertEqual([self.lines(tab, ref) for ref in ("B1", "B3", "C3", "B4", "A3", "D3")],
                         [{"bottom"}, {"top", "bottom", "right"}, {"top", "bottom"}, {"top", "bottom", "right"},
                          {"right"}, {"left"}])

    def fill(self, tab, ref):
        """The color a cell is filled with, as the styles file writes it."""
        fills = self.styles.find(XLSX_NS + "fills")
        return fills[int(self.look(xlsx._sheet_xml(tab), ref).get("fillId"))].find(
            f"{XLSX_NS}patternFill/{XLSX_NS}fgColor").get("rgb")

    def lines(self, tab, ref):
        """The sides of a cell that have a line, each in the light grey of the page's lines."""
        border = self.styles.find(XLSX_NS + "borders")[int(self.look(xlsx._sheet_xml(tab), ref).get("borderId"))]
        sides = {side.tag.replace(XLSX_NS, ""): side for side in border if side.get("style")}
        self.assertEqual({side.find(XLSX_NS + "color").get("rgb") for side in sides.values()} - {"FF" + xlsx.LINE},
                         set(), ref)
        return set(sides)

    def test_rows_not_written_yet_are_sized_like_the_rest(self):
        tab = xlsx.Tab("Open grants", ["Opportunity"], [], blank_row_lines=4)
        rows = list(ET.fromstring(xlsx._sheet_xml(tab)).iter(XLSX_NS + "row"))
        self.assertEqual(len(rows), xlsx.ROWS_WITH_CHOICES)
        self.assertEqual({(r.get("ht"), r.get("customHeight")) for r in rows[1:]},
                         {("55.5", "1")})

    def test_a_cut_row_shows_its_last_line_whole_and_none_of_the_next(self):
        # Measured in Google Sheets in Chrome: 12-point lines are 18 px apart, and a
        # line's ink runs from 3.5 px to 17 px below where its 18 px begin.
        for lines in (1, 4, 6):
            pixels = xlsx.cut_row_height(lines) * 4 / 3
            self.assertGreaterEqual(pixels, 18 * (lines - 1) + 17 + 1, lines)  # the last line, plus the grid line
            self.assertLessEqual(pixels, 18 * lines + 3.5, lines)  # before the next line's ink

    def test_a_link_to_a_missing_tab_or_an_unknown_format_is_refused(self):
        with self.assertRaisesRegex(ValueError, "Run log"):
            xlsx.write_workbook(Path("unused.xlsx"),
                                [xlsx.Tab("Start", ["Topic"], [["Go"]], page=True, links={0: "Run log"})])
        with self.assertRaisesRegex(ValueError, "percent"):
            xlsx.Tab("Grants", ["Amount"], [], formats={"Amount": "percent"})
        with self.assertRaisesRegex(ValueError, "no such row"):
            xlsx.Tab("Start", ["Topic"], [], page=True, links={0: "Start"})

    def test_settings_that_would_do_nothing_are_refused(self):
        page = {"page": True}
        for asked, settings in (
                ("a list", {"links": {0: "Start"}}),
                ("a page", {**page, "max_lines": 4}),
                ("a page", {**page, "blank_row_lines": 4}),
                ("a page", {**page, "formats": {"Topic": "link"}}),
                ("a page", {**page, "choices": {"Topic": ["Yes"]}}),
                ("not a heading", {**page, "bold_rows": [0], "links": {0: "Start"}})):
            with self.subTest(settings=settings), self.assertRaisesRegex(ValueError, asked):
                xlsx.Tab("Start", ["Topic"], [["Go"], [""]], **settings)
        with self.assertRaisesRegex(ValueError, "no words"):
            xlsx.Tab("Start", ["Topic"], [["Go"], [""]], page=True, links={1: "Start"})

    def test_a_link_names_its_tab_as_spelled_and_keeps_only_writable_text(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "links.xlsx"
        xlsx.write_workbook(path, [xlsx.Tab("Start", ["Topic"], [["Step\x01 one"]], page=True, links={0: "run LOG"}),
                                   xlsx.Tab("Run log", ["A"], [])])
        with zipfile.ZipFile(path) as archive:
            (link,) = ET.fromstring(archive.read("xl/worksheets/sheet1.xml")).iter(XLSX_NS + "hyperlink")
        self.assertEqual((link.get("location"), link.get("display")), ("'Run log'!A1", "Step  one"))

    def test_a_web_address_stays_on_one_line_and_never_makes_a_row_taller(self):
        address = "https://example.org/" + "a" * 200
        tab = xlsx.Tab("Funders", ["Funder", "Filing"], [["A FOUNDATION", address]],
                       widths={"Filing": 30}, max_lines=4, formats={"Filing": "link"})
        sheet = ET.fromstring(xlsx._sheet_xml(tab))
        self.assertIsNone(list(sheet.iter(XLSX_NS + "row"))[1].get("ht"))
        alignment = self.look(xlsx._sheet_xml(tab), "B2").find(XLSX_NS + "alignment")
        self.assertNotEqual(alignment.get("wrapText"), "1")

    def test_a_page_row_with_line_breaks_is_tall_enough_for_each_line(self):
        one = xlsx.Tab("Start", ["Topic"], [["a"]], {"Topic": 30}, page=True)
        three = xlsx.Tab("Start", ["Topic"], [["a\nb\nc"]], {"Topic": 30}, page=True)
        height = lambda tab: float(list(ET.fromstring(xlsx._sheet_xml(tab)).iter(XLSX_NS + "row"))[1].get("ht"))
        self.assertEqual(height(three) - height(one), 2 * xlsx.PAGE_LINE_HEIGHT)

    def test_column_letters_carry_past_z(self):
        self.assertEqual([xlsx.column_letters(i) for i in (0, 25, 26, 27)], ["A", "Z", "AA", "AB"])


class SpreadsheetSafeTest(unittest.TestCase):
    def test_text_that_would_run_as_a_formula_is_defused(self):
        self.assertEqual(spreadsheet_safe("=HYPERLINK(\"http://x\")"), "'=HYPERLINK(\"http://x\")")
        self.assertEqual(spreadsheet_safe("+1 212 555 0100"), "'+1 212 555 0100")

    def test_ordinary_text_and_numbers_pass_through(self):
        self.assertEqual(spreadsheet_safe("FOOD PANTRY"), "FOOD PANTRY")
        self.assertEqual(spreadsheet_safe(25000), 25000)


if __name__ == "__main__":
    unittest.main()
