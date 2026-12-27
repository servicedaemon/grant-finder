"""Tests for reading a 990-PF filing.

The sample below is made up, but its layout copies a real 2024 filing
(tags, nesting, and the accountant's name appearing before the foundation's).

Run from the project folder:  python3 -m unittest discover -s funders -t .
"""
import unittest

from funders.parse_990pf import (APPLY_NOT_STATED, ApplyPolicy, MalformedFiling, NotA990PF,
                                 UnsafeXML, list_accounts_for_total, parse_filing, website_address)

SAMPLE = b"""\xef\xbb\xbf<?xml version="1.0" encoding="utf-8"?>
<Return xmlns="http://www.irs.gov/efile" returnVersion="2024v5.0">
  <ReturnHeader>
    <TaxPeriodEndDt>2024-12-31</TaxPeriodEndDt>
    <PreparerFirmGrp>
      <PreparerFirmName><BusinessNameLine1Txt>SOME ACCOUNTANTS LLP</BusinessNameLine1Txt></PreparerFirmName>
    </PreparerFirmGrp>
    <ReturnTypeCd>990PF</ReturnTypeCd>
    <Filer>
      <EIN>123456789</EIN>
      <BusinessName>
        <BusinessNameLine1Txt>THE EXAMPLE FOUNDATION</BusinessNameLine1Txt>
        <BusinessNameLine2Txt>CO A TRUSTEE</BusinessNameLine2Txt>
      </BusinessName>
      <USAddress>
        <AddressLine1Txt>1 MAIN ST</AddressLine1Txt>
        <CityNm>NEW YORK</CityNm>
        <StateAbbreviationCd>NY</StateAbbreviationCd>
        <ZIPCd>10001</ZIPCd>
      </USAddress>
    </Filer>
    <TaxYr>2024</TaxYr>
  </ReturnHeader>
  <ReturnData>
    <IRS990PF>
      <StatementsRegardingActyGrp>
        <WebsiteAddressTxt>WWW.EXAMPLEFOUNDATION.ORG</WebsiteAddressTxt>
      </StatementsRegardingActyGrp>
      <SupplementaryInformationGrp>
        <ApplicationSubmissionInfoGrp>
          <RecipientPersonNm>JANE DOE EXECUTIVE DIRECTOR</RecipientPersonNm>
          <RecipientUSAddress>
            <AddressLine1Txt>1 MAIN ST</AddressLine1Txt>
            <CityNm>NEW YORK</CityNm>
            <StateAbbreviationCd>NY</StateAbbreviationCd>
            <ZIPCd>10001</ZIPCd>
          </RecipientUSAddress>
          <RecipientPhoneNum>2125550100</RecipientPhoneNum>
          <FormAndInfoAndMaterialsTxt>LETTER OF INQUIRY</FormAndInfoAndMaterialsTxt>
          <SubmissionDeadlinesTxt>THERE ARE NO
            SUBMISSION DEADLINES.</SubmissionDeadlinesTxt>
          <RestrictionsOnAwardsTxt>NEW YORK CITY ONLY</RestrictionsOnAwardsTxt>
        </ApplicationSubmissionInfoGrp>
        <GrantOrContributionPdDurYrGrp>
          <RecipientBusinessName><BusinessNameLine1Txt>NEIGHBORHOOD SOUP KITCHEN</BusinessNameLine1Txt></RecipientBusinessName>
          <RecipientUSAddress>
            <AddressLine1Txt>2 SIDE ST</AddressLine1Txt>
            <CityNm>NEW YORK</CityNm>
            <StateAbbreviationCd>NY</StateAbbreviationCd>
            <ZIPCd>10009</ZIPCd>
          </RecipientUSAddress>
          <RecipientFoundationStatusTxt>PC</RecipientFoundationStatusTxt>
          <GrantOrContributionPurposeTxt>GENERAL OPERATING SUPPORT</GrantOrContributionPurposeTxt>
          <Amt>25000</Amt>
        </GrantOrContributionPdDurYrGrp>
        <GrantOrContributionPdDurYrGrp>
          <RecipientPersonNm>A SCHOLARSHIP STUDENT</RecipientPersonNm>
          <RecipientForeignAddress>
            <AddressLine1Txt>3 HIGH ST</AddressLine1Txt>
            <CityNm>TORONTO</CityNm>
            <CountryCd>CA</CountryCd>
          </RecipientForeignAddress>
          <GrantOrContributionPurposeTxt>SCHOLARSHIP</GrantOrContributionPurposeTxt>
          <Amt>5000</Amt>
        </GrantOrContributionPdDurYrGrp>
        <TotalGrantOrContriPdDurYrAmt>30000</TotalGrantOrContriPdDurYrAmt>
        <GrantOrContriApprvForFutGrp>
          <RecipientBusinessName><BusinessNameLine1Txt>COMMUNITY PANTRY INC</BusinessNameLine1Txt></RecipientBusinessName>
          <RecipientUSAddress>
            <CityNm>BROOKLYN</CityNm>
            <StateAbbreviationCd>NY</StateAbbreviationCd>
          </RecipientUSAddress>
          <GrantOrContributionPurposeTxt>FOOD PROGRAM</GrantOrContributionPurposeTxt>
          <Amt>10000</Amt>
        </GrantOrContriApprvForFutGrp>
      </SupplementaryInformationGrp>
    </IRS990PF>
  </ReturnData>
</Return>
"""


class ParseFilingTest(unittest.TestCase):
    def setUp(self):
        self.filing = parse_filing(SAMPLE)

    def test_funder_is_the_foundation_not_its_accountant(self):
        self.assertEqual(self.filing.funder, "THE EXAMPLE FOUNDATION CO A TRUSTEE")
        self.assertEqual(self.filing.ein, "123456789")
        self.assertEqual((self.filing.city, self.filing.state), ("NEW YORK", "NY"))
        self.assertEqual(self.filing.tax_year, 2024)

    def test_reads_every_grant_with_amounts_as_whole_dollars(self):
        paid = [g for g in self.filing.grants if g.kind == "paid"]
        self.assertEqual(len(paid), 2)
        kitchen = paid[0]
        self.assertEqual(kitchen.recipient, "NEIGHBORHOOD SOUP KITCHEN")
        self.assertEqual((kitchen.city, kitchen.state), ("NEW YORK", "NY"))
        self.assertEqual(kitchen.amount, 25000)
        self.assertEqual(kitchen.purpose, "GENERAL OPERATING SUPPORT")

    def test_grants_to_people_and_foreign_addresses_still_parse(self):
        student = self.filing.grants[1]
        self.assertEqual(student.recipient, "A SCHOLARSHIP STUDENT")
        self.assertEqual(student.city, "TORONTO")
        # A country code is not a US state: "CA" here is Canada, not California.
        self.assertEqual(student.state, "")

    def test_a_grant_to_a_person_is_marked_and_one_to_an_organization_is_not(self):
        named = parse_filing(SAMPLE.replace(b"A SCHOLARSHIP STUDENT", b"PARK JANE"))
        self.assertEqual([(g.recipient, g.to_person) for g in named.grants],
                         [("NEIGHBORHOOD SOUP KITCHEN", False), ("PARK JANE", True), ("COMMUNITY PANTRY INC", False)])

    def test_grants_approved_for_later_are_kept_apart_from_grants_paid(self):
        future = [g for g in self.filing.grants if g.kind == "future"]
        self.assertEqual([g.recipient for g in future], ["COMMUNITY PANTRY INC"])
        self.assertEqual(sum(g.amount for g in self.filing.grants if g.kind == "paid"), 30000)
        self.assertEqual(self.filing.declared_total_paid, 30000)

    def test_application_details_are_read_when_the_foundation_takes_requests(self):
        policy = self.filing.apply
        self.assertEqual(policy.kind, "open")
        self.assertEqual(policy.how, "LETTER OF INQUIRY")
        self.assertEqual(policy.deadlines, "THERE ARE NO SUBMISSION DEADLINES.")
        self.assertEqual(policy.restrictions, "NEW YORK CITY ONLY")
        self.assertIn("JANE DOE", policy.contact)
        self.assertIn("2125550100", policy.contact)

    def test_preselected_only_box_means_invite_only(self):
        ticked = SAMPLE.replace(
            b"<ApplicationSubmissionInfoGrp>",
            b"<OnlyContriToPreselectedInd>X</OnlyContriToPreselectedInd><ApplicationSubmissionInfoGrp>",
        )
        self.assertEqual(parse_filing(ticked).apply.kind, "preselected_only")

    def test_filing_that_says_nothing_about_applications(self):
        start = SAMPLE.index(b"<ApplicationSubmissionInfoGrp>")
        end = SAMPLE.index(b"</ApplicationSubmissionInfoGrp>") + len(b"</ApplicationSubmissionInfoGrp>")
        silent = SAMPLE[:start] + SAMPLE[end:]
        self.assertEqual(parse_filing(silent).apply.kind, "not_stated")

    def test_other_kinds_of_return_are_refused(self):
        other = SAMPLE.replace(b"IRS990PF", b"IRS990EZ")
        with self.assertRaises(NotA990PF):
            parse_filing(other)

    def test_an_amount_that_is_not_a_number_fails_loudly(self):
        garbled = SAMPLE.replace(b"<Amt>25000</Amt>", b"<Amt>SEE ATTACHED</Amt>")
        with self.assertRaises(MalformedFiling):
            parse_filing(garbled)

    def test_total_falls_back_to_part_one_when_the_grant_list_has_no_total(self):
        # Some foundations report giving on page one and attach the list
        # where we can't read it. The page-one figure shows the list is short.
        start = SAMPLE.index(b"<SupplementaryInformationGrp>")
        end = SAMPLE.index(b"</SupplementaryInformationGrp>") + len(b"</SupplementaryInformationGrp>")
        part_one = (b"<AnalysisOfRevenueAndExpenses><ContriPaidDsbrsChrtblAmt>6750"
                    b"</ContriPaidDsbrsChrtblAmt></AnalysisOfRevenueAndExpenses>")
        filing = parse_filing(SAMPLE[:start] + part_one + SAMPLE[end:])
        self.assertEqual(filing.grants, [])
        self.assertEqual(filing.declared_total_paid, 6750)
        self.assertFalse(list_accounts_for_total(filing.listed_total_paid, filing.declared_total_paid))

    def test_application_details_cannot_be_attached_to_a_closed_door(self):
        with self.assertRaises(ValueError):
            ApplyPolicy(APPLY_NOT_STATED, how="LETTER OF INQUIRY")

    def test_xml_that_declares_entities_is_refused_before_parsing(self):
        # Real filings never carry a DOCTYPE. One that does could be an
        # entity-expansion attack on the parser, so it is not parsed at all.
        hostile = SAMPLE.replace(
            b"<Return ",
            b'<!DOCTYPE Return [<!ENTITY a "aaaaaaaaaa">]><Return ',
        )
        with self.assertRaises(UnsafeXML):
            parse_filing(hostile)


class WebsiteTest(unittest.TestCase):
    """The website line is free text. Every example here is the shape of a real entry."""

    def test_the_filing_carries_the_foundations_own_website(self):
        self.assertEqual(parse_filing(SAMPLE).website, "https://www.examplefoundation.org")

    def test_a_filing_without_the_line_has_no_website(self):
        without = SAMPLE.replace(b"<WebsiteAddressTxt>WWW.EXAMPLEFOUNDATION.ORG</WebsiteAddressTxt>", b"")
        self.assertEqual(parse_filing(without).website, "")

    def test_addresses_are_tidied_into_links_that_open(self):
        for typed, link in (("EPNY.NET", "https://epny.net"),
                            ("HTTPS://KINNECT.ORG/", "https://kinnect.org"),
                            ("HTTPS://WWW.EAGLE.ORG/CONTACT", "https://www.eagle.org/CONTACT"),
                            ("HTTPS: WINROW.WORDPRESS.COM", "https://winrow.wordpress.com"),
                            ("SEE WWW.EXAMPLE.ORG.", "https://www.example.org")):
            self.assertEqual(website_address(typed), link)

    def test_words_that_are_not_an_address_are_left_out(self):
        for typed in ("", "N/A", "NA", "NONE", "NOT APPLICABLE", "INFO@EXAMPLE.ORG", "N.A."):
            self.assertEqual(website_address(typed), "", typed)

    def test_a_site_that_lists_every_charity_is_not_the_foundations_own(self):
        for typed in ("GUIDESTAR.ORG", "WWW.GUIDESTAR.ORG", "IRS.GOV CHARITIES SEARCH", "WWW.CANDID.ORG", "WWW.CHARITIESNYS.COM"):
            self.assertEqual(website_address(typed), "", typed)


if __name__ == "__main__":
    unittest.main()
