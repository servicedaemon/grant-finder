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
from typing import List, Tuple

from funders.report import KEPT_MARK, LAST_REFRESH, NEW_MARK
from open_grants.sheet_layout import OPEN_GRANTS_TAB, RUN_LOG_TAB
from organization.sheet import NEXT_STEP, NOTES, STATUS, STATUS_MEANINGS, WHO

TAB = "Start here"
COLOR = "E0A84A"  # gold, so the tab people should open first is easy to find
COLUMNS = ["Topic", "What to do"]
WIDTHS = {"Topic": 34, "What to do": 90}

OPENING = [
    ["What's in here",
     "Possible funders and open grants for your group, gathered from public tax records and funders' own "
     "websites. The grant finder can misread things, so before you count on a date, an amount or a rule, check "
     "it on the funder's page. Every row links to it. Long cells are cut short so the rows stay even: click "
     "one to read all of it."],
    ["Applications are yours to write",
     "The grant finder never writes or sends applications. That part is yours, in your own words."],
    ["If this tab and a funder disagree", "Go with the funder."],
]

# Each section: its heading, a line about it, and its rows.
Section = Tuple[str, str, List[List[str]]]
SECTIONS: List[Section] = [
    ("Every week", "About fifteen minutes. One person can do it, or you can do it together at the start of a "
                   "meeting.", [
        ["1. Check the Run log",
         "The newest row says what the weekly check added, which funder pages it couldn't open, what changed on "
         "a funder's page, and anything someone needs to look up by hand."],
        ["2. Go through Open grants",
         "Sort by \"Days left\" to see the nearest deadlines first: click the small icon beside that heading "
         "and choose Sort A to Z. A deadline two weeks away or less shows in gold, and one that has passed "
         "shows in grey. For each row with no status yet, open the "
         f"link and check the deadline and who can apply. Then fill in \"{STATUS}\". If you're going for it, "
         f"fill in \"{WHO}\" and \"{NEXT_STEP}\" too."],
        ["3. Check on what's in progress",
         "Look at the rows marked Applying or Applied. Is each next step still on track?"],
    ]),
    ("Your four columns",
     "The last four columns on Open grants and Funders to watch belong to your team. The grant finder never "
     "changes what you type there, and when you refresh the funders list, your notes stay beside the right "
     "funder.", [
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
         "of work in your area, and that the amount makes sense for you. A poor fit is the most common reason "
         "for a no, so if it doesn't fit, mark it Not for us and move on."],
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
         "names the biggest. \"Typical grant\" is the middle amount. The Matching grants tab lists each of "
         "those grants. The best leads have funded groups like yours: the same cause, the same area, a similar "
         "size. Tax returns run a year or two behind, so find the funder's own website before you reach out."],
        ["How to apply: Accepts applications",
         "Follow \"How to ask\", \"Deadlines\" and \"Restrictions\". Those are the foundation's own words from "
         "its tax return. See if their website gives a grant range, and ask for about what they usually give, "
         "or less if they don't know you yet. If they want a letter of inquiry (a short first letter asking "
         "whether they'd consider a request), keep it to two or three pages unless they say otherwise: who you are, how much you're asking for, the need, what you'll do, and who "
         "else is funding it. Only attach what they ask for."],
        ["How to apply: Invite only",
         "On their tax return, the foundation checked a box saying they only give to groups they choose and "
         "don't take requests they didn't ask for. Most foundations check it, and a proposal from a group they "
         "don't know rarely works. Still, look at their website: some will welcome a short introduction or a "
         "letter of inquiry anyway."],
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
    ("Keeping it up to date", "When your group changes, let the grant finder know, so the leads stay useful.", [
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

ROWS: List[List[str]] = [*OPENING]
SECTION_ROWS: List[int] = []  # where each section's heading landed in ROWS
for heading, about, rows in SECTIONS:
    SECTION_ROWS.append(len(ROWS))
    ROWS += [[heading, about], *rows]

# The weekly steps link to the tab each one is about.
LINKED_STEPS = {"1. Check the Run log": RUN_LOG_TAB, "2. Go through Open grants": OPEN_GRANTS_TAB,
                "3. Check on what's in progress": OPEN_GRANTS_TAB}
LINKS = {row: LINKED_STEPS[topic] for row, (topic, *_) in enumerate(ROWS) if topic in LINKED_STEPS}
