"""Tell a grant paid to a person from a grant paid to an organization.

Scholarships, fellowships and prizes go to people. Their names don't belong in
a list for a nonprofit to look through, and a surname such as Park or Garden
would otherwise put them there.

A filing has one line for an organization's name and another for a person's,
and neither can be taken at its word. Seven in ten of the names that New York
foundations type on the person's line are organizations (December 2026), and a
few foundations type hundreds of students on the organization's line. Each
foundation tends to use a line the same way all through its list, so the whole
list shows what the line means for that foundation.
"""
from __future__ import annotations

import re
from typing import List, NamedTuple, Sequence

from organization import words

# Words that mark a name as an organization's. Words that are also surnames
# (Park, Hall, Temple, House, Camp, Banks) are left out on purpose. Many end in
# * because filings cut long names short ("EXAMPLE PROTECTIVE FOUNDAT"). A
# filing already in the database keeps the answer it got when it was read.
ORGANIZATION_WORDS = (
    "academy", "action", "adult", "aid", "alliance", "alumni", "america*", "and", "animal*", "archdiocese",
    "art", "arts", "assn", "assoc*", "at", "bais", "ballet", "beis", "bnei", "bnos", "boys", "campaign",
    "cancer", "cathedral", "catholic", "center*", "centre", "chabad", "chapter", "charit*", "cheder", "child*",
    "church*", "city", "clinic", "club", "coalition", "collective", "college*", "committ*", "communit*",
    "company", "conference", "cong", "congregat*", "conserva*", "corp*", "council", "county", "csd", "ctr",
    "departm*", "dept", "developm*", "diocese", "district", "education*", "endowment", "fdn", "federat*",
    "festival", "food", "for", "foundat*", "friends", "from", "fund", "funds", "girls", "group", "guild",
    "health*", "heritage", "historical", "hospice", "hospita*", "humane", "in", "inc", "incorporated",
    "initiative", "institut*", "internat*", "jewish", "kollel", "league", "librar*", "llc", "ltd", "medical",
    "memorial", "mesivta", "ministr*", "mission", "museu*", "music", "national", "network", "nyc", "of", "on",
    "opera", "orchest*", "organizat*", "our", "outreach", "pantry", "parish", "partners*", "preserv*",
    "productions", "program*", "project*", "public", "relief", "rescue", "research", "sanctuary", "scholarsh*",
    "school*", "science*", "scouts", "seminary", "service*", "shelter", "societ*", "studio*", "suny",
    "symphony", "synagogue", "team", "the", "theater", "theatr*", "to", "torah", "trust", "union", "united",
    "univ*", "usa", "vaad", "women*", "world", "yeshiva*", "ymca", "youth", "ywca",
    # Not a name at all, such as "See attached list".
    "attach*", "available", "information", "list", "misc*", "request", "schedule", "see", "various",
)
NOT_IN_A_PERSONS_NAME = re.compile(r"[\d&#/@]|'s\b", re.IGNORECASE)
# The status beside each recipient: "PC" is a public charity, "I" an individual.
CHARITY = re.compile(r"\b(pc|pf|pof|so|gov|eof)\b|exempt|public|charit|501|non-?\s?profit", re.IGNORECASE)
INDIVIDUAL = re.compile(r"\s*(i|ind|individuals?)\s*", re.IGNORECASE)
# In a list of people hardly any name reads as an organization's.
MOST_ORGANIZATIONS_IN_A_LIST_OF_PEOPLE = 0.2
# The organization's line is usually right, and a few small synagogues or
# galleries can look like a list of people, so it takes a long list to doubt it.
ENOUGH_NAMES_TO_DOUBT_THE_ORGANIZATIONS_LINE = 10


class Recipient(NamedTuple):
    name: str
    status: str  # what the filing says the recipient is, often blank
    on_persons_line: bool


def paid_to_people(recipients: Sequence[Recipient]) -> List[bool]:
    """For every grant in one filing, in order, whether it went to a person."""
    persons_line = [r for r in recipients if r.name and r.on_persons_line]
    organizations_line = [r for r in recipients if r.name and not r.on_persons_line]
    line_lists_people = {
        True: _is_a_list_of_people(persons_line),
        False: (len(organizations_line) >= ENOUGH_NAMES_TO_DOUBT_THE_ORGANIZATIONS_LINE
                and _is_a_list_of_people(organizations_line)),
    }
    return [bool(r.name) and not _reads_as_an_organization(r)
            and (line_lists_people[r.on_persons_line] or bool(INDIVIDUAL.fullmatch(r.status)))
            for r in recipients]


def _is_a_list_of_people(recipients: Sequence[Recipient]) -> bool:
    organizations = sum(_reads_as_an_organization(r) for r in recipients)
    return organizations <= MOST_ORGANIZATIONS_IN_A_LIST_OF_PEOPLE * len(recipients)


def _reads_as_an_organization(recipient: Recipient) -> bool:
    return bool(words.pattern(ORGANIZATION_WORDS).search(recipient.name)
                or NOT_IN_A_PERSONS_NAME.search(recipient.name) or CHARITY.search(recipient.status))
