"""The "Start here" tab: what the team does with each kind of lead.

The other tabs are tables. This one is the page people read first, so it is
written as short rows: a topic on the left, what to do on the right, with a
bold row at the top of each section. It is the only place this guidance
lives; the setup instructions and the README point here instead of repeating
it.

Where the advice comes from: Candid's guides on letters of inquiry, on
foundations that do not take unsolicited requests, on how much to ask for and
on what to do after a decision; the Grantsmanship Center on closed-door
foundations and on what to do after a verdict; and the wording of IRS Form
990-PF itself. It is general practice, which is why the third row says a
funder's own instructions come first.
"""
import datetime
from dataclasses import dataclass
from enum import Enum
from typing import Dict, List, Sequence, Tuple, Union

from funders.report import KEPT_MARK, LAST_REFRESH, NEW_MARK, ONE_GRANT
from new_org.first_leads import Lead
from open_grants.sheet_layout import OPEN_GRANTS_TAB, RUN_LOG_TAB
from organization.sheet import NEXT_STEP, NOTES, STATUS, STATUS_MEANINGS, WHO

TAB = "Start here"
COLOR = "E0A84A"  # gold, so the tab people should open first is easy to find
COLUMNS = ["Topic", "What to do"]
WIDTHS = {"Topic": 34, "What to do": 90}

OPENING = [
    ["What's in here",
     "Possible funders and open grants for your group. Claude, an AI tool, gathered them from public tax "
     "records and funders' own websites, and it can misread things. Before you count on a date, an amount or a "
     "rule, check it on the funder's own page. Long cells are cut short so the rows stay even: click one to "
     "read all of it."],
    ["Questions about a grant?",
     "Open the grant finder's folder in Claude and ask about any row: what it pays for, whether you seem to "
     "fit, what to gather and how to apply. Claude helps you get ready. The application's words are yours."],
]

FIRST_LEADS = "Start with these"
FIRST_LEADS_ABOUT = ("Claude read the funder's own page for each of these, on the date shown. Pick one. Open its link "
                     "and answer the question after Check first. Then find its row in the Open grants tab and "
                     f"fill in \"{STATUS}\". Not sure yet? Choose Looking into it, and put your question and a "
                     f"date in \"{NEXT_STEP}\".")

# Each section: its heading, a line about it, and its rows.
Section = Tuple[str, str, List[List[str]]]
EVERY_WEEK = "Every week"
SECTIONS: List[Section] = [
    (EVERY_WEEK, "About fifteen minutes. One person can do it, or you can do it together at the start of a "
                   "meeting.", [
        ["1. Check the Run log",
         "Look at the date on the newest row first. If it's more than a week or so old, the check hasn't been "
         "running, so new grants and changed dates may be missing. Then read every row since you last "
         "looked: what was added, which funder pages couldn't be opened, what changed on a funder's page, "
         "and anything someone needs to look up by hand. When a deadline changes, the grant's row keeps the old "
         f"date, so write the new one in \"{NEXT_STEP}\"."],
        ["2. Go through Open grants",
         "Sort by \"Days left\" to see the nearest deadlines first: click the small icon beside that heading "
         "and choose Sort A to Z. A deadline two weeks away or less shows in gold, and one that has passed "
         "shows in grey. For each row with no status yet, open the "
         f"link and check the deadline and who can apply. Then fill in \"{STATUS}\". If you're going for it, "
         f"fill in \"{WHO}\" and \"{NEXT_STEP}\" too."],
        ["3. Check on what's in progress",
         "On Open grants and Funders to watch, look at every row with a status, apart from Turned down and Not "
         f"for us. Does each one have a name and a dated \"{NEXT_STEP}\"? If a next step has gone by, do it, "
         "change the date, or mark the row Not for us."],
    ]),
    ("Your four columns",
     "The last four columns on Open grants and Funders to watch are for your team to fill in. When the funders "
     "list is refreshed, your notes move with their funders.", [
        [STATUS,
         "Blank means nobody has looked yet. "
         + " ".join(f"{choice}: {meaning}." for choice, meaning in STATUS_MEANINGS.items())],
        [WHO, "One name per row, so it's clear who's handling it."],
        [NEXT_STEP, "What happens next, and by when. For example: Email the funder our question by Jan 15."],
        [NOTES,
         "Anything you learned that the row doesn't say. If you mark a row Not for us, write down why, so "
         "nobody checks it again."],
    ]),
    ("Open grants", "Grants you could apply for now or soon.", [
        ["Before you decide",
         "Read the funder's guidelines first. Check that groups like yours can apply, that they fund your kind "
         "of work in your area, and that the amount makes sense for you. If it doesn't fit, mark it Not for us "
         "and move on."],
        ["If something's unclear",
         "Read all of the guidelines, then ask the funder about anything they don't cover. Many funders are glad "
         "to get a short email or call before you apply, unless their page says not to."],
        ["Documents to gather once",
         "Funders ask for a lot of the same things, so keep these together in one shared folder: your IRS "
         "determination letter (the letter saying you're tax-exempt, or your fiscal sponsor's), your EIN (your "
         "nine-digit IRS number), a list of your board members, this year's budget, a budget for the project, "
         "your latest financial statements and your latest Form 990 (your yearly IRS return). If you only file "
         "the short 990-N e-postcard, it has no financial numbers in it, so plan to send your own. A few funders "
         "want an audited financial statement. The row says so if their page does."],
    ]),
    ("Funders to watch", "Private foundations whose tax returns show grants to groups like yours.", [
        ["Reading a row",
         "\"Grants like ours\" is how many of their grants went to work like yours, and \"Largest examples\" "
         "names the biggest. \"Typical grant\" is the middle amount, or \"" + ONE_GRANT + "\" when there is only "
         "one to go by. That one gift isn't a guide to how much to ask for. The Matching grants tab lists each of "
         "those grants. The best leads have funded groups like yours: the same cause, the same area, a similar "
         "size. Tax returns run a year or two behind, so read the funder's own website before you reach out. The "
         "\"Website\" column has the address when their return gives one. Most don't, so you may have to search "
         "for it."],
        ["How to apply: Gives instructions",
         "Their tax return says how to ask, but it may be out of date. Some of these funders have since stopped "
         "taking requests, so check their website first. If they're still open, follow \"How to ask\", "
         "\"Deadlines\" and \"Restrictions\". Those are the foundation's own words from its tax return. "
         "See if their website gives a grant range, and ask for about what they usually give, or less if they "
         "don't know you yet. If they want a letter of inquiry (a short first letter asking whether they'd "
         "consider a request), keep it to two or three pages unless they say otherwise: who you are, how much "
         "you're asking for, the need, what you'll do, and who else is funding it. Only attach what they ask for."],
        ["How to apply: Invite only",
         "On their tax return, the foundation checked a box saying they only give to groups they choose and "
         "don't take requests they didn't ask for. Most foundations check it, and a proposal from a group they "
         "don't know rarely works. Still, look at their website. If it says they take requests now, go with "
         "the website. Some will also welcome a short introduction."],
        ["Getting to know a funder",
         "Focus on the few that match you best. Ask your board, volunteers and current funders whether anyone "
         "knows someone on the foundation's board, or a group it already funds, and ask for an introduction. Or "
         "send a short note in your own words that introduces your work and asks how they choose who to fund. "
         "Don't ask for money in that first note."],
        ["How to apply: Not stated in filing",
         "Their tax return doesn't say either way. Look for their website."],
    ]),
    ("After you apply", "Hearing back can take months.", [
        ["While you wait",
         f"Set \"{STATUS}\" to Applied, and put the date you expect to hear back in \"{NEXT_STEP}\"."],
        ["If you get it",
         "Thank them right away and ask how they'd like to be credited. Then find out when their reports are "
         f"due, and put the first date in \"{NEXT_STEP}\"."],
        ["If they say no",
         "Thank them anyway. Ask if you can apply again, what would have made your request stronger, and "
         "whether they know another funder you should try. Some won't answer, and that's normal. Write in "
         f"\"{NOTES}\" whether it was a no for now or a no for good."],
    ]),
    ("Keeping it up to date", "When your group changes, the leads should too.", [
        ["When something changes",
         "Open the grant finder folder in Claude and tell it what changed. For example: \"Add this funder's page "
         "to our watchlist\", \"We have audited financial statements now\", or \"Stop showing grants under "
         "$1,000\"."],
        ["Refreshing the funders list",
         "Funders to watch and Matching grants come from tax returns, and they don't update on their own. About "
         "once a year, open the grant finder folder in Claude and say \"refresh the funders list\". Your notes "
         f"stay with the right funders. Afterwards the \"{LAST_REFRESH}\" column marks the funders that are "
         f"\"{NEW_MARK}\". Funders that dropped off the list stay at the bottom, marked \"{KEPT_MARK}\", if your "
         "team wrote about them."],
    ]),
]

class RunBy(Enum):
    """Who keeps the Sheet up to date after today."""
    THE_GROUP = "the group, from its own copy of the grant finder"
    SOMEONE_ELSE = "whoever set it up, who runs the weekly check for them"
    NOBODY = "nobody: it is a one-time list"


# A group handed a finished Sheet has no Claude and no folder to open. These rows
# read differently for them; every other row is the same for everyone.
SET_UP_BY = "the person who set up this Sheet for you"
HANDED_OVER = {
    "Questions about a grant?":
        "Read the funder's page first. If you're still not sure whether you fit or what to gather, ask "
        f"{SET_UP_BY}. You don't need Claude, or any program, to use this Sheet. The application's words are "
        "yours, and nobody contacts a funder for you.",
    "When something changes":
        f"Tell {SET_UP_BY}. For example: a funder's page to add, that you have audited financial statements "
        "now, or that grants under $1,000 aren't worth your time. You can also ask them to stop at any time. "
        "The Sheet stays yours.",
    "Refreshing the funders list":
        "Funders to watch and Matching grants come from tax returns, and they don't update on their own. About "
        f"once a year, ask {SET_UP_BY} to refresh them. Your notes stay with the right funders. Afterwards the "
        f"\"{LAST_REFRESH}\" column marks the funders that are \"{NEW_MARK}\". Funders that dropped off the "
        f"list stay at the bottom, marked \"{KEPT_MARK}\", if your team wrote about them.",
}

ONE_TIME = [
    "This is a one-time list",
    "It won't update itself. Put any deadline you care about in your own calendar, with a reminder to read the "
    "funder's page again before you start writing. Every week or two, look at the rows with a status and see "
    f"whether the \"{NEXT_STEP}\" is done. For a fresh list later, ask {SET_UP_BY}."]

# The weekly steps link to the tab each one is about.
LINKED_STEPS = {"1. Check the Run log": RUN_LOG_TAB, "2. Go through Open grants": OPEN_GRANTS_TAB,
                "3. Check on what's in progress": OPEN_GRANTS_TAB}


@dataclass(frozen=True)
class Guide:
    rows: List[List[str]]
    section_rows: List[int]  # where each section's heading landed in rows
    links: Dict[int, str]  # row number to the tab it opens


def _day(day: Union[datetime.date, str]) -> str:
    return day if isinstance(day, str) else f"{day:%b} {day.day}, {day.year}"


def first_lead_rows(first: Sequence[Lead]) -> List[List[str]]:
    """The section's heading and a row for each lead."""
    return [[FIRST_LEADS, FIRST_LEADS_ABOUT]] + [
        [f"{lead.funder}: {lead.program}",
         f"{lead.why}\nAmount: {lead.amount}\nDeadline: {_day(lead.deadline)}\nFirst step: {lead.first_step}\n"
         f"Check first: {lead.check_first}\n{lead.link} (checked {_day(lead.checked_on)})"]
        for lead in first]


def guide(run_by: RunBy = RunBy.THE_GROUP, first: Sequence[Lead] = ()) -> Guide:
    """The page's rows, which depend on who keeps the Sheet up to date."""
    instead = {} if run_by is RunBy.THE_GROUP else HANDED_OVER
    sections = SECTIONS
    rows = [[topic, instead.get(topic, what)] for topic, what in OPENING]
    if run_by is RunBy.NOBODY:
        rows.append(ONE_TIME)
        sections = [section for section in SECTIONS if section[0] != EVERY_WEEK]
    section_rows: List[int] = []
    if first:
        section_rows.append(len(rows))
        rows += first_lead_rows(first)
    for heading, about, section in sections:
        section_rows.append(len(rows))
        rows += [[heading, about], *([topic, instead.get(topic, what)] for topic, what in section)]
    links = {row: LINKED_STEPS[topic] for row, (topic, _) in enumerate(rows) if topic in LINKED_STEPS}
    return Guide(rows, section_rows, links)
