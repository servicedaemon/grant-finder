"""Tests for the parts around the reader: fallback, "newest" choice, and safe cells.

Run from the project folder:  python3 -m unittest discover -s funders -t .
"""
import datetime
import tempfile
import unittest
import urllib.error
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from funders import store, xlsx
from funders.build import FILINGS_TO_TRY, published_index_rows, read_foundation, recent_years
from funders.irs_sources import IndexRow
from funders.parse_990pf import Filing, parse_filing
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

    def test_a_grant_list_shorter_than_the_declared_total_is_called_partial(self):
        hidden = SAMPLE.replace(b"<TotalGrantOrContriPdDurYrAmt>30000<", b"<TotalGrantOrContriPdDurYrAmt>90000<")
        store.save_filing(self.conn, OLDER, parse_filing(hidden))
        (funder, listed), = store.funders(self.conn)
        self.assertEqual(grant_list_note(listed, funder), "Partial: lists $30,000 of $90,000 paid")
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
        self.assertEqual(funder_row[4:7], [1, 25000, 25000])  # grants like ours, total, typical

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
        self.assertEqual([(c.get("min"), c.get("max"), c.get("width")) for c in columns], [("1", "1", "34")])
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
                         [(None, None), ("60", "1"), (None, None)])
        uncapped = xlsx.Tab("Funders", ["Funder", "How to ask"], [["A FOUNDATION", long_ask]], widths={"How to ask": 60})
        self.assertNotIn("customHeight", xlsx._sheet_xml(uncapped))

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
                         ["sheetViews", "cols", "sheetData", "dataValidations"])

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
