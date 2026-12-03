"""Dated obligations shared by the voice compliance checks.

Each entry is a project summary of a primary source, marked with the date this
register was reviewed. These dates drive applicability checks. They are not a
legal opinion, and they do not copy regulatory text.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Optional

__all__ = [
    "STATUS_AS_OF",
    "DatedObligation",
    "OBLIGATIONS",
    "obligation_applies",
    "parse_iso_date",
]

# Review date for every entry below. Re-check the cited source before relying
# on a later calendar day.
STATUS_AS_OF = date(2026, 12, 3)


@dataclass(frozen=True)
class DatedObligation:
    obligation_id: str
    applies_from: date
    source: str
    summary: str


OBLIGATIONS = {
    "fcc-26-67": DatedObligation(
        obligation_id="fcc-26-67",
        applies_from=date(2026, 11, 25),
        source="https://www.federalregister.gov/documents/2026/10/26/2026-21821/enhancing-the-ability-of-consumers-to-control-the-robocalls",
        summary=(
            "FCC 26-67 amendments to 47 CFR § 64.1200, published at 91 FR 67214, "
            "effective 25 November 2026. Includes the seven standardized reply-text "
            "words, category-scoped informational revocation, marketing revocation of "
            "all marketing, exclusive revocation methods, one-way text disclosure, "
            "and a ten-business-day honoring deadline."
        ),
    ),
    "twilio-a2p-privacy-terms": DatedObligation(
        obligation_id="twilio-a2p-privacy-terms",
        applies_from=date(2026, 7, 1),
        source="https://www.twilio.com/en-us/changelog/a2p-10dlc-campaign-registration-will-require-privacy-policy-and-",
        summary=(
            "Twilio requires PrivacyPolicyUrl and TermsAndConditionsUrl on A2P 10DLC "
            "campaigns submitted after 30 June 2026. Campaigns submitted on or before "
            "that date are outside this check."
        ),
    ),
    "eu-ai-act-annex-iii": DatedObligation(
        obligation_id="eu-ai-act-annex-iii",
        applies_from=date(2027, 12, 2),
        source="https://digital-strategy.ec.europa.eu/en/news/ai-omnibus-enters-force",
        summary=(
            "Regulation (EU) 2026/1744: Annex III high-risk AI rules apply starting "
            "2 December 2027."
        ),
    ),
    "eu-ai-act-annex-i": DatedObligation(
        obligation_id="eu-ai-act-annex-i",
        applies_from=date(2028, 8, 2),
        source="https://digital-strategy.ec.europa.eu/en/news/ai-omnibus-enters-force",
        summary=(
            "Regulation (EU) 2026/1744: Annex I high-risk AI embedded in products "
            "applies starting 2 August 2028."
        ),
    ),
    "eu-ai-act-article-50": DatedObligation(
        obligation_id="eu-ai-act-article-50",
        applies_from=date(2026, 8, 2),
        source="https://digital-strategy.ec.europa.eu/en/faqs/transparency-obligations-under-article-50-ai-act",
        summary=(
            "Article 50 transparency obligations apply from 2 August 2026."
        ),
    ),
    "eu-ai-act-article-50-2-grace-end": DatedObligation(
        obligation_id="eu-ai-act-article-50-2-grace-end",
        applies_from=date(2026, 12, 2),
        source="https://eur-lex.europa.eu/eli/reg/2026/1744/oj/eng",
        summary=(
            "Providers of synthetic-content systems placed on the market before "
            "2 August 2026 must comply with Article 50(2) marking and detection "
            "by 2 December 2026."
        ),
    ),
    "colorado-sb26-189": DatedObligation(
        obligation_id="colorado-sb26-189",
        applies_from=date(2027, 1, 1),
        source="https://leg.colorado.gov/bills/sb26-189",
        summary=(
            "SB26-189 repeals and reenacts Colorado's ADMT part. It applies to "
            "consequential decisions made on or after 1 January 2027, including "
            "point-of-interaction notice, a plain-language adverse-outcome explanation "
            "within 30 days, human review on request, and deployer record retention "
            "of at least three years."
        ),
    ),
    "colorado-hb26-1263-disclosure": DatedObligation(
        obligation_id="colorado-hb26-1263-disclosure",
        applies_from=date(2027, 1, 1),
        source="https://leg.colorado.gov/bills/hb26-1263",
        summary=(
            "HB26-1263 conversational-AI disclosure duties operate on and after "
            "1 January 2027: disclose at the first interaction of each day, and "
            "at least every three hours or through a persistent disclosure."
        ),
    ),
}


def obligation_applies(obligation_id: str, on: date) -> bool:
    """Return whether ``on`` is on or after the obligation's start date."""
    item = OBLIGATIONS[obligation_id]
    return on >= item.applies_from


def parse_iso_date(value: Any) -> Optional[date]:
    """Parse a date or an ISO date/datetime string. Return None if unusable."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str) and value.strip():
        try:
            return date.fromisoformat(value.strip()[:10])
        except ValueError:
            return None
    return None
