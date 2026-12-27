"""The local database: one row per filing tried, one row per grant read.

This is the only module that knows the table layout.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, List, Optional, Set, Tuple

from funders.irs_sources import IndexRow
from funders.parse_990pf import PAID, ApplyPolicy, Filing, Grant, list_accounts_for_total

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "grants.sqlite"

# What happened when we tried to read a filing.
OK = "ok"
MISSING = "missing"  # the public copy does not hold it (yet)
ERROR = "error"  # followed by ": <why>"

SCHEMA = """
CREATE TABLE IF NOT EXISTS filings (
    object_id TEXT PRIMARY KEY,
    ein TEXT NOT NULL,
    tax_period TEXT NOT NULL,
    status TEXT NOT NULL,
    funder TEXT, city TEXT, state TEXT, tax_year INTEGER,
    apply_kind TEXT, apply_how TEXT, apply_deadlines TEXT, apply_restrictions TEXT, apply_contact TEXT,
    declared_total_paid INTEGER,
    website TEXT  -- NULL in a filing read before websites were collected; '' when it names none
);
CREATE TABLE IF NOT EXISTS grants (
    object_id TEXT NOT NULL REFERENCES filings(object_id),
    recipient TEXT, city TEXT, state TEXT, amount INTEGER, purpose TEXT, kind TEXT,
    to_person INTEGER  -- 1 or 0; NULL in a grant read before people were told apart
);
-- A state is listed here once a build of all its foundations has finished.
CREATE TABLE IF NOT EXISTS states_built (state TEXT PRIMARY KEY, finished_on TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS grants_by_filing ON grants(object_id);
-- Lets NEWEST_READABLE look up one foundation's filings directly; without it
-- every lookup scans the whole table and the report takes minutes.
CREATE INDEX IF NOT EXISTS filings_by_foundation ON filings(ein, status, tax_period, object_id);
"""

# Each foundation's newest readable filing. "Newest" matches
# irs_sources.newness: later tax period, then higher object id.
NEWEST_READABLE = f"""
SELECT f.* FROM filings f
WHERE f.status = '{OK}' AND f.object_id = (
    SELECT f2.object_id FROM filings f2
    WHERE f2.ein = f.ein AND f2.status = '{OK}'
    ORDER BY f2.tax_period DESC, f2.object_id DESC LIMIT 1
)
"""


@dataclass(frozen=True)
class Funder:
    ein: str
    name: str
    city: str
    state: str
    tax_year: int
    apply: ApplyPolicy
    declared_total_paid: Optional[int]
    website: str


def error_status(error: Exception) -> str:
    return f"{ERROR}: {type(error).__name__}: {error}"


def connect(path: Path = DB_PATH) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    if "website" not in {column["name"] for column in conn.execute("PRAGMA table_info(filings)")}:
        conn.execute("ALTER TABLE filings ADD COLUMN website TEXT")
    if "to_person" not in {column["name"] for column in conn.execute("PRAGMA table_info(grants)")}:
        conn.execute("ALTER TABLE grants ADD COLUMN to_person INTEGER")
    return conn


def has_filings(conn: sqlite3.Connection) -> bool:
    return conn.execute("SELECT 1 FROM filings WHERE status = ? LIMIT 1", (OK,)).fetchone() is not None


def fully_read_object_ids(conn: sqlite3.Connection) -> Set[str]:
    """Filings a build can skip. Missing or failed ones get retried, and ones
    read before websites were collected, or before grants to people were told
    apart, are read once more."""
    return {row["object_id"] for row in conn.execute(
        """SELECT object_id FROM filings f WHERE status = ? AND website IS NOT NULL
           AND NOT EXISTS (SELECT 1 FROM grants g WHERE g.object_id = f.object_id AND g.to_person IS NULL)""",
        (OK,))}


def save_filing(conn: sqlite3.Connection, row: IndexRow, filing: Filing) -> None:
    policy = filing.apply
    conn.execute(
        """INSERT OR REPLACE INTO filings
           (object_id, ein, tax_period, status, funder, city, state, tax_year,
            apply_kind, apply_how, apply_deadlines, apply_restrictions, apply_contact,
            declared_total_paid, website)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (row.object_id, row.ein, row.tax_period, OK, filing.funder, filing.city, filing.state,
         filing.tax_year, policy.kind, policy.how, policy.deadlines, policy.restrictions,
         policy.contact, filing.declared_total_paid, filing.website),
    )
    conn.execute("DELETE FROM grants WHERE object_id = ?", (row.object_id,))
    conn.executemany(
        "INSERT INTO grants (object_id, recipient, city, state, amount, purpose, kind, to_person)"
        " VALUES (?,?,?,?,?,?,?,?)",
        [(row.object_id, g.recipient, g.city, g.state, g.amount, g.purpose, g.kind, int(g.to_person))
         for g in filing.grants],
    )


def save_unreadable(conn: sqlite3.Connection, row: IndexRow, status: str) -> None:
    """Note a filing that could not be read. One read successfully before stays as it was."""
    if conn.execute("SELECT 1 FROM filings WHERE object_id = ? AND status = ?", (row.object_id, OK)).fetchone():
        return
    conn.execute(
        "INSERT OR REPLACE INTO filings (object_id, ein, tax_period, status) VALUES (?,?,?,?)",
        (row.object_id, row.ein, row.tax_period, status),
    )


def _funder(row: sqlite3.Row) -> Funder:
    policy = ApplyPolicy(row["apply_kind"], row["apply_how"], row["apply_deadlines"],
                         row["apply_restrictions"], row["apply_contact"])
    return Funder(row["ein"], row["funder"], row["city"], row["state"], row["tax_year"],
                  policy, row["declared_total_paid"], row["website"] or "")


def funders(conn: sqlite3.Connection) -> Iterator[Tuple[Funder, int]]:
    """Each foundation with a readable filing, and the total of the grants that filing lists."""
    query = f"""
        SELECT f.*, COALESCE((SELECT SUM(g.amount) FROM grants g
                              WHERE g.object_id = f.object_id AND g.kind = ?), 0) AS listed_total
        FROM ({NEWEST_READABLE}) f
    """
    for row in conn.execute(query, (PAID,)):
        yield _funder(row), row["listed_total"]


def paid_grants(conn: sqlite3.Connection) -> Iterator[Tuple[Funder, Grant]]:
    """Every grant paid, from each foundation's newest readable filing, with who paid it."""
    query = f"""
        SELECT f.*, g.recipient, g.city AS grant_city, g.state AS grant_state,
               g.amount, g.purpose, g.kind, g.to_person
        FROM ({NEWEST_READABLE}) f JOIN grants g ON g.object_id = f.object_id
        WHERE g.kind = ?
    """
    for row in conn.execute(query, (PAID,)):
        yield _funder(row), Grant(row["recipient"], row["grant_city"], row["grant_state"],
                                  row["amount"], row["purpose"], row["kind"], bool(row["to_person"]))


def mark_state_built(conn: sqlite3.Connection, state: str, today: str) -> None:
    conn.execute("INSERT OR REPLACE INTO states_built (state, finished_on) VALUES (?, ?)", (state, today))


def mark_state_unfinished(conn: sqlite3.Connection, state: str) -> None:
    conn.execute("DELETE FROM states_built WHERE state = ?", (state,))


def built_states(conn: sqlite3.Connection) -> List[str]:
    """The states whose foundations the database holds, in alphabetical order."""
    return [row["state"] for row in conn.execute("SELECT state FROM states_built ORDER BY state")]


def coverage(conn: sqlite3.Connection) -> List[str]:
    """Plain-language lines on what the database does and does not hold."""
    readable = list(funders(conn))
    short = sum(1 for funder, listed in readable
                if not list_accounts_for_total(listed, funder.declared_total_paid))
    unreadable = conn.execute(
        "SELECT COUNT(DISTINCT ein) FROM filings WHERE ein NOT IN (SELECT ein FROM filings WHERE status = ?)",
        (OK,),
    ).fetchone()[0]
    missing = conn.execute("SELECT COUNT(*) FROM filings WHERE status = ?", (MISSING,)).fetchone()[0]
    failed = conn.execute("SELECT COUNT(*) FROM filings WHERE status LIKE ?", (ERROR + "%",)).fetchone()[0]
    built = built_states(conn)
    return [
        f"{len(readable):,} foundations have a readable filing",
        f"{unreadable:,} foundations have none we could read",
        f"{short:,} readable filings list fewer grants than the foundation says it paid",
        f"{missing:,} filings are not in the public copy yet; {failed:,} could not be parsed",
        ("States built: " + ", ".join(built) if built
         else "No state has been built yet: run python3 -m funders.build --state XX"),
    ]
