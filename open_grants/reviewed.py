"""The weekly run's memory: which opportunities it has already judged.

Without this, every run would re-read and re-judge the same grants, and might
judge them differently from week to week. Each opportunity is remembered by
its link, with whether it was listed in the team's sheet or skipped.

Run from the project folder, naming the organization's folder first:
    python3 -m open_grants.reviewed --org orgs/example-park list
    python3 -m open_grants.reviewed --org orgs/example-park add listed  https://example.org/grant-a
    python3 -m open_grants.reviewed --org orgs/example-park add skipped https://example.org/grant-b https://example.org/grant-c
"""
from __future__ import annotations

import argparse
import datetime
import json
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set

from organization import folder

LISTED = "listed"  # added to the team's sheet
SKIPPED = "skipped"  # judged not a fit
VERDICTS = (LISTED, SKIPPED)


def load(path: Path) -> Dict[str, Dict[str, str]]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def links(path: Path) -> Set[str]:
    return set(load(path))


def add(verdict: str, new_links: Iterable[str], today: str, path: Path) -> None:
    if verdict not in VERDICTS:
        raise ValueError(f"verdict must be one of {VERDICTS}, not {verdict!r}")
    store = load(path)
    for link in new_links:
        store[link] = {"verdict": verdict, "on": today}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(store, indent=1, sort_keys=True), encoding="utf-8")


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    folder.add_org_argument(parser)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="print every remembered link with its verdict")
    adder = commands.add_parser("add", help="remember links as listed or skipped")
    adder.add_argument("verdict", choices=VERDICTS)
    adder.add_argument("links", nargs="+")
    args = parser.parse_args(argv)
    path = folder.chosen(args.org).reviewed

    if args.command == "add":
        add(args.verdict, args.links, datetime.date.today().isoformat(), path)
        print(f"remembered {len(args.links)} as {args.verdict}")
    else:
        for link, entry in sorted(load(path).items()):
            print(f"{entry['verdict']:8} {entry['on']}  {link}")


if __name__ == "__main__":
    main()
