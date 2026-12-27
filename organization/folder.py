"""Where one organization's files live.

Every program here works for one organization at a time, named by its folder:

    python3 -m funders.report --org orgs/example-park

The folders under orgs/ are kept out of git: an organization's answers, its
results and the address of its Google Sheet are private to whoever runs this.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ORGS = "orgs"  # the folder every organization's own folder sits in; .gitignore keeps it out of git


@dataclass(frozen=True)
class OrgFolder:
    profile: Path  # who is applying; the weekly check judges grants against it
    watchlist: Path  # the funder pages the weekly check re-reads
    funder_rule: Path  # which past grants count as "work like ours"
    federal_search: Path  # what to ask Grants.gov for
    first_leads: Path  # the few checked leads "Start here" opens with; may not exist
    reviewed: Path  # opportunities the weekly check has already judged
    out: Path  # tables written for the Google Sheet


def in_folder(folder: Path) -> OrgFolder:
    """The standard layout: everything for one organization in one folder."""
    return OrgFolder(
        profile=folder / "profile.md",
        watchlist=folder / "watchlist.md",
        funder_rule=folder / "funder_rule.json",
        federal_search=folder / "federal_search.json",
        first_leads=folder / "first_leads.json",
        reviewed=folder / "reviewed.json",
        out=folder / "out",
    )


def add_org_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--org", metavar="FOLDER", required=True,
                        help="the organization's folder, such as orgs/example-park")


def must_be_private(folder: Path) -> None:
    """Refuse a folder that git would publish. Only what sits directly inside orgs/ is kept out of git."""
    if folder.resolve().parent.name != ORGS:
        raise ValueError(f"An organization's folder has to sit directly inside {ORGS}/, such as "
                         f"{ORGS}/example-park, not {str(folder)!r}. That keeps its answers out of anything shared.")


def chosen(org: str) -> OrgFolder:
    """The files of the organization whose folder was named on the command line."""
    folder = Path(org)
    try:
        must_be_private(folder)
    except ValueError as error:
        raise SystemExit(str(error))
    if not folder.is_dir():
        raise SystemExit(f"There is no folder {folder}. Create it with: python3 -m new_org.scaffold {folder}")
    return in_folder(folder)
