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
from organization.sheet import NEXT_STEP, NOTES, STATUS, STATUS_MEANINGS, WHO

TAB = "Start here"
COLUMNS = ["Topic", "What to do"]
WIDTHS = {"Topic": 34, "What to do": 90}

OPENING = [
    ["What this Sheet is",
     "Leads for funding, gathered from public records and from funders' own web pages. Every row is a lead for "
     "a person to check: software read the page, and software makes mistakes. Before you rely on a date, an "
     "amount or a rule, read it on the funder's own page. Each row links to it."],
    ["What it does not do",
     "It never writes or sends an application or a letter. That part is yours, in your own words."],
    ["If this page and a funder disagree", "Follow the funder. Its own instructions always come first."],
]

# Each section: its heading, a line about it, and its rows.
Section = Tuple[str, str, List[List[str]]]
SECTIONS: List[Section] = [
    ("Each week", "About fifteen minutes, by one person or at the start of a meeting.", [
        ["1. Read the Run log",
         "Its last row says what the weekly check added, which pages it could not read, what now reads "
         "differently on a funder's page, and which leads a person has to look up by hand."],
        ["2. Go through Open grants",
         "The smallest numbers under \"Days left\" are the nearest deadlines, and you can sort by that column. "
         "For each row with an empty status: open the link and check the deadline and who can apply against the "
         f"funder's page. Then fill in \"{STATUS}\" and, if you are going ahead, \"{WHO}\" and \"{NEXT_STEP}\"."],
        ["3. Check what is in motion",
         "Look at the rows marked Applying or Applied. Is each next step still on track?"],
    ]),
    ("Your four columns",
     "The last four columns of Open grants and Funders to watch. They are yours: no software changes what you "
     "type in them.", [
        [STATUS,
         "Empty: nobody has looked yet. "
         + " ".join(f"{choice}: {meaning}." for choice, meaning in STATUS_MEANINGS.items())],
        [WHO, "One name, so that every lead in motion belongs to somebody."],
        [NEXT_STEP,
         "The next thing to do and the date to do it by. For example: Email the program officer by Jan 15."],
        [NOTES,
         "What you learned that the row does not say. When you mark a row Not for us, say why, so nobody checks "
         "it twice."],
    ]),
    ("An open grant", "A row on the Open grants tab: a call for applications you could answer now.", [
        ["Before you decide",
         "Read the funder's guidelines and check the fit first: your kind of group is eligible, your work and "
         "your neighborhood are what they pay for, and the grant is a size you can use. A poor match with the "
         "funder's priorities is the usual reason for a no. If it does not fit, mark it Not for us and move on."],
        ["If something is unclear",
         "Read the guidelines through, then ask the funder only what they do not answer. Many funders welcome a "
         "short call or email before you apply, unless their page says not to."],
        ["Papers to gather once",
         "Funders ask for much the same things, so keep them in one shared folder: your IRS determination letter "
         "(or your fiscal sponsor's) and EIN, a list of board members, this year's budget, a budget for the "
         "project, your latest financial statements, and your latest Form 990. If you only file the 990-N "
         "e-postcard, it carries no financial figures, so expect to send your own. Some funders want an audit; "
         "the row says so when the page does."],
    ]),
    ("A funder to watch",
     "A row on the Funders to watch tab: a foundation whose IRS return shows grants to groups like yours.", [
        ["What the row tells you",
         "\"Grants like ours\" counts its grants that matched your kind of work, and \"Largest examples\" names "
         "the biggest. \"Typical grant\" is the middle amount of those grants. The Matching grants tab lists "
         "each grant behind a row. The best leads gave to groups like yours in cause, place and size. Filings "
         "run a year or two behind, so treat the row as history and look for the funder's own website before "
         "you act."],
        ["How to apply: Accepts applications",
         "Follow \"How to ask\", \"Deadlines\" and \"Restrictions\"; they are the foundation's own words from its "
         "IRS return. Check its website for a stated range, and ask for an amount near what it usually gives, or "
         "less if it does not know you yet. If it wants a letter of inquiry, keep it to two or three pages "
         "unless it says otherwise: who you are and how much you are asking for, the need, what you will do, and "
         "who else is funding it. Attach only what it asks for."],
        ["How to apply: Invite only",
         "On its IRS return the foundation ticked the box saying it gives only to groups it has chosen and does "
         "not accept unsolicited requests. Most foundations tick it, and a proposal sent cold rarely pays off. "
         "It is not always a fixed policy, though: check the foundation's website, because some of them still "
         "take a short introduction or a letter of inquiry."],
        ["Getting to know one",
         "Put your effort into the few that match you best. Ask your board, volunteers and funders whether "
         "anyone knows a trustee or a group it already funds, and ask for an introduction. Or write a short "
         "letter, in your own words, that introduces your work and asks how it chooses the groups it funds, "
         "without asking for money."],
        ["How to apply: Not stated in filing",
         "The return does not say either way. Look for the foundation's website."],
    ]),
    ("After you apply", "An answer can take months.", [
        ["While you wait",
         f"Set \"{STATUS}\" to Applied and put the date you expect an answer in \"{NEXT_STEP}\"."],
        ["If you win",
         "Thank the funder right away and ask how it would like the grant acknowledged. Then find the dates its "
         f"reports are due and put the first one in \"{NEXT_STEP}\"."],
        ["If you are turned down",
         "Thank the funder anyway. Ask whether you may apply again, what would have made the request stronger, "
         "and whether it knows another funder you should try. Some will not answer, and that is normal. Write "
         f"in \"{NOTES}\" whether it was a no for now or a no for good."],
    ]),
    ("Keeping it current", "The Sheet is only as good as what the grant finder knows about you.", [
        ["When something changes",
         "Open the grant finder folder in Claude and say what changed. For example: \"Add this funder's page to "
         "our watchlist\", \"We now have audited statements\", or \"Stop listing grants under $1,000\"."],
        ["Refreshing the funders list",
         "Funders to watch and Matching grants show what IRS returns said when they were made, and they do not "
         "update by themselves. About once a year, open the grant finder folder in Claude and say \"refresh the "
         "funders list\". Your four columns stay beside the same funders. Afterwards a column called "
         f"\"{LAST_REFRESH}\" says \"{NEW_MARK}\" beside funders that are new, and \"{KEPT_MARK}\" beside "
         "funders that left the list but stay, at the bottom, because your team wrote about them."],
    ]),
]

ROWS: List[List[str]] = [*OPENING]
SECTION_ROWS: List[int] = []  # where each section's heading landed in ROWS
for heading, about, rows in SECTIONS:
    SECTION_ROWS.append(len(ROWS))
    ROWS += [[heading, about], *rows]
