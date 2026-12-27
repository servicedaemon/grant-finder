"""Write the weekly check's instructions for one organization.

Run from the project folder, once the organization's Google Sheet exists:

    python3 -m new_org.weekly_prompt orgs/example-park \\
        --name "Example Park Friends" \\
        --description "a volunteer group that cares for a city park in New York City" \\
        --sheet-id 1AbC...xyz

Writes orgs/example-park/weekly_run_prompt.md. The sheet id is the long run of
letters and digits between /d/ and /edit in the Sheet's web address.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import List, Optional

from organization import folder

TEMPLATE = Path(__file__).resolve().parent / "templates" / "weekly_run_prompt.md"
PROMPT_FILE = "weekly_run_prompt.md"

# The name and description land inside instructions a later Claude will
# follow. Keeping them to plain words on one line leaves no room for a heading,
# a code block or a second paragraph of "new rules".
PUNCTUATION = " -'&,.()/:"

# The ways to start Python that setup tries, in order. Windows often lacks the first.
PYTHONS = ("python3", "python", "py -3")


def _plain_line(label: str, text: str, limit: int) -> str:
    text = text.strip()
    if not text or len(text) > limit or not all(ch.isalnum() or ch in PUNCTUATION for ch in text):
        raise ValueError(f"The {label} must be one line of plain words, at most {limit} characters: "
                         f"letters, digits and - ' & , . ( ) / :")
    return text


def render(name: str, description: str, org: Path, project: Path, sheet_id: str,
           python: str = PYTHONS[0]) -> str:
    """The instructions with this organization's details filled in.

    `org` is the organization's folder as written from the project folder,
    such as orgs/example-park.
    """
    name = _plain_line("name", name, 100)
    description = _plain_line("description", description, 200).rstrip(".")
    if org.is_absolute() or ".." in org.parts or not re.fullmatch(r"[A-Za-z0-9_./-]+", org.as_posix()):
        raise ValueError(f"The organization's folder must be a plain path inside the project, "
                         f"such as orgs/example-park, not {str(org)!r}")
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,}", sheet_id):
        raise ValueError("The sheet id is only the part of the Sheet's address between /d/ and /edit")
    if not (re.search(r"[a-z]", sheet_id) and re.search(r"[0-9]", sheet_id)):
        # Real ids mix lowercase letters and digits; a stand-in such as
        # SHEET-NOT-CREATED-YET would send every weekly run to a Sheet that isn't there.
        raise ValueError("That is not a real Sheet id. If there is no Sheet yet, "
                         "write the weekly instructions once there is one")
    if python not in PYTHONS:
        raise ValueError(f"Python is started with one of: {', '.join(PYTHONS)}")
    files = folder.in_folder(project / org)
    filled = TEMPLATE.read_text(encoding="utf-8")
    for blank, value in {
        "{{ORG_NAME}}": name,
        "{{ORG_DESCRIPTION}}": description,
        "{{PROJECT}}": str(project),
        "{{ORG}}": org.as_posix(),
        "{{PROFILE}}": str(files.profile),
        "{{WATCHLIST}}": str(files.watchlist),
        "{{SHEET_ID}}": sheet_id,
        "{{PYTHON}}": python,
    }.items():
        filled = filled.replace(blank, value)
    return filled


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("org", help="the organization's folder, such as orgs/example-park")
    parser.add_argument("--name", required=True, help="the organization's everyday name")
    parser.add_argument("--description", required=True,
                        help='a few words after the name, such as "a volunteer group that cares for a city park"')
    parser.add_argument("--sheet-id", required=True, help="the id of its Google Sheet")
    parser.add_argument("--python", choices=PYTHONS, default=PYTHONS[0],
                        help="how this computer starts Python (default: python3)")
    args = parser.parse_args(argv)

    target = Path(args.org).resolve()
    if not target.is_dir():
        sys.exit(f"There is no folder {args.org}. Create it with: python3 -m new_org.scaffold {args.org}")
    try:
        inside_project = target.relative_to(folder.ROOT)
        text = render(args.name, args.description, inside_project, folder.ROOT, args.sheet_id,
                      args.python)
    except ValueError as error:
        sys.exit(str(error))
    destination = target / PROMPT_FILE
    destination.write_text(text, encoding="utf-8")
    print(f"wrote {destination}")


if __name__ == "__main__":
    main()
