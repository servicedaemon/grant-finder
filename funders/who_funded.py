"""Who gave money to a named organization?

Run from the project folder:  python3 -m funders.who_funded "common pantry"

Searches recipient names in the grants database (build it first with
funders.build). Any part of the name works; capitals don't matter.
"""
from __future__ import annotations

import sys

from funders import store


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    wanted = sys.argv[1].upper()
    found = sorted(
        ((funder, grant) for funder, grant in store.paid_grants(store.connect())
         if wanted in grant.recipient.upper()),
        key=lambda pair: pair[1].amount,
        reverse=True,
    )
    for funder, grant in found:
        print(f"${grant.amount:>10,}  {funder.name}  ->  {grant.recipient}  "
              f"({funder.tax_year}; {grant.purpose})")
    print(f"{len(found):,} grants found")


if __name__ == "__main__":
    main()
