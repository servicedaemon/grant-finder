"""What every list tab of an organization's Google Sheet has in common."""
from __future__ import annotations

from typing import Dict, List, Mapping, Sequence, Tuple

# The last columns of each list belong to the team. No software changes what is
# typed in them; a refresh of the funders list moves them, unchanged, with their funder.
STATUS, WHO, NEXT_STEP, NOTES = "Your status", "Who has it", "Next step", "Notes"
TEAM_COLUMNS = [STATUS, WHO, NEXT_STEP, NOTES]
TEAM_WIDTHS = {STATUS: 16, WHO: 14, NEXT_STEP: 32, NOTES: 40}

# The choices offered under "Your status", and what each one means. A blank
# cell means nobody has looked at the row yet. The "Start here" tab prints
# these meanings, so a choice cannot be added without being explained.
STATUS_MEANINGS = {
    "Looking into it": "someone is reading the funder's page",
    "Reached out": "you have written to or called the funder",
    "Applying": "you decided to apply and are writing it",
    "Applied": "it is sent",
    "Won": "the funder said yes",
    "Turned down": "the funder said no",
    "Not for us": "you checked and it does not fit",
}
STATUS_CHOICES = list(STATUS_MEANINGS)


def with_team_columns(header: Sequence[str], widths: Mapping[str, int]
                      ) -> Tuple[List[str], Dict[str, int], Dict[str, List[str]]]:
    """A list's header, column widths and dropdowns once the team's own columns follow it."""
    return [*header, *TEAM_COLUMNS], {**widths, **TEAM_WIDTHS}, {STATUS: STATUS_CHOICES}
