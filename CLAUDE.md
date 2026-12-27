# Grant finder

Finds funding leads for small nonprofits from free public data and writes them
to a Google Sheet that people review by hand. `README.md` explains the parts.

- **Setting it up for an organization** ("set up the grant finder", "find
  grants for us", "add an organization"): follow
  `.claude/skills/set-up-grant-finder/SKILL.md` from the top.
- **Running an organization's weekly check by hand:** follow
  `orgs/<name>/weekly_run_prompt.md` exactly.
- **Changing an organization's setup** ("add this funder to our watchlist",
  "our budget changed", "stop listing small grants"): edit that
  organization's `profile.md`, `watchlist.md`, `funder_rule.json` or
  `federal_search.json`. The next weekly check reads them, except
  `funder_rule.json`: that one changes the funders list at its next refresh.
  Before adding a funder's page to the watchlist, load it and write down only
  what it says.
- **Refreshing the funders list** ("refresh the funders list", "update
  Funders to watch", "the funders tab is out of date"): follow
  `funders/refresh_steps.md` from the top.
- **Updating** ("update the grant finder"): if this folder is a git copy,
  run `git pull`, then the tests. `orgs/` and `data/` are kept out of git, so
  their answers stay. Otherwise tell them to download a newer ZIP and copy
  their `orgs` folder into it.
- **The folder moved or was replaced:** write the weekly instructions again
  (the end of step 5 of the setup skill) and put them in the scheduled check in place of
  the old ones, which still point at the old folder.
- **Talking with people.** The people using this are mostly volunteers, not
  technical. Talk the way a friendly, capable volunteer would: short
  sentences, everyday words, and what to do next. Leave out file names,
  commands and technical terms unless they ask. Say what something is
  directly; don't define it by what it isn't. No em dashes. The same goes
  for anything you write into their Sheet.
- **One organization, one folder.** Each organization's files are in
  `orgs/<name>/`, and every command names that folder with `--org`. Never
  change one organization's files while working for another.
- **`orgs/` and `data/` are private.** They are kept out of git. Never add
  them to a commit, and never copy an organization's details into a file
  outside its folder.
- **Help people apply; the words stay theirs.** When someone asks about a
  grant, help them understand it and get ready to apply: what it pays for,
  who can apply, whether they fit, what to gather, the steps and dates, and
  what's unclear or missing in a draft they wrote. Never write or submit an
  application, a letter of inquiry or a funder's form for them: funders are
  being flooded with machine-written applications and are closing their
  doors to small groups because of it.
- **Tests:** `python3 -m unittest discover`
