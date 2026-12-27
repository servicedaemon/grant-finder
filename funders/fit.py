"""The one judgment call: does this past grant look like one we could have won?

Everything else in this folder is plumbing. This rule decides which grants,
and so which funders, reach an organization's sheet. Each organization writes
its own in a small file, funder_rule.json:

    {
      "state": "NY",
      "cause_words": ["park", "parks", "garden*", "playground*"],
      "skip_phrases": ["park ave*", "park slope"],
      "skip_recipients": ["CENTRAL PARK CONSERVANCY", "ROSWELL PARK"],
      "cities": ["NEW YORK", "BROOKLYN", "BRONX"],
      "peer_names": ["FRIENDS OF DUANE PARK", "CARL SCHURZ PARK"],
      "yearly_income": 45000,
      "notes": "anything the team wants to remember about these choices"
    }

After changing it, run funders.report again. There is no need to rebuild the
database.
"""
from __future__ import annotations

import dataclasses
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Dict, Tuple

from funders.parse_990pf import Grant
from organization import settings, words

# A recipient's name is matched by any part of it, so a part this short would
# match almost anyone ("ART" is inside "PARTNERS").
SHORTEST_NAME = 4


@dataclass(frozen=True)
class Rule:
    # Only grants to recipients in this state count.
    state: str
    # A grant counts when its recipient's name or its stated purpose has one of
    # these as a whole word. End a word with * to also match longer words.
    cause_words: Tuple[str, ...]
    # Streets and neighborhoods that contain a cause word without meaning it
    # ("park avenue"). The phrase alone is set aside before looking for cause
    # words; the rest of the name or purpose can still match.
    skip_phrases: Tuple[str, ...] = ()
    # Organizations that are not like us however their grants are worded: a
    # famous institution, a hospital that shares the word. A recipient whose
    # name contains one of these never counts.
    skip_recipients: Tuple[str, ...] = ()
    # Only recipients based in these cities count, written as filings write
    # them ("NEW YORK", "BROOKLYN"). Empty means anywhere in the state.
    cities: Tuple[str, ...] = ()
    # Organizations the team considers peers. A grant to one always counts,
    # wherever in the state it is based. Any distinctive part of the name
    # works: "COMMON PANTRY" finds "NEW YORK COMMON PANTRY INC".
    peer_names: Tuple[str, ...] = ()
    # Roughly what the organization takes in each year, in dollars. It never
    # decides which grants count, only which funders to look into first: a
    # $75,000 grant is no guide for a group that runs on $45,000. 0 means not known.
    yearly_income: int = 0

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[A-Z]{2}", self.state):
            raise ValueError(f'"state" must be a two-letter code such as "NY", not {self.state!r}')
        if not self.cause_words and not self.peer_names:
            raise ValueError('The rule has nothing to look for: fill in "cause_words", "peer_names", or both')
        # True and False count as whole numbers in Python, and neither is an amount.
        if type(self.yearly_income) is not int or self.yearly_income < 0:
            raise ValueError('"yearly_income" must be a whole number of dollars with no quotes, commas or '
                             f"dollar sign, such as 45000, not {self.yearly_income!r}")
        for key in ("cause_words", "skip_phrases"):
            try:
                words.pattern(getattr(self, key))
            except ValueError as error:
                raise ValueError(f'"{key}": {error}') from error
        for key in ("skip_recipients", "peer_names"):
            for name in getattr(self, key):
                if len(name.strip()) < SHORTEST_NAME:
                    raise ValueError(f'"{key}": {name!r} is too short to pick out one organization; '
                                     f"use at least {SHORTEST_NAME} characters")

    def matches(self, grant: Grant) -> bool:
        if grant.state != self.state:
            return False
        recipient = grant.recipient.upper()
        if _names_one_of(recipient, self.skip_recipients):
            return False
        if _names_one_of(recipient, self.peer_names):
            return True
        if grant.to_person:  # after the peers: an organization the team named is never taken for a person
            return False
        if self.cities and grant.city.strip().upper() not in _capitals(self.cities):
            return False
        wanted = words.pattern(self.cause_words)
        return bool(wanted.search(self._without_skips(grant.recipient))
                    or wanted.search(self._without_skips(grant.purpose)))

    def too_big(self, usual_grant: float) -> bool:
        """A grant worth half of what the group takes in each year is rarely where it should begin."""
        return bool(self.yearly_income) and usual_grant >= self.yearly_income / 2

    def _without_skips(self, text: str) -> str:
        return words.pattern(self.skip_phrases).sub(" ", text)


@lru_cache(maxsize=None)
def _capitals(names: Tuple[str, ...]) -> Tuple[str, ...]:
    return tuple(name.strip().upper() for name in names)


def _names_one_of(recipient_in_capitals: str, names: Tuple[str, ...]) -> bool:
    return any(name in recipient_in_capitals for name in _capitals(names))


KEYS = {field.name for field in dataclasses.fields(Rule)}


def _rule(content: Dict[str, object]) -> Rule:
    lists = {key: settings.text_list(content, key) for key in KEYS - {"state", "yearly_income"}}
    return Rule(state=str(content.get("state", "")).strip().upper(),
                yearly_income=content.get("yearly_income", 0), **lists)


def load_rule(path: Path) -> Rule:
    return settings.load(path, KEYS, _rule)
