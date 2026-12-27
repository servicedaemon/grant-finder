"""Read one IRS Form 990-PF e-filing (XML) into plain Python data.

A 990-PF is the yearly return a private foundation files. Its supplementary
section lists every grant paid that year and says how, or whether, the
foundation takes applications. This is the only module that knows the XML
layout; everything downstream works with the dataclasses below.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import List, Optional

from funders.people import Recipient, paid_to_people

NS = "{http://www.irs.gov/efile}"
BOM = b"\xef\xbb\xbf"

# The two lists of grants in a filing.
PAID = "paid"  # paid during the tax year
FUTURE = "future"  # approved, not yet paid
GRANT_GROUPS = (
    ("GrantOrContributionPdDurYrGrp", PAID),
    ("GrantOrContriApprvForFutGrp", FUTURE),
)

# How a foundation says it takes requests.
APPLY_OPEN = "open"
APPLY_INVITE_ONLY = "preselected_only"
APPLY_NOT_STATED = "not_stated"
APPLY_KINDS = (APPLY_OPEN, APPLY_INVITE_ONLY, APPLY_NOT_STATED)

# The website line is free text: "N/A", "WWW.EXAMPLE.ORG", "HTTPS: EXAMPLE.ORG".
# An address is a name with a dot and a real ending; the part after it is kept
# as typed, because a page's address can depend on capitals.
WEB_ADDRESS = re.compile(r"(?<![\w@.-])((?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,})(/[^\s,;]*)?(?![\w@])", re.IGNORECASE)
# Some foundations name a site that lists every charity instead of their own.
DIRECTORIES = ("guidestar.org", "guidestar.com", "candid.org", "irs.gov", "propublica.org", "charitiesnys.com")


class NotA990PF(ValueError):
    """The XML is some other kind of return (990, 990-EZ, 990-T...)."""


class MalformedFiling(ValueError):
    """A number in the filing is not a number, so its figures can't be trusted."""


class UnsafeXML(ValueError):
    """The XML declares a DOCTYPE or entities, which real filings never do.

    Python's built-in XML parser can be made to eat all memory by a file that
    defines entities in terms of each other. Filings come from the internet,
    so anything able to define an entity is refused before it reaches the parser.
    """


@dataclass(frozen=True)
class Grant:
    recipient: str
    city: str
    state: str  # US state code; empty for recipients abroad
    amount: int  # whole dollars
    purpose: str
    kind: str  # PAID or FUTURE
    to_person: bool = False  # a scholarship, fellowship or prize, not a grant to an organization


@dataclass(frozen=True)
class ApplyPolicy:
    """How the foundation says it takes requests. Details exist only when it is open."""

    kind: str
    how: str = ""
    deadlines: str = ""
    restrictions: str = ""
    contact: str = ""

    def __post_init__(self) -> None:
        if self.kind not in APPLY_KINDS:
            raise ValueError(f"unknown apply kind: {self.kind!r}")
        has_details = bool(self.how or self.deadlines or self.restrictions or self.contact)
        if has_details and self.kind != APPLY_OPEN:
            raise ValueError("application details only apply to a foundation that takes applications")


@dataclass(frozen=True)
class Filing:
    ein: str
    funder: str
    city: str
    state: str
    tax_year: int
    apply: ApplyPolicy
    grants: List[Grant]
    declared_total_paid: Optional[int]  # the foundation's own total, when it gives one
    website: str  # a link to the foundation's own site; empty when it names none

    @property
    def listed_total_paid(self) -> int:
        return sum(grant.amount for grant in self.grants if grant.kind == PAID)


def list_accounts_for_total(listed_total: int, declared_total: Optional[int]) -> bool:
    """False when a foundation says it paid out more than its grant list shows.

    That happens when the grants are in an attachment we can't read, so the
    foundation's giving is bigger than what we see.
    """
    return declared_total is None or listed_total >= declared_total


def parse_filing(xml_bytes: bytes) -> Filing:
    if xml_bytes.startswith(BOM):
        xml_bytes = xml_bytes[len(BOM):]
    if b"<!DOCTYPE" in xml_bytes or b"<!ENTITY" in xml_bytes:
        raise UnsafeXML("filing declares a DOCTYPE or entities")
    root = ET.fromstring(xml_bytes)
    header = root.find(NS + "ReturnHeader")
    form = root.find(NS + "ReturnData/" + NS + "IRS990PF")
    if header is None or form is None:
        raise NotA990PF("no IRS990PF section in this return")

    filer = header.find(NS + "Filer")
    supplementary = form.find(NS + "SupplementaryInformationGrp")
    return Filing(
        ein=_text(filer, "EIN"),
        funder=_business_name(filer, "BusinessName"),
        city=_text(filer, "USAddress/CityNm"),
        state=_text(filer, "USAddress/StateAbbreviationCd"),
        tax_year=_whole_number(_text(header, "TaxYr") or _text(header, "TaxPeriodEndDt")[:4], "tax year"),
        apply=_apply_policy(supplementary),
        grants=_grants(supplementary),
        declared_total_paid=_declared_total_paid(form, supplementary),
        website=website_address(_text(form, "StatementsRegardingActyGrp/WebsiteAddressTxt")),
    )


def website_address(typed: str) -> str:
    """The link a foundation's website line points to, or "" when it names no site of its own."""
    found = WEB_ADDRESS.search(typed)
    if not found:
        return ""
    host, page = found.group(1).lower(), (found.group(2) or "").rstrip("/.")
    if any(host == site or host.endswith("." + site) for site in DIRECTORIES):
        return ""
    return f"https://{host}{page}"


def _declared_total_paid(form: ET.Element, supplementary: Optional[ET.Element]) -> Optional[int]:
    """The total beside the grant list, or failing that the Part I line for grants paid."""
    declared = (_text(supplementary, "TotalGrantOrContriPdDurYrAmt")
                or _text(form, "AnalysisOfRevenueAndExpenses/ContriPaidDsbrsChrtblAmt"))
    return _whole_number(declared, "total grants paid") if declared else None


def _grants(supplementary: Optional[ET.Element]) -> List[Grant]:
    if supplementary is None:
        return []
    listed = [(kind, node) for tag, kind in GRANT_GROUPS for node in supplementary.findall(NS + tag)]
    recipients = [_recipient(node) for _, node in listed]
    return [
        Grant(
            recipient=recipient.name,
            city=_text(node, "RecipientUSAddress/CityNm") or _text(node, "RecipientForeignAddress/CityNm"),
            state=_text(node, "RecipientUSAddress/StateAbbreviationCd"),
            # A grant with no amount counts as $0; list_accounts_for_total then
            # shows the list falling short of the foundation's own total.
            amount=_whole_number(_text(node, "Amt") or "0", "grant amount"),
            purpose=_text(node, "GrantOrContributionPurposeTxt"),
            kind=kind,
            to_person=to_person,
        )
        for (kind, node), recipient, to_person in zip(listed, recipients, paid_to_people(recipients))
    ]


def _recipient(node: ET.Element) -> Recipient:
    organization = _business_name(node, "RecipientBusinessName")
    return Recipient(name=organization or _text(node, "RecipientPersonNm"),
                     status=_text(node, "RecipientFoundationStatusTxt"),
                     on_persons_line=not organization)


def _apply_policy(supplementary: Optional[ET.Element]) -> ApplyPolicy:
    if supplementary is None:
        return ApplyPolicy(APPLY_NOT_STATED)
    if _text(supplementary, "OnlyContriToPreselectedInd"):
        return ApplyPolicy(APPLY_INVITE_ONLY)
    info = supplementary.find(NS + "ApplicationSubmissionInfoGrp")
    if info is None:
        return ApplyPolicy(APPLY_NOT_STATED)
    contact_parts = (
        _business_name(info, "RecipientBusinessName") or _text(info, "RecipientPersonNm"),
        _text(info, "RecipientUSAddress/AddressLine1Txt"),
        _text(info, "RecipientUSAddress/CityNm"),
        _text(info, "RecipientUSAddress/StateAbbreviationCd"),
        _text(info, "RecipientUSAddress/ZIPCd"),
        _text(info, "RecipientPhoneNum"),
        _text(info, "RecipientEmailAddressTxt"),
    )
    return ApplyPolicy(
        kind=APPLY_OPEN,
        how=_text(info, "FormAndInfoAndMaterialsTxt"),
        deadlines=_text(info, "SubmissionDeadlinesTxt"),
        restrictions=_text(info, "RestrictionsOnAwardsTxt"),
        contact=", ".join(part for part in contact_parts if part),
    )


def _text(node: Optional[ET.Element], path: str) -> str:
    """Text at a slash-separated path under node, with whitespace tidied; "" if absent."""
    if node is None:
        return ""
    found = node.findtext("/".join(NS + part for part in path.split("/")))
    return " ".join(found.split()) if found else ""


def _business_name(node: Optional[ET.Element], tag: str) -> str:
    lines = (_text(node, tag + "/BusinessNameLine1Txt"), _text(node, tag + "/BusinessNameLine2Txt"))
    return " ".join(line for line in lines if line)


def _whole_number(text: str, what: str) -> int:
    try:
        return int(float(text))
    except (ValueError, OverflowError):
        raise MalformedFiling(f"{what} is not a number: {text!r}") from None
