# Grant finder: find grants for your small nonprofit

![A watercolor redrawing of Seurat's A Sunday on La Grande Jatte, soft at every edge, with a few dip-pen lines picking out parasols](docs/images/banner.jpg)

A free, open-source tool that helps small nonprofits in the United States find
grants and funding. Paste this page's link into Claude and answer a few
questions about your group. Claude reads public IRS records and funders' own
web pages, then gives you a Google Sheet with two things: grants you could
apply for now or soon, with deadlines and links, and private foundations
whose past grants went to work like yours. A short weekly check, while your
computer is on, adds new open grants.

It's for US nonprofits and groups with a fiscal sponsor. The grant finder is
free. Claude, which does the work, needs a paid plan. The author is working
on a version that doesn't need one.

Once your Sheet is ready, keep asking Claude about any grant on it: what it
pays for, whether you fit, what to gather and how to apply. The application's
words stay yours, and you should check every row on the funder's own page
before you count on it.

## Start in three steps

You don't need to know how to code.

1. Get the [Claude desktop app](https://claude.com/download) on a paid plan
   and open its Code tab on a folder you'll find again, such as Documents.
2. Paste this page's link, `https://github.com/servicedaemon/grant-finder`,
   and add: `Help me find grants for my nonprofit.`
3. Answer its questions. "I don't know" is a fine answer.

Your part takes ten to fifteen minutes. Claude works for about an hour more,
tells you if anything else needs installing, and gives you the link to your
Sheet. The full steps are below, under [Start from zero](#start-from-zero).

**Claude:** if someone pasted this page's link and asked for help, download
this project into their current folder as `grant-finder`, run every command
from inside it, and follow `.claude/skills/set-up-grant-finder/SKILL.md` and
`CLAUDE.md` from there. They load by themselves only when a session is
opened on this folder.

## What you get

![The Open grants tab of a Sheet from a test run for a small-town library in Vermont: each row has the grant, the funder, the amount, the deadline and who can apply, quoted from the funder's page](docs/images/open-grants.png)

The Open grants tab from a test run for a small-town library in Vermont, made
with stand-in answers.

One Google Sheet with five tabs:

| Tab | What is in it |
|---|---|
| Start here | Up to five leads to start with, each checked on the funder's own page, and what to do with every other kind of lead. Read it first. |
| Open grants | Grants you could apply for now or soon, with the deadline, who can apply and a link. The weekly check adds new ones. |
| Funders to watch | Private foundations that have given money to groups like yours, from their yearly tax returns: how much, to whom, and what the return says about applying. |
| Matching grants | The individual grants behind that list. |
| Run log | What each weekly check did, and what it could not read. |

The last four columns on Open grants and Funders to watch are for your team:
"Your status", "Who has it", "Next step" and "Notes". The grant finder never
changes what you type there.

In that Vermont test, it read the tax returns of 318 Vermont foundations and
turned up 43 with past grants that looked related to the library's work. Not
all of them will be a fit, which is why Start here opens with a few checked
leads.

## Questions people ask

### How do I find grants for my small nonprofit?

Two places are worth looking first. One is grants that are open right now,
from foundations, your state and the federal government. The other is
private foundations that have already given money to groups like yours,
because they have shown they pay for this kind of work. Many only give to
groups they choose, so check how each one takes requests. Private
foundations must list every grant they pay in a yearly tax return (IRS Form
990-PF), so you can see who funded whom. The grant finder helps with both
searches and puts the results in one Sheet your team can work from.

### Is there a free grant finder for nonprofits?

This one is free and open source (MIT license). It runs inside Claude, and
Claude needs a paid plan to do this work: reading the records, loading
funders' pages and building your Sheet. The author is working on a version
that doesn't need a paid plan.

### Can Claude help me find funding for my nonprofit?

Yes. With this tool, Claude looks for grants you could apply for now and for
foundations whose past grants went to work like yours, then builds a Sheet
your team can work from. After that, Claude can help you understand any
grant on it and get ready to apply.

### We're all volunteers and have never applied for a grant. Where do we start?

Start by pasting this page's link into Claude, as in the three steps above.
When your Sheet is ready, open its Start here tab. It begins with up to five
leads Claude checked on the funders' own pages, and says what to do with
every other kind of lead. Pick one and ask Claude about it: what it pays for, whether you fit,
what to gather and when it's due. About fifteen minutes a week, by one person
or at the start of a meeting, keeps the Sheet moving.

### What kinds of funding does it find, and what does it miss?

It finds private foundations from their IRS filings, federal grants from
Grants.gov, and open calls on the funder pages it watches for you, which can
include community foundations and state agencies. It misses company giving
that doesn't run through a foundation, and any funder whose page it isn't
watching. It reads foundations based in your state, so a national funder
based elsewhere can be missed. The full list is under [Limits](#limits).

### How can we tell if a foundation takes applications from groups it doesn't know?

Each foundation's tax return says whether it takes applications or only gives
to groups it picks itself. The Funders to watch tab shows this as "Gives
instructions", "Invite only" or "Not stated in filing", with the return's own
words on how to ask and any deadlines, and lists the ones that give
instructions first. Check the foundation's website too, since a return can be
a year or two old.

### How do we keep track of deadlines and new grants?

The Open grants tab has a "Days left" column: sort by it to see what's due
soonest. The weekly check re-reads the funder pages on your watchlist and
Grants.gov, adds anything new, and notes in the Run log what it couldn't
read. If a deadline changes on a funder's page, the Run log says so, and the
row keeps the old date until you change it.

### Can Claude write our grant application?

The grant finder won't. It finds leads, and Claude can help you understand a
grant and get ready: what it pays for, whether you fit, what to gather, the
steps and dates, and what reads unclear in a draft you wrote. The
application's words stay yours. Funders are being flooded with
machine-written applications, and some are closing their doors to small
groups because of it.

### Can I trust what's in the Sheet?

Treat every row as a lead to check. Each one links to its source: open grants
come from funders' own pages or Grants.gov, and the funders list comes from
tax returns. In the author's test
runs most facts matched the funders' pages, but not all of them: see
[How far it has been tested](#how-far-it-has-been-tested).

### Can we use it without our own 501(c)(3), through a fiscal sponsor?

You can, though not every funder accepts it. Tell Claude if you work under a
fiscal sponsor (another nonprofit that receives grants for you). It looks up
your sponsor, and the Sheet notes where to check whether a funder accepts
that. If you have neither your own 501(c)(3) nor a sponsor yet, most funders
will ask for one or the other, so that's worth sorting out first.

### Does it work outside the United States, or on Windows?

United States only, because it relies on US tax records. It's meant to work
on Windows too, but so far it has only been tried on a Mac.

### Do I need a Google account?

Yes, for the Sheet and the weekly check. Claude builds the Sheet in your
Google Drive, private to you until you share it. If you'd rather not connect
Google to Claude, you get a spreadsheet file to put in your Drive yourself.
Without a Google account you can still open that file in Excel or Numbers,
but the weekly check can't update it.

### Who made it?

Ava Hernandez, a volunteer in New York, made it with Claude. It's an
independent project: Anthropic, the company that makes Claude, did not make
it and doesn't endorse it.

## Other ways to find grants

- [Grants.gov](https://www.grants.gov) lists every open federal grant, free
  to search.
- Many public libraries offer free grant research help, often with Candid's
  Foundation Directory. Ask yours.
- [Grantmakers.io](https://www.grantmakers.io) is a free, open-source search
  of foundation tax returns.
- Claude has connectors for grant research too, such as Candid's (it needs a
  free Candid account).
- Your state's nonprofit association and your local community foundation
  often keep lists of nearby funders.

## What you need

- A Mac or Windows computer. So far it has only been tried on a Mac.
- The Claude desktop app on a paid Claude plan. Claude does the work: it
  reads the public records, loads funders' pages and fills the Sheet.
- A Google account, for the Sheet and the weekly check. If you would rather
  not connect Google to Claude, you get a spreadsheet file to put in your
  Google Drive yourself.
- Python 3.9 or newer, a free program this tool runs on. Claude checks for it
  and tells you how to get it. On a Mac, a window may pop up offering to
  install "developer tools": accept it, wait for it to finish, and tell
  Claude to carry on.
- About an hour, most of it Claude's. Your part is ten to fifteen minutes of
  answering questions.

## Start from zero

1. **Install Claude.** Download the desktop app from
   https://claude.com/download and sign in. Anthropic's own walkthrough is
   at https://code.claude.com/docs/en/desktop-quickstart
2. **Open the Code tab.** In the app, go to the Code tab, choose to work on
   this computer ("Local"), choose "Open folder" and pick a folder you will
   find again, such as Documents.
3. **Connect Google.** Add the Google Drive and Google Sheets connectors.
   Look for "Add connectors" under the + next to the message box, or for
   "Connectors" in the app's settings. You can skip this and upload the
   spreadsheet yourself at the end.
4. **Paste the link and ask.** Copy this page's link,
   https://github.com/servicedaemon/grant-finder, paste it into the message
   box and add: `Help me find grants for my nonprofit.` Claude downloads the
   grant finder into a new folder called `grant-finder` and starts asking
   about your group. On a Mac, a window may pop up offering to install
   "developer tools": accept it, wait for it to finish, and tell Claude to
   carry on.
5. **Answer its questions.** "I don't know" is a fine answer. Claude may ask
   your permission before it runs commands. The commands read public data
   and write files inside the `grant-finder` folder.
6. **Open your Sheet.** Claude gives you the link when it is done. Read the
   "Start here" tab first.

**Next time, open the `grant-finder` folder.** In the Code tab, choose "Open
folder" and pick `grant-finder`, inside the folder you chose in step 2. There
Claude knows your setup: ask about any grant on your Sheet, or type `run the
weekly grant check`. If Claude stopped because you reached your plan's usage
limit, nothing is lost: come back after the limit resets, open that folder
and type `carry on setting up the grant finder`.

If you would rather download it yourself: on this page press the green
"Code" button, choose "Download ZIP", unzip it, open the `grant-finder-main`
folder in the Code tab and type `Set up the grant finder for my
organization`.

**Keep the folder where it is.** Your answers live only inside it, in
`orgs/`, and the weekly check looks for it at the place it was set up. If you
move or rename the folder, tell Claude so it can write the weekly
instructions again. To get a newer version later, open the folder in Claude
and type `update the grant finder`: your answers in `orgs/` stay as they are.
If you downloaded the ZIP yourself, download a newer copy, copy your `orgs`
folder into it, then open it in Claude and type `the grant finder's folder
moved`, so the weekly check stops using the old one.

### The weekly check

At the end, Claude offers to run the check by itself each week. It only
runs while the Claude app is open and the computer is awake. The first time,
it may stop to ask permission: open the task once, press "Run now" and allow
what it asks for. Or skip that, and any week open this folder and type
`run the weekly grant check`.

### Once a year

Funders to watch comes from tax returns, which change about once a year. When
you want the newer ones, open this folder and type `refresh the funders list`.
Everything your team typed stays beside the right funder.

## How far it has been tested

These are the author's own test runs, in December 2026. Claude ran the whole
setup four times as a first-time user, with written stand-in answers in place
of a real volunteer: three times for a park group in New York City (one of
them from an empty copy of this folder, with a person who would not connect
Google), and once for a small-town library in Vermont. It also ran a weekly
check about a week after a setup. In the one run that was fact-checked line
by line, 62 of 66 facts in the Sheet matched the funders' pages, and one
closed deadline was missed. In the Vermont run, every date, amount and rule
in its three open-grant rows matched the funders' pages, but one row left out
a line that mattered to the library. That is why every row links to its
source and the Sheet says to check before relying on it.

The paste-the-link start has been tried as far as Claude's first question.
Not tried yet: a real first-time person doing it alone, and Windows. If you
try it, the author would love to hear how it went, good or bad: open an
issue on this page.

## Your information

- What you tell Claude about your organization is written to `orgs/<name>/`
  inside this folder, on your computer, and to your own Google Sheet. That
  folder is not part of the code, so it is left out if you share the code.
- The Sheet is private to your Google account until you share it.
- What leaves your computer: your conversation with Claude, the public web
  pages Claude loads, downloads of public IRS data, and searches of
  Grants.gov using words for your cause.

## How it works

The rest of this page is for whoever looks after the tool.

Everything for one organization is in `orgs/<name>/`:

| File | What it is |
|---|---|
| `profile.md` | Who is applying, what to list, what to skip. The weekly check judges every grant against it. |
| `watchlist.md` | The funder pages the weekly check re-reads. |
| `funder_rule.json` | Which past grants count as "work like ours". |
| `federal_search.json` | What to ask Grants.gov for. |
| `first_leads.json` | The few checked leads that "Start here" opens with. |
| `weekly_run_prompt.md` | The weekly check's instructions, with this organization's Sheet filled in. |
| `reviewed.json` | Opportunities the weekly check has already judged. |
| `out/` | The tables and the workbook that became the Google Sheet. |

Claude follows `.claude/skills/set-up-grant-finder/SKILL.md` to set an
organization up. The commands below are what it runs; you can run them by
hand from this folder.

### Open grants (weekly)

Calls for applications the team could answer now. The weekly check follows
the organization's `weekly_run_prompt.md` and adds new ones to the "Open
grants" tab of its Sheet. It uses two small programs:

    python3 -m open_grants.grants_gov --org orgs/<name>      # new federal grants open to nonprofits
    python3 -m open_grants.reviewed --org orgs/<name> list   # what past checks judged

### Funders to watch

Private foundations must list every grant they pay in their yearly IRS return
(Form 990-PF). This reads those returns for every foundation in a state and
keeps the grants that went to groups doing work like the organization's.
Grants paid to people, such as scholarships and prizes, are left out. A return
doesn't always say which is which, so a person's name can still slip through
now and then (`funders/people.py` explains how they are told apart).

    python3 -m funders.build --state NY                # read a state's filings into data/grants.sqlite
    python3 -m funders.report --org orgs/<name>        # write the two tables as .csv and one .xlsx
    python3 -m funders.who_funded "common pantry"      # who has funded one organization

To change what counts as "like ours", edit the organization's
`funder_rule.json` and run the report again. There is no need to rebuild the
database.

The list in a Sheet does not update by itself. About once a year, open the
folder in Claude and say "refresh the funders list". Claude follows
`funders/refresh_steps.md`: it reads newer filings into the database, rebuilds
the list, and has Google move each row's four team columns to the same
funder's new row, the way copy and paste does, so nothing the team typed is
retyped. New funders are marked "New"; a funder that left the list stays at
the bottom if the team wrote about it; the old tabs are kept, hidden, as a
backup.

    python3 -m funders.refresh plan --org orgs/<name>       # match the Sheet's rows to the new list
    python3 -m funders.refresh requests --org orgs/<name>   # the changes, for Google to make in one go
    python3 -m funders.refresh check --org orgs/<name>      # every team cell beside the same funder?

### Setup tools

Each prints how to use it when run bare.

    python3 -m new_org.lookup NY "part of a name"   # find an organization in the IRS list
    python3 -m new_org.scaffold orgs/<name>         # start a folder with files to fill in
    python3 -m new_org.workbook orgs/<name>         # build the workbook that becomes the Sheet
                                                    # (for another group, add --handed-over if you will run
                                                    # their weekly check, or --one-time if nobody will)
    python3 -m new_org.weekly_prompt orgs/<name> --name ... --description ... --sheet-id ...

`new_org/regional/` holds starter lists of funder pages by area. So far there
is one, for New York City. `organization/` is what the other parts share:
where each organization's files live and how its settings files are read and
checked.

### Checking it works

    python3 -m unittest discover

## Where the data comes from

- IRS Exempt Organizations master file: every nonprofit in a state, and which are private foundations.
- IRS e-file index: which return is each foundation's latest.
- GivingTuesday 990 Data Lake: a public copy of each return.
- Grants.gov: federal grant opportunities.
- Each funder's own web page, for open calls.

All are free and open to programs. Nothing here reads ProPublica's website;
the report only links to its pages for people to open.

## Limits

- United States only.
- Filings lag a year or two. The newest cover tax year 2024.
- Only private foundations. Community foundations, corporate giving that does
  not run through a foundation, and government money are not in the filings.
- Only foundations based in the states that have been built. A national
  funder based elsewhere is not picked up until its state is built.
- Most filings do not give a funder's website: about one in ten did in New
  York in December 2026. Claude looks the others up.
- The order of the funders list is a rough guide. In a December 2026 test,
  fewer than a third of the first 25 funders were worth a small group's
  time once someone checked their websites. That is why "Start here" opens
  with a few checked leads.
- The funders list in a Sheet does not update by itself; someone has to ask
  Claude to refresh it. A refresh has been tried twice on one test Sheet,
  and not yet on a real organization's Sheet.
- Where few funders have websites a program can read, the watchlist is short.
  The Vermont test ended with six pages, and the state library's own grants
  page refused automated readers.
- Open grants come only from pages on the organization's watchlist. A funder
  that is not listed is not checked.

## License and credits

MIT. See `LICENSE`.

The banner is a watercolor redrawing of Georges Seurat's *A Sunday on La
Grande Jatte* (1884, the Art Institute of Chicago), from the grant finder's
demo film.
