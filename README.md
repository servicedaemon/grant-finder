# Grant finder

A free tool that helps small nonprofits find grants. Open this folder in
Claude, answer a few questions about your group, and you get a Google Sheet
of funders and open grants that a quick weekly check keeps up to date. The
grant finder is free and open source; Claude, which does the work, needs a
paid plan.

It only finds leads. It never writes or sends applications, and
you should check every row on the funder's own page before you count on it.

## What you get

One Google Sheet with five tabs:

| Tab | What is in it |
|---|---|
| Start here | What to do with each kind of lead. Read it first. |
| Open grants | Grants you could apply for now or soon, with the deadline, who can apply and a link. The weekly check adds new ones. |
| Funders to watch | Private foundations that have given money to groups like yours, from their yearly tax returns: how much, to whom, and whether they take applications. |
| Matching grants | The individual grants behind that list. |
| Run log | What each weekly check did, and what it could not read. |

The last four columns on Open grants and Funders to watch are for your team:
"Your status", "Who has it", "Next step" and "Notes". The grant finder never
changes what you type there.

## What you need

- A Mac or Windows computer. So far it has only been tried on a Mac.
- The Claude desktop app on a paid Claude plan. Claude does the work: it
  reads the public records, loads funders' pages and fills the Sheet.
- A Google account, for the Sheet. If you would rather not connect Google to
  Claude, you get a spreadsheet file to upload yourself.
- Python 3.9 or newer, a free program this tool runs on. Claude checks for it
  and tells you how to get it. On a Mac, a window may pop up offering to
  install "developer tools": accept it, wait for it to finish, and tell
  Claude to carry on.
- About an hour, most of it Claude's. Your part is ten to fifteen minutes of
  answering questions.

## Start from zero

You do not need to know how to code.

1. **Install Claude.** Download the desktop app from
   https://claude.com/download and sign in. Anthropic's own walkthrough is
   at https://code.claude.com/docs/en/desktop-quickstart
2. **Download this project.** On this project's GitHub page, press the green
   "Code" button and choose "Download ZIP". Unzip it somewhere you will find
   again, such as Documents. You get a folder called `grant-finder-main`.
3. **Open the folder in Claude.** In the app, go to the Code tab, choose to
   work on this computer ("Local"), choose "Open folder" and pick
   `grant-finder-main`: the folder that has this README directly inside it.
4. **Connect Google.** Add the Google Drive and Google Sheets connectors.
   Look for "Add connectors" under the + next to the message box, or for
   "Connectors" in the app's settings. You can skip this and upload the
   spreadsheet yourself at the end.
5. **Ask.** Type: `Set up the grant finder for my organization`
6. **Answer its questions.** "I don't know" is a fine answer. Claude may ask
   your permission before it runs commands. The commands read public data
   and write files inside this folder.
7. **Open your Sheet.** Claude gives you the link when it is done. Read the
   "Start here" tab first.

If Claude stops because you reached your plan's usage limit, nothing is lost.
Come back after the limit resets, open the same folder and type `carry on
setting up the grant finder`.

**Keep the folder where it is.** Your answers live only inside it, in
`orgs/`, and the weekly check looks for it at the place it was set up. If you
move or rename the folder, tell Claude so it can write the weekly
instructions again. If you download a newer copy of this project later, copy
your `orgs` folder into it.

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

Not tried yet: a real first-time person doing it alone, and Windows.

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
- Filings do not record a funder's website. Claude looks each one up.
- The funders list in a Sheet does not update by itself; someone has to ask
  Claude to refresh it. A refresh has been tried twice on one test Sheet,
  and not yet on a real organization's Sheet.
- Where few funders have websites a program can read, the watchlist is short.
  The Vermont test ended with six pages, and the state library's own grants
  page refused automated readers.
- Open grants come only from pages on the organization's watchlist. A funder
  that is not listed is not checked.

## License

MIT. See `LICENSE`.
