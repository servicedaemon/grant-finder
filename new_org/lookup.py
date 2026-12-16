"""Find an organization in the IRS list of tax-exempt organizations.

Run from the project folder:  python3 -m new_org.lookup NY "example park"

The first word is the state the organization is registered in; the second is
any part of its name. This is the quickest way to confirm an organization's
legal name, its EIN (its permanent IRS number), and roughly how big it is.
"""
from __future__ import annotations

import datetime
import sys
from typing import Dict

from funders.irs_sources import PRIVATE_FOUNDATION_CODES, organizations_named

# FILING_REQ_CD in the IRS master file.
FILES_POSTCARD = "02"
FILING = {
    "01": "files Form 990 or 990-EZ each year",
    FILES_POSTCARD: "files the 990-N postcard, so its yearly income is normally $50,000 or less",
    "03": "is covered by a group return",
    "06": "is a church and does not have to file",
    "00": "is not required to file a Form 990",
}


def describe(row: Dict[str, str]) -> str:
    """What the IRS lists for one organization, in plain words."""
    ein = row["EIN"].strip()
    kind = ("private foundation" if row["FOUNDATION"].strip() in PRIVATE_FOUNDATION_CODES
            else "public charity or other non-foundation")
    lines = [
        f"{row['NAME'].strip()}  ({row['CITY'].strip()}, {row['STATE'].strip()} {row['ZIP'].strip()[:5]})",
        f"  EIN {ein[:2]}-{ein[2:]}",
        f"  501(c)({int(row['SUBSECTION'])}), {kind} (IRS foundation code {row['FOUNDATION'].strip()})",
        f"  IRS ruling: {_month(row['RULING'])}",
        f"  It {FILING.get(row['FILING_REQ_CD'].strip(), 'has filing code ' + row['FILING_REQ_CD'].strip())}.",
    ]
    if row["FILING_REQ_CD"].strip() != FILES_POSTCARD:
        lines.append(f"  Latest return on file (period ending {_month(row['TAX_PERIOD'])}): "
                     f"revenue ${_whole(row['REVENUE_AMT']):,}, assets ${_whole(row['ASSET_AMT']):,}")
    if row["NTEE_CD"].strip():
        lines.append(f"  Activity code (NTEE): {row['NTEE_CD'].strip()}")
    return "\n".join(lines)


def _month(yyyymm: str) -> str:
    """ "201410" -> "October 2014". The IRS leaves it blank or zero when unknown."""
    yyyymm = yyyymm.strip()
    if len(yyyymm) != 6 or not yyyymm.isdigit() or yyyymm.endswith("00") or yyyymm.startswith("0000"):
        return "not listed"
    return datetime.date(int(yyyymm[:4]), int(yyyymm[4:]), 1).strftime("%B %Y")


def _whole(amount: str) -> int:
    return int(amount.strip() or 0)


def main() -> None:
    if len(sys.argv) != 3 or len(sys.argv[1]) != 2:
        sys.exit(__doc__)
    found = organizations_named(sys.argv[1], sys.argv[2])
    for row in found:
        print(describe(row))
        print()
    print(f"{len(found)} found in the IRS list for {sys.argv[1].upper()}")


if __name__ == "__main__":
    main()
