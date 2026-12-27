"""The few leads a group should start with, each checked on the funder's own page.

A list of two hundred funders gives a volunteer nowhere to begin, and tax
returns alone can't say which of them would take a request today. So whoever
sets up the grant finder opens the funders' pages, picks up to five that a
group like this could really pursue, and writes them in first_leads.json:

    {
      "leads": [
        {
          "funder": "Example Foundation",
          "program": "Garden Grants",
          "amount": "Up to $5,000",
          "deadline": "2027-02-01",
          "why": "They paid $5,000 for a garden two blocks away in 2024.",
          "first_step": "Send the short inquiry form on their Apply page.",
          "check_first": "Do they count a fiscal sponsor's tax letter?",
          "link": "https://example.org/apply",
          "checked_on": "2026-12-21"
        }
      ]
    }

They become the "Start with these" section of the "Start here" tab, and the
first rows of "Open grants", where the team writes down what it decided. No
good leads is an honest answer: with none, the section is left out.
"""
from __future__ import annotations

import datetime
import re
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

from funders.xlsx import Cell, date_cell
from open_grants.sheet_layout import WRITTEN_COLUMNS
from organization import settings

MOST = 5  # more than this is a list again, and nobody knows where to begin


@dataclass(frozen=True)
class Lead:
    funder: str
    program: str
    amount: str  # what the page says, or "Not stated"
    deadline: Union[datetime.date, str]  # the day applications close, or a few words when there is no such day
    why: str  # what makes this one likely, with the fact it rests on
    first_step: str  # the first thing the funder's page says to do
    check_first: str  # the one answer that could rule it out
    link: str  # the funder's page that says so
    checked_on: datetime.date


KEYS = {field.name for field in fields(Lead)}


def _lead(content: object, number: int) -> Lead:
    if not isinstance(content, dict) or set(content) != KEYS:
        found = set(content) if isinstance(content, dict) else set()
        raise ValueError(f"lead {number} needs exactly these: {', '.join(sorted(KEYS))}. "
                         f"Missing: {sorted(KEYS - found)}. Not known: {sorted(found - KEYS)}")
    for key, value in content.items():
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f'lead {number}: "{key}" is empty. If you don\'t know it, the lead isn\'t checked yet')
    if not re.match(r"https?://[^/\s]+\.[^/\s]+(/\S*)?$", content["link"].strip()):
        raise ValueError(f'lead {number}: "link" must be the web address of the page you checked')
    checked_on = _date(content["checked_on"])
    if checked_on is None:
        raise ValueError(f'lead {number}: "checked_on" must be a date such as 2026-12-21')
    deadline = content["deadline"].strip()
    if re.fullmatch(r"\d{4}-\d\d-\d\d", deadline) and _date(deadline) is None:
        raise ValueError(f"lead {number}: {deadline} isn't a real date. Look at the page again")
    return Lead(**{**{key: value.strip() for key, value in content.items()}, "checked_on": checked_on,
                   "deadline": _date(deadline) or deadline})


def _date(text: str) -> Optional[datetime.date]:
    try:
        return datetime.date.fromisoformat(text.strip())
    except ValueError:
        return None


def _leads(content: Dict[str, object]) -> Tuple[Lead, ...]:
    listed = content.get("leads", [])
    if not isinstance(listed, list):
        raise ValueError('"leads" must be a list in square brackets')
    if len(listed) > MOST:
        raise ValueError(f"there are {len(listed)} leads; keep at most {MOST}, the ones worth starting with")
    leads = tuple(_lead(lead, number) for number, lead in enumerate(listed, start=1))
    names = [(lead.funder.casefold(), lead.program.casefold()) for lead in leads]
    for number, name in enumerate(names, start=1):
        if name in names[:number - 1]:
            raise ValueError(f"lead {number} repeats one above it: {leads[number - 1].program}")
    return leads


def load(path: Path) -> Tuple[Lead, ...]:
    """The leads chosen so far. None if nobody has written any down yet."""
    return settings.load(path, {"leads"}, _leads) if path.exists() else ()


def open_grants_row(lead: Lead) -> List[Cell]:
    """The lead as the weekly check would have written it, so the check knows it and doesn't add it twice."""
    row = {
        "Opportunity": lead.program, "Funder": lead.funder, "Amount": lead.amount,
        "Deadline": date_cell(lead.deadline) if isinstance(lead.deadline, datetime.date) else lead.deadline,
        "Who can apply": f"Check first: {lead.check_first}\nFirst step: {lead.first_step}",
        "Why it might fit": lead.why,
        "Link": lead.link, "Source": "Setup", "First seen": date_cell(lead.checked_on),
    }
    return [row[column] for column in WRITTEN_COLUMNS]
