"""Start a folder for a new organization.

Run from the project folder:  python3 -m new_org.scaffold orgs/example-park

Creates the folder with four starting files to fill in. It never writes over
a folder that already has files in it.
"""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path
from typing import Dict, List

from organization import folder

TEMPLATES = Path(__file__).resolve().parent / "templates"


def _starting_files(target: Path) -> Dict[Path, Path]:
    """Each template, and where its copy goes."""
    org = folder.in_folder(target)
    return {
        TEMPLATES / "profile.md": org.profile,
        TEMPLATES / "watchlist.md": org.watchlist,
        TEMPLATES / "funder_rule.json": org.funder_rule,
        TEMPLATES / "federal_search.json": org.federal_search,
    }


def create(target: Path) -> List[Path]:
    folder.must_be_private(target)
    # The name ends up inside commands, so it is kept to characters that need no quoting.
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", target.name):
        raise ValueError(f"Name the folder in lowercase letters, digits and hyphens, such as "
                         f"example-park, not {target.name!r}")
    if target.exists() and any(target.iterdir()):
        raise FileExistsError(f"{target} already has files in it; nothing was changed")
    target.mkdir(parents=True, exist_ok=True)
    created = []
    for template, destination in _starting_files(target).items():
        shutil.copyfile(template, destination)
        created.append(destination)
    return created


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    try:
        created = create(Path(sys.argv[1]))
    except (ValueError, FileExistsError) as error:
        sys.exit(str(error))
    for path in created:
        print(f"created {path}")


if __name__ == "__main__":
    main()
