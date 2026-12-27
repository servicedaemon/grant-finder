"""Tests for refreshing the funders list without losing what the team typed.

Run from the project folder:  python3 -m unittest discover
"""
import json
import tempfile
import unittest
from pathlib import Path

from funders import refresh, report, store
from funders.refresh import Fate, Move, Plan, SheetRow, TabInfo, TabRead
from organization import folder
from organization.sheet import TEAM_COLUMNS

ROOT = Path(__file__).resolve().parent.parent
BLANK = ("",) * 4


def funder(ein, name=None):
    """A row of the funders table as the report makes it: name, EIN, then the other columns."""
    return [name or f"FOUNDATION {ein}", ein] + [""] * (len(report.FUNDER_COLUMNS) - 2)


def old_tab(*rows, header=refresh.SETUP_LAYOUT):
    return TabRead(tuple(header), tuple(rows))


class EinTest(unittest.TestCase):
    def test_an_ein_is_found_however_it_is_written(self):
        self.assertEqual(refresh.ein_of("13-6126105"), "136126105")
        self.assertEqual(refresh.ein_of(" 136126105 "), "136126105")

    def test_leading_zeros_a_spreadsheet_dropped_come_back(self):
        self.assertEqual(refresh.ein_of("43254349"), "043254349")

    def test_text_that_is_not_an_ein_is_not_one(self):
        for text in ("", "n/a", "13612610X", "1361261050"):
            self.assertIsNone(refresh.ein_of(text), text)


class MergeTest(unittest.TestCase):
    def merged(self, new_table, *rows):
        return refresh.merge(new_table, old_tab(*rows))

    def test_a_funder_in_both_lists_keeps_its_row_of_notes(self):
        notes = SheetRow(5, "222222222", ("Applied", "Sam", "Hear back by Mar 1", "Sent the LOI"))
        placements, dropped = self.merged([funder("111111111"), funder("222222222")], notes)
        self.assertEqual([p.fate for p in placements], [Fate.NEW, Fate.CARRIED])
        self.assertIs(placements[1].old, notes)
        self.assertEqual(dropped, [])

    def test_a_new_funder_takes_its_ranked_place_and_is_marked(self):
        placements, _ = self.merged([funder("111111111"), funder("222222222")], SheetRow(2, "222222222", BLANK))
        self.assertEqual(placements[0].cells[1], "111111111")
        self.assertEqual(placements[0].cells[-1], refresh.NEW_MARK)
        self.assertEqual(placements[1].cells[-1], "")

    def test_a_funder_that_left_but_was_written_on_stays_at_the_bottom_marked(self):
        gone = SheetRow(2, "999999999", ("Not for us", "", "", "Only funds hospitals"))
        placements, dropped = self.merged([funder("111111111")], gone, SheetRow(3, "111111111", BLANK))
        self.assertEqual([p.fate for p in placements], [Fate.CARRIED, Fate.KEPT])
        self.assertIs(placements[-1].old, gone)
        self.assertEqual(placements[-1].cells[-1], refresh.KEPT_MARK)
        self.assertEqual(set(placements[-1].cells[:-1]), {""})  # copied over from the old row instead
        self.assertEqual(dropped, [])

    def test_a_funder_that_left_with_nothing_typed_beside_it_is_dropped(self):
        silent = SheetRow(2, "999999999", BLANK)
        placements, dropped = self.merged([funder("111111111")], silent)
        self.assertEqual([p.fate for p in placements], [Fate.NEW])
        self.assertEqual(dropped, [silent])

    def test_a_row_with_notes_but_no_ein_is_kept_as_it_is(self):
        by_hand = SheetRow(7, "", ("Looking into it", "Ana", "", "A family fund a board member knows"))
        placements, _ = self.merged([funder("111111111")], by_hand)
        self.assertEqual(placements[-1].fate, Fate.KEPT)

    def test_of_two_rows_for_one_funder_the_one_written_on_is_carried(self):
        written = SheetRow(9, "111111111", ("Reached out", "", "", ""))
        placements, dropped = self.merged([funder("111111111")], SheetRow(2, "111111111", BLANK), written)
        self.assertIs(placements[0].old, written)
        self.assertEqual([row.number for row in dropped], [2])

    def test_of_two_rows_for_one_funder_the_one_written_on_is_carried_even_if_it_comes_first(self):
        written = SheetRow(2, "111111111", ("Reached out", "", "", ""))
        placements, dropped = self.merged([funder("111111111")], written, SheetRow(9, "111111111", BLANK))
        self.assertIs(placements[0].old, written)
        self.assertEqual([row.number for row in dropped], [9])

    def test_two_rows_for_one_funder_both_written_on_are_refused(self):
        with self.assertRaisesRegex(ValueError, "Rows 2 and 9 are both the funder with EIN 111111111"):
            self.merged([funder("111111111")], SheetRow(2, "111111111", ("Applied", "", "", "")),
                        SheetRow(9, "111111111", ("", "", "", "call back")))

    def test_a_row_cannot_be_built_in_a_state_that_makes_no_sense(self):
        row = SheetRow(2, "111111111", BLANK)
        with self.assertRaises(ValueError):
            refresh.Placement(Fate.NEW, (), row)
        with self.assertRaises(ValueError):
            refresh.Placement(Fate.CARRIED, (), None)
        with self.assertRaises(ValueError):
            refresh.Placement(Fate.KEPT, (), row)  # nothing written on it to keep it for


class PlanTest(unittest.TestCase):
    def setUp(self):
        self.old = old_tab(SheetRow(2, "333333333", ("Not for us", "", "", "wrong match")),
                           SheetRow(3, "111111111", ("Applied", "Sam", "", "")),
                           SheetRow(4, "222222222", BLANK))
        placements, _ = refresh.merge([funder("444444444"), funder("111111111"), funder("222222222")], self.old)
        self.plan = refresh.make_plan(placements, self.old, "2027-11-02")

    def test_only_rows_the_team_wrote_on_are_moved(self):
        self.assertEqual(self.plan.moves, (
            Move(3, 3, ("Applied", "Sam", "", ""), False),
            Move(2, 5, ("Not for us", "", "", "wrong match"), True),
        ))

    def test_the_plan_says_which_funder_each_row_should_show(self):
        self.assertEqual(self.plan.eins, ("444444444", "111111111", "222222222", "333333333"))

    def test_a_plan_reads_back_the_same_from_its_file(self):
        self.assertEqual(Plan.from_json(self.plan.to_json()), self.plan)


TABS = [TabInfo(10, "Start here", 0), TabInfo(11, "Open grants", 1), TabInfo(12, "Funders to watch", 2),
        TabInfo(13, "Matching grants", 3), TabInfo(14, "Run log", 4),
        TabInfo(15, "Copy of Refreshed funders", 5), TabInfo(16, "Copy of Refreshed grants", 6)]


class RequestsTest(unittest.TestCase):
    def plan(self, moves, header=refresh.SETUP_LAYOUT):
        return Plan("2027-11-02", tuple(header), (), tuple(moves), ())

    def test_the_teams_cells_are_copied_by_google_with_neighbours_in_one_go(self):
        batch = refresh.requests(self.plan([Move(4, 2, BLANK, False), Move(5, 3, BLANK, False),
                                            Move(9, 7, BLANK, False)]), TABS)
        copies = [r["copyPaste"] for r in batch if "copyPaste" in r]
        self.assertEqual(len(copies), 2)
        first = copies[0]
        self.assertEqual(first["pasteType"], "PASTE_NORMAL")
        self.assertEqual(first["source"], {"sheetId": 12, "startRowIndex": 3, "endRowIndex": 5,
                                           "startColumnIndex": 17, "endColumnIndex": 21})
        self.assertEqual(first["destination"], {"sheetId": 15, "startRowIndex": 1, "endRowIndex": 3,
                                                "startColumnIndex": 18, "endColumnIndex": 22})

    def test_a_tab_refreshed_before_has_the_teams_columns_one_further_along(self):
        batch = refresh.requests(self.plan([Move(4, 2, BLANK, False)], refresh.REFRESHED_LAYOUT), TABS)
        self.assertEqual(batch[0]["copyPaste"]["source"]["startColumnIndex"], 18)

    def test_a_kept_funder_from_a_sheet_without_websites_lands_under_the_right_headings(self):
        for header in (refresh.SETUP_LAYOUT_WITHOUT_WEBSITES, refresh.REFRESHED_LAYOUT_WITHOUT_WEBSITES):
            batch = refresh.requests(self.plan([Move(6, 40, BLANK, True)], header), TABS)
            landed = {}
            for copy in (r["copyPaste"] for r in batch if "copyPaste" in r):
                source, to = copy["source"], copy["destination"]
                self.assertEqual((source["startRowIndex"], source["endRowIndex"]), (5, 6))  # row 6, every block
                self.assertEqual((to["startRowIndex"], to["endRowIndex"]), (39, 40))
                for i in range(source["endColumnIndex"] - source["startColumnIndex"]):
                    landed[refresh.REFRESHED_LAYOUT[to["startColumnIndex"] + i]] = header[source["startColumnIndex"] + i]
            self.assertEqual(landed, {heading: heading for heading in header if heading != report.LAST_REFRESH})

    def test_a_kept_funder_brings_its_whole_row_and_is_kept_short(self):
        batch = refresh.requests(self.plan([Move(6, 40, BLANK, True), Move(8, 41, BLANK, True)]), TABS)
        whole = [r["copyPaste"] for r in batch if "copyPaste" in r and r["copyPaste"]["source"]["startColumnIndex"] == 0]
        self.assertEqual([(c["source"]["startRowIndex"], c["destination"]["startRowIndex"]) for c in whole],
                         [(5, 39), (7, 40)])
        self.assertEqual(whole[0]["source"]["endColumnIndex"], len(report.FUNDER_COLUMNS))
        (height,) = [r["updateDimensionProperties"] for r in batch if "updateDimensionProperties" in r]
        self.assertEqual((height["range"]["startIndex"], height["range"]["endIndex"]), (39, 41))

    def test_the_old_tabs_are_hidden_as_a_backup_and_the_new_ones_take_their_place(self):
        batch = refresh.requests(self.plan([]), TABS)
        self.assertEqual(batch, [
            {"updateSheetProperties": {"properties": {"sheetId": 12, "title": "Funders to watch before 2027-11-02",
                                                      "hidden": True}, "fields": "title,hidden"}},
            {"updateSheetProperties": {"properties": {"sheetId": 13, "title": "Matching grants before 2027-11-02",
                                                      "hidden": True}, "fields": "title,hidden"}},
            {"updateSheetProperties": {"properties": {"sheetId": 15, "title": "Funders to watch", "index": 2},
                                       "fields": "title,index"}},
            {"updateSheetProperties": {"properties": {"sheetId": 16, "title": "Matching grants", "index": 3},
                                       "fields": "title,index"}},
        ])
        self.assertFalse([r for r in batch if "deleteSheet" in r])  # nothing is deleted

    def test_a_second_refresh_on_one_day_gets_its_own_backup_name(self):
        titles = ["Funders to watch before 2027-11-02", "Funders to watch before 2027-11-02 (2)"]
        self.assertEqual(refresh.backup_title("Funders to watch", "2027-11-02", titles),
                         "Funders to watch before 2027-11-02 (3)")

    def test_a_copy_left_from_an_earlier_try_stops_it(self):
        with self.assertRaisesRegex(ValueError, "has 2"):
            refresh.requests(self.plan([]), TABS + [TabInfo(17, "Copy of Refreshed funders 2", 7)])

    def test_a_teams_own_tab_with_a_name_like_ours_is_left_alone(self):
        budget = TabInfo(17, "Refreshed grants budget", 7)
        self.assertEqual(refresh.requests(self.plan([]), TABS + [budget]), refresh.requests(self.plan([]), TABS))
        without_ours = [tab for tab in TABS if tab.sheet_id != 16]
        with self.assertRaisesRegex(ValueError, "the spreadsheet has 0"):
            refresh.requests(self.plan([]), without_ours + [budget])


class SavedReadsTest(unittest.TestCase):
    """What Claude saves from the Sheet, read back."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.saved = Path(self.folder.name)

    def save(self, header, eins, team, team_columns="Q1:Z1000"):
        tab = "'Funders to watch'!"
        for name, where, values in (("header.json", "A1:Z1", [header]), ("eins.json", "B1:B1000", eins),
                                    ("team.json", team_columns, team)):
            reply = {"range": tab + where, "values": values} if values else {"range": tab + where}
            (self.saved / name).write_text(json.dumps(reply))

    def test_rows_are_read_with_their_numbers_and_short_rows_filled_out(self):
        self.save(list(refresh.SETUP_LAYOUT), [["EIN"], ["111111111"], [], ["043254349"]],
                  [["Filing", *TEAM_COLUMNS], ["https://x.org", "Applied", "Sam"],
                   ["", "", "", "", "a note on an empty row"]])
        tab = refresh.read_tab(self.saved)
        self.assertEqual(tab.rows, (SheetRow(2, "111111111", ("Applied", "Sam", "", "")),
                                    SheetRow(3, "", ("", "", "", "a note on an empty row")),
                                    SheetRow(4, "043254349", BLANK)))

    def test_a_refreshed_tab_is_read_one_column_further_along(self):
        self.save(list(refresh.REFRESHED_LAYOUT), [["EIN"], ["111111111"]],
                  [["Filing", report.LAST_REFRESH, *TEAM_COLUMNS], ["https://x.org", "New", "Applied"]])
        self.assertEqual(refresh.read_tab(self.saved).rows[0].team, ("Applied", "", "", ""))

    def test_a_sheet_made_before_there_was_a_website_column_can_still_be_refreshed(self):
        for header, team in ((refresh.SETUP_LAYOUT_WITHOUT_WEBSITES, [[*TEAM_COLUMNS], ["Applied", "Sam"]]),
                             (refresh.REFRESHED_LAYOUT_WITHOUT_WEBSITES,
                              [[report.LAST_REFRESH, *TEAM_COLUMNS], ["New", "Applied", "Sam"]])):
            self.save(list(header), [["EIN"], ["111111111"]], team)
            self.assertEqual(refresh.read_tab(self.saved).rows[0].team, ("Applied", "Sam", "", ""))

    def test_a_column_someone_added_is_refused_by_name(self):
        self.save(list(refresh.SETUP_LAYOUT) + ["Board contact"], [["EIN"]], [["Filing", *TEAM_COLUMNS]])
        with self.assertRaisesRegex(ValueError, 'Column V .* is headed "Board contact", where the grant finder '
                                                "expects no column at all"):
            refresh.read_tab(self.saved)

    def test_a_column_moved_or_renamed_is_refused_by_name(self):
        header = list(refresh.SETUP_LAYOUT)
        header[17] = "Status"
        self.save(header, [["EIN"]], [["Filing", *TEAM_COLUMNS]])
        with self.assertRaisesRegex(ValueError, 'Column R .* is headed "Status", where the grant finder expects '
                                                '"Your status"'):
            refresh.read_tab(self.saved)

    def test_text_typed_in_a_column_with_no_heading_is_refused_by_row_and_column(self):
        self.save(list(refresh.SETUP_LAYOUT), [["EIN"], ["111111111"]],
                  [["Filing", *TEAM_COLUMNS], ["https://x.org", "Applied", "", "", "", "call Tuesday"]])
        with self.assertRaisesRegex(ValueError, "Row 2 .* has something in column V, which has no heading"):
            refresh.read_tab(self.saved)

    def test_a_team_read_that_stops_short_is_refused_because_notes_past_it_would_be_lost(self):
        for team_columns, missed in (("Q1:V1000", "stops at column V, and the tab goes on to column Z"),
                                     ("Q1:Z2", "stops at row 2, and the tab goes on to row 1000")):
            self.save(list(refresh.REFRESHED_LAYOUT), [["EIN"], ["111111111"]],
                      [["Filing", report.LAST_REFRESH, *TEAM_COLUMNS]], team_columns=team_columns)
            with self.assertRaisesRegex(ValueError, missed):
                refresh.read_tab(self.saved)

    def test_a_note_past_the_last_heading_of_a_refreshed_tab_is_refused(self):
        self.save(list(refresh.REFRESHED_LAYOUT), [["EIN"], ["111111111"]],
                  [["Filing", report.LAST_REFRESH, *TEAM_COLUMNS],
                   ["https://x.org", "", "", "", "", "active note", "call Tuesday"]])
        with self.assertRaisesRegex(ValueError, "Row 2 .* has something in column W, which has no heading"):
            refresh.read_tab(self.saved)

    def test_a_read_of_the_wrong_range_is_refused(self):
        self.save(list(refresh.SETUP_LAYOUT), [["EIN"]], [list(TEAM_COLUMNS)], team_columns="R1:Z1000")
        with self.assertRaisesRegex(ValueError, "team.json holds"):
            refresh.read_tab(self.saved)

    def test_a_read_that_starts_lower_down_is_refused(self):
        self.save(list(refresh.SETUP_LAYOUT), [["EIN"]], [list(TEAM_COLUMNS)], team_columns="Q10:Z1000")
        with self.assertRaisesRegex(ValueError, "team.json holds"):
            refresh.read_tab(self.saved)

    def test_a_long_result_the_app_saved_as_text_is_read_too(self):
        reply = {"range": "'Funders to watch'!B1:B1000", "values": [["EIN"], ["111111111"]]}
        (self.saved / "x.json").write_text(json.dumps([{"type": "text", "text": json.dumps(reply)}]))
        self.assertEqual(refresh.saved_range(self.saved / "x.json", "B1:B").values, [["EIN"], ["111111111"]])

    def test_the_tabs_are_read_from_the_spreadsheets_properties(self):
        reply = {"content": {"sheets": [{"properties": {"sheetId": 7, "title": "Start here", "index": 0}},
                                        {"properties": {"sheetId": 8, "title": "Run log"}}]}}
        (self.saved / "tabs.json").write_text(json.dumps(reply))
        self.assertEqual(refresh.tab_infos(self.saved / "tabs.json"),
                         [TabInfo(7, "Start here", 0), TabInfo(8, "Run log", 0)])


class PlanStepTest(unittest.TestCase):
    def test_no_plan_is_made_from_a_state_the_database_has_not_finished(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        org = folder.in_folder(Path(place.name))
        org.funder_rule.write_text(json.dumps({"state": "NY", "cause_words": ["park"]}))
        conn = store.connect(Path(place.name) / "grants.sqlite")
        self.addCleanup(conn.close)
        with self.assertRaisesRegex(ValueError, "has not finished reading NY"):
            refresh.plan_step(org, Path(place.name), "2027-11-02", conn)
        self.assertFalse((Path(place.name) / refresh.PLAN).exists())


class BeforeAndAfterTest(unittest.TestCase):
    def setUp(self):
        old = old_tab(SheetRow(2, "333333333", ("Not for us", "", "", "wrong match")),
                      SheetRow(3, "111111111", ("Applied", "Sam", "Mar 1, 2027", "=HYPERLINK(...)")))
        placements, _ = refresh.merge([funder("444444444"), funder("111111111")], old)
        self.plan = refresh.make_plan(placements, old, "2027-11-02")
        self.after = [SheetRow(2, "444444444", BLANK),
                      SheetRow(3, "111111111", ("Applied", "Sam", "Mar 1, 2027", "=HYPERLINK(...)")),
                      SheetRow(4, "333333333", ("Not for us", "", "", "wrong match"))]

    def test_nothing_changed_since_the_plan_is_nothing(self):
        self.assertEqual(refresh.changed_since(self.plan, TabRead(self.plan.old_header, self.plan.snapshot)), "")

    def test_a_cell_typed_after_the_plan_stops_the_change(self):
        typed = self.plan.snapshot[:1] + (SheetRow(3, "111111111", ("Applied", "Sam", "", "")),)
        self.assertEqual(refresh.changed_since(self.plan, TabRead(self.plan.old_header, typed)), "Row 3 changed.")

    def test_a_refresh_that_went_as_planned_passes_the_check(self):
        self.assertEqual(refresh.check(self.plan, TabRead(refresh.REFRESHED_LAYOUT, tuple(self.after))), [])

    def test_notes_beside_the_wrong_funder_are_caught(self):
        self.after[1], self.after[2] = (SheetRow(3, "111111111", ("Not for us", "", "", "wrong match")),
                                        SheetRow(4, "333333333", ("Applied", "Sam", "Mar 1, 2027", "=HYPERLINK(...)")))
        problems = refresh.check(self.plan, TabRead(refresh.REFRESHED_LAYOUT, tuple(self.after)))
        self.assertEqual(len(problems), 2)
        self.assertIn("Row 3 holds", problems[0])

    def test_team_cells_the_refresh_did_not_put_there_are_caught(self):
        self.after[0] = SheetRow(2, "444444444", ("", "", "", "stray"))
        problems = refresh.check(self.plan, TabRead(refresh.REFRESHED_LAYOUT, tuple(self.after)))
        self.assertEqual(problems, ["Row 2 holds ['', '', '', 'stray'] in the team's columns, where it should "
                                    "hold ['', '', '', '']."])


class LayoutTest(unittest.TestCase):
    def test_the_reads_cover_the_ein_and_every_column_the_team_can_have(self):
        self.assertEqual(refresh.READS, {"header.json": "1:1", "eins.json": "B1:B", "team.json": "Q1:ZZ"})
        self.assertEqual(refresh.SETUP_LAYOUT_WITHOUT_WEBSITES[16:], tuple(TEAM_COLUMNS))  # Q, the earliest place
        self.assertEqual(refresh.REFRESHED_LAYOUT[17:], (report.LAST_REFRESH, *TEAM_COLUMNS))  # V, the last

    def test_the_refreshed_tab_has_the_mark_before_the_teams_columns_and_their_dropdown(self):
        funders_tab, grants_tab = report.tabs([], [], report.REFRESHED_FUNDER_COLUMNS,
                                              (refresh.STAGING_FUNDERS, refresh.STAGING_GRANTS))
        self.assertEqual(tuple(funders_tab.header), refresh.REFRESHED_LAYOUT)
        self.assertEqual(list(funders_tab.choices), ["Your status"])
        self.assertEqual(grants_tab.name, refresh.STAGING_GRANTS)

    def test_setup_still_makes_the_tab_without_the_mark(self):
        funders_tab, _ = report.tabs([], [])
        self.assertEqual(tuple(funders_tab.header), refresh.SETUP_LAYOUT)

    def test_claudes_steps_name_the_same_reads_files_and_tabs_as_the_program(self):
        steps = (ROOT / "funders" / "refresh_steps.md").read_text(encoding="utf-8")
        for name, asked in refresh.READS.items():
            self.assertIn(name, steps)
            self.assertIn(f"'Funders to watch'!{asked}", steps)
        for word in (refresh.BEFORE, refresh.AGAIN, refresh.AFTER, refresh.TABS, refresh.WORKBOOK,
                     refresh.STAGING_FUNDERS, refresh.STAGING_GRANTS, refresh.NEW_MARK, refresh.KEPT_MARK,
                     "funders.refresh plan", "funders.refresh requests", "funders.refresh check"):
            self.assertIn(word, steps)


if __name__ == "__main__":
    unittest.main()
