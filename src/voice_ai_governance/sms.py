"""
SMS compliance enforcement for AI-generated messaging.

Covers TCPA quiet hours, prior express written consent (PEWC), opt-out
interception, A2P 10DLC campaign validation, HIPAA/FERPA transmission
restrictions, and omnichannel consent bridging from voice sessions.

FCC 26-67 (47 CFR § 64.1200, effective 25 November 2026) is applied as a
metadata check: seven standardized reply words, category-scoped revocation,
exclusive-method disclosure, one-way text disclosure, and a ten-business-day
honoring deadline. Exact keyword matching does not decide whether some other
sentence is a reasonable revocation. These checks are not a legal opinion.

No required dependencies — drop-in for any SMS pipeline.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Iterable, List, Optional, Set
from urllib.parse import urlparse

from voice_ai_governance.regulatory_timeline import OBLIGATIONS, parse_iso_date

__all__ = [
    "ConsentType",
    "SMSConsentRecord",
    "TCPAPolicy",
    "A2PCampaignType",
    "A2PCampaignConfig",
    "A2PCampaignValidator",
    "OptOutHandler",
    "OmnichannelConsentStore",
    "SMSComplianceResult",
    "MessageCategory",
    "ExclusiveRevocationMethod",
    "RevocationRecord",
    "FCC_STANDARD_OPT_OUT_KEYWORDS",
    "OPT_OUT_KEYWORDS",
    "add_business_days",
    "normalize_opt_out_text",
    "contains_standard_opt_out_keyword",
    "one_way_revocation_ready",
]

# TCPA quiet hours: no AI SMS outside 8am–9pm recipient local time
TCPA_QUIET_HOURS_START_HOUR = 21   # 9pm
TCPA_QUIET_HOURS_END_HOUR = 8      # 8am

# 47 CFR § 64.1200(a)(10) standardized reply words, plus the historical CTIA
# STOPALL keyword. "opt out" is the two-word form. Matching is exact after
# whitespace and hyphen normalization.
FCC_STANDARD_OPT_OUT_KEYWORDS: Set[str] = {
    "STOP", "QUIT", "END", "REVOKE", "OPT OUT", "CANCEL", "UNSUBSCRIBE",
}
CTIA_ADDITIONAL_OPT_OUT_KEYWORDS: Set[str] = {"STOPALL"}
OPT_OUT_KEYWORDS: Set[str] = FCC_STANDARD_OPT_OUT_KEYWORDS | CTIA_ADDITIONAL_OPT_OUT_KEYWORDS
HELP_KEYWORDS: Set[str] = {"HELP", "INFO"}
REVOCATION_HONOR_BUSINESS_DAYS = 10
_ONE_WAY_DISCLOSURE_PHRASES = (
    "unavailable",
    "not available",
    "cannot reply",
    "can't reply",
    "do not reply",
    "don't reply",
    "no reply",
    "two-way texting is not",
    "replies are not",
)


class ConsentType(str, Enum):
    PRIOR_EXPRESS_WRITTEN = "prior_express_written"  # required for AI marketing SMS
    PRIOR_EXPRESS = "prior_express"                  # sufficient for transactional
    IMPLIED = "implied"                              # expiring; not sufficient for AI
    NONE = "none"


class MessageCategory(str, Enum):
    """FCC 26-67 revocation scope."""

    INFORMATIONAL = "informational"
    MARKETING = "marketing"


class ExclusiveRevocationMethod(str, Enum):
    """One of the three exclusive methods in 47 CFR § 64.1200(a)(10)."""

    VOICE_OR_KEYPRESS = "voice_or_keypress"
    REPLY_TEXT = "reply_text"
    WEBSITE_OR_TELEPHONE = "website_or_telephone"


def normalize_opt_out_text(value: str) -> str:
    """Upper-case, fold hyphens to spaces, and collapse whitespace."""
    return " ".join(value.strip().upper().replace("-", " ").split())


def contains_standard_opt_out_keyword(value: str) -> bool:
    """Return whether disclosure text contains one standardized FCC word."""
    padded = f" {normalize_opt_out_text(value)} "
    return any(f" {keyword} " in padded for keyword in FCC_STANDARD_OPT_OUT_KEYWORDS)


def one_way_revocation_ready(disclosure: str, alternative: str) -> bool:
    """Return whether a one-way text states that replies are unavailable and offers an alternative."""
    folded = disclosure.casefold()
    phrase_ok = any(phrase in folded for phrase in _ONE_WAY_DISCLOSURE_PHRASES)
    return phrase_ok and bool(alternative.strip())


def add_business_days(
    start: datetime.datetime,
    days: int = REVOCATION_HONOR_BUSINESS_DAYS,
    holidays: Optional[Iterable[datetime.date]] = None,
) -> datetime.datetime:
    """Move forward ``days`` weekdays, skipping an optional holiday set.

    The receipt day is not counted. Monday–Friday are business days. This is
    not a government holiday calendar; pass those dates in ``holidays``.
    """
    if days < 0:
        raise ValueError("days must be non-negative")
    holiday_set = set(holidays or ())
    cursor = _as_utc(start)
    remaining = days
    while remaining:
        cursor += datetime.timedelta(days=1)
        if cursor.weekday() >= 5 or cursor.date() in holiday_set:
            continue
        remaining -= 1
    return cursor


def _as_utc(value: datetime.datetime) -> datetime.datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=datetime.timezone.utc)
    return value.astimezone(datetime.timezone.utc)


def _is_http_url(value: str) -> bool:
    parsed = urlparse(value.strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _method_values(methods: Optional[Iterable[Any]]) -> Set[str]:
    values: Set[str] = set()
    allowed = {item.value for item in ExclusiveRevocationMethod}
    for item in methods or ():
        raw = item.value if isinstance(item, ExclusiveRevocationMethod) else str(item)
        if raw not in allowed:
            raise ValueError(f"Unknown exclusive revocation method: {raw}")
        values.add(raw)
    return values


@dataclass
class SMSConsentRecord:
    phone_number: str
    consent_type: ConsentType
    timestamp: str
    channel: str = "sms"               # "sms" | "voice" | "web" (where consent was captured)
    opted_out: bool = False
    opt_out_timestamp: Optional[str] = None
    campaign_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    marketing_opted_out: bool = False
    informational_opted_out: bool = False
    informational_categories: List[str] = field(default_factory=list)
    revocation_received_at: Optional[str] = None
    revocation_honor_by: Optional[str] = None
    revocation_honored_at: Optional[str] = None

    def is_valid_for_ai_marketing(self) -> bool:
        return (
            not self.opted_out
            and not self.marketing_opted_out
            and self.consent_type == ConsentType.PRIOR_EXPRESS_WRITTEN
        )

    def is_valid_for_transactional(self) -> bool:
        # A named informational subcategory does not, by itself, invalidate
        # every transactional send. Use the store's category check for that.
        if self.opted_out:
            return False
        if self.informational_opted_out and not self.informational_categories:
            return False
        return self.consent_type in (
            ConsentType.PRIOR_EXPRESS_WRITTEN,
            ConsentType.PRIOR_EXPRESS,
        )


@dataclass
class RevocationRecord:
    phone_number: str
    received_at: str
    honor_by: str
    category: Optional[str] = None
    campaign_id: Optional[str] = None
    informational_category: Optional[str] = None
    honored_at: Optional[str] = None
    keyword: Optional[str] = None


@dataclass
class SMSComplianceResult:
    passed: bool
    violations: List[str] = field(default_factory=list)
    required_actions: List[str] = field(default_factory=list)
    is_opt_out: bool = False
    is_help_request: bool = False
    revocation_scope: Optional[str] = None
    revocation_honor_by: Optional[str] = None


class TCPAPolicy:
    """
    Enforces TCPA compliance for AI-generated SMS.

    Checks:
    - Quiet hours (8am–9pm recipient local time)
    - Prior Express Written Consent (PEWC) for marketing
    - Prior Express Consent for transactional
    - Opt-out state, including FCC 26-67 category scope when the record or
      ``category_blocked`` says so

    Example::

        policy = TCPAPolicy(require_pewc_for_marketing=True)
        result = policy.check(
            message_type="marketing",
            recipient_hour=22,  # 10pm — quiet hours violation
            consent=consent_record,
        )
        if not result.passed:
            print(result.violations)
    """

    def __init__(
        self,
        require_pewc_for_marketing: bool = True,
        require_consent_for_transactional: bool = True,
        enforce_quiet_hours: bool = True,
        quiet_start_hour: int = TCPA_QUIET_HOURS_START_HOUR,
        quiet_end_hour: int = TCPA_QUIET_HOURS_END_HOUR,
    ):
        self.require_pewc_for_marketing = require_pewc_for_marketing
        self.require_consent_for_transactional = require_consent_for_transactional
        self.enforce_quiet_hours = enforce_quiet_hours
        self.quiet_start_hour = quiet_start_hour
        self.quiet_end_hour = quiet_end_hour

    def _is_quiet_hours(self, recipient_hour: int) -> bool:
        if self.quiet_start_hour > self.quiet_end_hour:
            # Crosses midnight (e.g., 21–8)
            return recipient_hour >= self.quiet_start_hour or recipient_hour < self.quiet_end_hour
        return self.quiet_end_hour <= recipient_hour < self.quiet_start_hour

    def _category_blocked(
        self,
        message_type: str,
        consent: Optional[SMSConsentRecord],
        context: Optional[Dict[str, Any]],
        category_blocked: bool,
    ) -> bool:
        if category_blocked:
            return True
        if consent is None:
            return False
        if consent.opted_out:
            return True
        if message_type == "marketing" and consent.marketing_opted_out:
            return True
        if message_type != "marketing" and consent.informational_opted_out:
            labels = consent.informational_categories
            requested = (context or {}).get("informational_category")
            if not labels or requested is None or requested in labels:
                return True
        return False

    def check(
        self,
        message_type: str = "transactional",
        recipient_hour: Optional[int] = None,
        consent: Optional[SMSConsentRecord] = None,
        context: Optional[Dict[str, Any]] = None,
        *,
        category_blocked: bool = False,
    ) -> SMSComplianceResult:
        violations: List[str] = []
        required_actions: List[str] = []

        # Quiet hours check
        if self.enforce_quiet_hours and recipient_hour is not None:
            if self._is_quiet_hours(recipient_hour):
                violations.append(
                    f"TCPA-QUIET-HOURS: Recipient local hour {recipient_hour} "
                    f"is outside allowed window ({self.quiet_end_hour}am–{self.quiet_start_hour % 12 or 12}pm)"
                )
                required_actions.append("delay_until_quiet_hours_end")

        if self._category_blocked(message_type, consent, context, category_blocked):
            phone = consent.phone_number if consent else "recipient"
            violations.append(f"TCPA-OPT-OUT: Recipient {phone} has opted out")
            required_actions.append("suppress_message")

        elif message_type == "marketing" and self.require_pewc_for_marketing:
            if consent is None or not consent.is_valid_for_ai_marketing():
                violations.append(
                    "TCPA-PEWC-01: AI marketing SMS requires Prior Express Written Consent — not obtained"
                )
                required_actions.append("obtain_pewc_before_sending")

        elif message_type == "transactional" and self.require_consent_for_transactional:
            if consent is None or not consent.is_valid_for_transactional():
                violations.append(
                    "TCPA-CONSENT-01: Transactional SMS requires Prior Express Consent"
                )
                required_actions.append("obtain_consent_before_sending")

        return SMSComplianceResult(
            passed=len(violations) == 0,
            violations=violations,
            required_actions=required_actions,
        )


@dataclass
class A2PCampaignConfig:
    campaign_id: str
    brand_name: str
    campaign_type: A2PCampaignType
    use_case_description: str
    ai_generated: bool = True                 # Must be True for AI SMS agents
    opt_in_message: str = ""
    opt_out_message: str = "Reply STOP to unsubscribe. Msg&data rates may apply."
    help_message: str = ""
    max_messages_per_day: Optional[int] = None
    regulated_content: bool = False           # HIPAA/FERPA content involved
    has_embedded_links: bool = False
    privacy_policy_url: str = ""
    terms_and_conditions_url: str = ""
    # None means a new submission, which is subject to the post-30 June 2026 rule.
    campaign_submitted_on: Optional[str] = None
    one_way_text: bool = False
    replies_unavailable_disclosure: str = ""
    alternative_opt_out: str = ""
    exclusive_revocation_methods: tuple = ()
    revocation_disclosure: str = ""


class A2PCampaignType(str, Enum):
    MARKETING = "marketing"
    TRANSACTIONAL = "transactional"
    HEALTHCARE = "healthcare"
    EMERGENCY = "emergency"
    TWO_FACTOR = "2fa"
    EDUCATION = "education"
    CUSTOMER_CARE = "customer_care"
    MIXED = "mixed"


class A2PCampaignValidator:
    """
    Validates A2P 10DLC campaign configuration before sending.

    Enforces TCR (The Campaign Registry) requirements and carrier
    content policies for AI-generated business SMS, including Twilio's
    privacy-policy and terms URLs for campaigns submitted after 30 June 2026.

    Example::

        config = A2PCampaignConfig(
            campaign_id="C1234",
            brand_name="Acme Health",
            campaign_type=A2PCampaignType.HEALTHCARE,
            use_case_description="AI appointment reminders",
            ai_generated=True,
            regulated_content=True,
            privacy_policy_url="https://example.com/privacy",
            terms_and_conditions_url="https://example.com/terms",
        )
        validator = A2PCampaignValidator()
        result = validator.validate(config)
    """

    REGULATED_TYPES = {A2PCampaignType.HEALTHCARE, A2PCampaignType.EDUCATION}

    def validate(self, config: A2PCampaignConfig) -> SMSComplianceResult:
        violations: List[str] = []
        required_actions: List[str] = []

        if not config.opt_out_message:
            violations.append("A2P-CTIA-01: Opt-out message must be included in campaign config")
            required_actions.append("add_opt_out_message")

        if config.ai_generated and "AI" not in config.use_case_description.upper():
            violations.append(
                "A2P-TCR-01: AI-generated SMS campaigns must disclose AI in use-case description"
            )
            required_actions.append("add_ai_disclosure_to_description")

        if config.regulated_content and config.campaign_type not in self.REGULATED_TYPES:
            violations.append(
                f"A2P-REG-01: Regulated content (HIPAA/FERPA) should use HEALTHCARE or EDUCATION campaign type, "
                f"not {config.campaign_type.value}"
            )
            required_actions.append("update_campaign_type")

        if config.campaign_type == A2PCampaignType.MIXED:
            violations.append(
                "A2P-THROUGHPUT-01: MIXED campaign type has lowest throughput; "
                "use a dedicated type for regulated-sector AI agents"
            )
            required_actions.append("change_to_dedicated_campaign_type")

        self._validate_registration_urls(config, violations, required_actions)
        self._validate_revocation_disclosure(config, violations, required_actions)

        return SMSComplianceResult(
            passed=len(violations) == 0,
            violations=violations,
            required_actions=required_actions,
        )

    def _validate_registration_urls(
        self,
        config: A2PCampaignConfig,
        violations: List[str],
        required_actions: List[str],
    ) -> None:
        submitted = config.campaign_submitted_on
        parsed = parse_iso_date(submitted) if submitted else None
        if submitted and parsed is None:
            violations.append("A2P-DATE-01: campaign_submitted_on is not an ISO date")
            required_actions.append("correct_campaign_submitted_on")
        cutoff = OBLIGATIONS["twilio-a2p-privacy-terms"].applies_from
        urls_required = parsed is None or parsed >= cutoff
        if not urls_required:
            return
        if not _is_http_url(config.privacy_policy_url) or not _is_http_url(config.terms_and_conditions_url):
            violations.append(
                "A2P-URL-01: Campaigns submitted after 30 June 2026 require "
                "http(s) PrivacyPolicyUrl and TermsAndConditionsUrl values"
            )
            required_actions.append("add_privacy_and_terms_urls")

    def _validate_revocation_disclosure(
        self,
        config: A2PCampaignConfig,
        violations: List[str],
        required_actions: List[str],
    ) -> None:
        try:
            methods = _method_values(config.exclusive_revocation_methods)
        except ValueError as exc:
            violations.append(f"A2P-REVOKE-01: {exc}")
            required_actions.append("correct_exclusive_revocation_method")
            return

        if methods and not (config.revocation_disclosure or config.opt_out_message):
            violations.append(
                "A2P-REVOKE-02: An exclusive revocation method requires a disclosure on each text"
            )
            required_actions.append("add_revocation_disclosure")

        if ExclusiveRevocationMethod.REPLY_TEXT.value in methods:
            disclosure = config.revocation_disclosure or config.opt_out_message
            if not contains_standard_opt_out_keyword(disclosure):
                violations.append(
                    "A2P-REVOKE-03: Reply-text exclusive revocation must show at least "
                    "one standardized opt-out word"
                )
                required_actions.append("add_standardized_opt_out_word")

        reply_only = methods == {ExclusiveRevocationMethod.REPLY_TEXT.value}
        if config.one_way_text and reply_only:
            violations.append(
                "A2P-ONEWAY-02: A one-way text cannot use reply text as its only revocation method"
            )
            required_actions.append("add_alternative_revocation_method")

        if config.one_way_text:
            if not one_way_revocation_ready(
                config.replies_unavailable_disclosure,
                config.alternative_opt_out,
            ):
                violations.append(
                    "A2P-ONEWAY-01: One-way texts must say replies are unavailable "
                    "and include an alternative revocation method"
                )
                required_actions.append("add_one_way_revocation_alternative")


class OptOutHandler:
    """
    Intercepts inbound opt-out and help keywords.

    Must be called on every inbound SMS before routing to AI agent.
    Updates consent store and returns an action directive.

    Recognizes the seven FCC standardized words and the additional CTIA
    STOPALL keyword. When an exclusive method is configured and reply text
    is not one of those methods, a keyword is not treated as a revocation.

    Example::

        handler = OptOutHandler()
        result = handler.process("STOP", phone="+15551234567")
        if result.is_opt_out:
            consent_store.record_opt_out("+15551234567")
            sms_api.send("+15551234567", handler.opt_out_reply)
    """

    DEFAULT_OPT_OUT_REPLY = (
        "You have been unsubscribed. You will receive no further messages from us. "
        "Reply HELP for help or START to re-subscribe."
    )
    DEFAULT_HELP_REPLY = (
        "For help, visit our website or call us. "
        "Reply STOP to unsubscribe. Msg&data rates may apply."
    )

    def __init__(
        self,
        opt_out_reply: Optional[str] = None,
        help_reply: Optional[str] = None,
        additional_opt_out_keywords: Optional[Set[str]] = None,
        exclusive_methods: Optional[Iterable[Any]] = None,
    ):
        self.opt_out_reply = opt_out_reply or self.DEFAULT_OPT_OUT_REPLY
        self.help_reply = help_reply or self.DEFAULT_HELP_REPLY
        extra = {
            normalize_opt_out_text(item)
            for item in (additional_opt_out_keywords or set())
        }
        self._opt_out_keywords = set(OPT_OUT_KEYWORDS) | extra
        self._exclusive_methods = _method_values(exclusive_methods)

    def process(
        self,
        message_body: str,
        phone: str = "",
        *,
        category: Optional[MessageCategory] = None,
    ) -> SMSComplianceResult:
        del phone  # retained for caller compatibility
        normalized = normalize_opt_out_text(message_body)

        if normalized in self._opt_out_keywords:
            reply_text = ExclusiveRevocationMethod.REPLY_TEXT.value
            if self._exclusive_methods and reply_text not in self._exclusive_methods:
                return SMSComplianceResult(
                    passed=True,
                    required_actions=["revocation_not_exclusive_method"],
                    revocation_scope=category.value if category else None,
                )
            return SMSComplianceResult(
                passed=True,
                is_opt_out=True,
                required_actions=[
                    "record_opt_out",
                    "send_opt_out_confirmation",
                    "suppress_future_messages",
                    "honor_within_10_business_days",
                ],
                revocation_scope=(category.value if category else "legacy"),
            )

        if normalized in HELP_KEYWORDS:
            return SMSComplianceResult(
                passed=True,
                is_help_request=True,
                required_actions=["send_help_response"],
            )

        return SMSComplianceResult(passed=True)


class OmnichannelConsentStore:
    """
    Bridges consent records across voice and SMS channels.

    When a caller consents to follow-up SMS during a voice interaction,
    that consent propagates to the SMS channel without requiring a
    second opt-in. Backed by in-memory dict (swap for Redis in production).

    ``record_opt_out(..., category=None)`` keeps the previous full opt-out of
    that campaign key. A marketing category revokes marketing messages to that
    phone. An informational category revokes only that informational stream.

    Example::

        store = OmnichannelConsentStore()

        # Record consent from voice session
        store.record_consent(
            phone="+15551234567",
            consent_type=ConsentType.PRIOR_EXPRESS_WRITTEN,
            channel="voice",
            campaign_id="C1234",
        )

        # Check consent before sending SMS
        record = store.get_consent("+15551234567", campaign_id="C1234")
        if record and record.is_valid_for_transactional():
            sms_api.send(...)
    """

    def __init__(self, backend: Optional[Any] = None):
        self._backend = backend
        self._store: Dict[str, SMSConsentRecord] = {}
        self._revocations: List[RevocationRecord] = []
        self._marketing_phones: Set[str] = set()
        self._revocation_phones: Set[str] = set()

    def _key(self, phone: str, campaign_id: Optional[str] = None) -> str:
        return f"{phone}:{campaign_id or 'default'}"

    def record_consent(
        self,
        phone: str,
        consent_type: ConsentType,
        channel: str = "voice",
        campaign_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SMSConsentRecord:
        record = SMSConsentRecord(
            phone_number=phone,
            consent_type=consent_type,
            timestamp=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            channel=channel,
            campaign_id=campaign_id,
            metadata=metadata or {},
        )
        key = self._key(phone, campaign_id)

        if self._backend:
            self._backend.set(key, record.__dict__)
        else:
            self._store[key] = record

        return record

    def record_opt_out(
        self,
        phone: str,
        campaign_id: Optional[str] = None,
        *,
        category: Optional[MessageCategory] = None,
        informational_category: Optional[str] = None,
        received_at: Optional[datetime.datetime] = None,
        honor_immediately: bool = True,
        holidays: Optional[Iterable[datetime.date]] = None,
        keyword: Optional[str] = None,
    ) -> RevocationRecord:
        received = _as_utc(received_at or datetime.datetime.now(datetime.timezone.utc))
        honor_by = add_business_days(received, holidays=holidays)
        honored = received if honor_immediately else None
        category_value = category.value if isinstance(category, MessageCategory) else None
        revocation = RevocationRecord(
            phone_number=phone,
            received_at=received.isoformat(),
            honor_by=honor_by.isoformat(),
            category=category_value,
            campaign_id=campaign_id,
            informational_category=informational_category,
            honored_at=honored.isoformat() if honored else None,
            keyword=keyword,
        )
        self._remember_revocation(revocation)

        key = self._key(phone, campaign_id)
        record = self.get_consent(phone, campaign_id)
        if record is None:
            record = SMSConsentRecord(
                phone_number=phone,
                consent_type=ConsentType.NONE,
                timestamp=received.isoformat(),
                campaign_id=campaign_id,
            )
        self._apply_scope(record, category, informational_category, received, honor_by, honored)
        if self._backend:
            self._backend.set(key, record.__dict__)
        else:
            self._store[key] = record
        return revocation

    def _apply_scope(
        self,
        record: SMSConsentRecord,
        category: Optional[MessageCategory],
        informational_category: Optional[str],
        received: datetime.datetime,
        honor_by: datetime.datetime,
        honored: Optional[datetime.datetime],
    ) -> None:
        record.revocation_received_at = received.isoformat()
        record.revocation_honor_by = honor_by.isoformat()
        record.revocation_honored_at = honored.isoformat() if honored else None
        record.opt_out_timestamp = received.isoformat()
        if category is None:
            record.opted_out = True
            return
        if category is MessageCategory.MARKETING:
            record.marketing_opted_out = True
            self._marketing_phones.add(record.phone_number)
            return
        if informational_category and (
            record.informational_categories or not record.informational_opted_out
        ):
            if informational_category not in record.informational_categories:
                record.informational_categories.append(informational_category)
        record.informational_opted_out = True

    def _remember_revocation(self, revocation: RevocationRecord) -> None:
        self._revocations.append(revocation)
        self._revocation_phones.add(revocation.phone_number)
        if revocation.category == MessageCategory.MARKETING.value:
            self._marketing_phones.add(revocation.phone_number)
        if not self._backend:
            return
        key = f"revocations:{revocation.phone_number}"
        existing = list(self._backend.get(key) or [])
        existing.append(revocation.__dict__.copy())
        self._backend.set(key, existing)
        phones = list(self._backend.get("revocation-phones") or [])
        if revocation.phone_number not in phones:
            phones.append(revocation.phone_number)
            self._backend.set("revocation-phones", phones)
        if revocation.category == MessageCategory.MARKETING.value:
            self._backend.set(
                f"marketing-opt-out:{revocation.phone_number}",
                {"opted_out": True},
            )

    def get_consent(
        self, phone: str, campaign_id: Optional[str] = None
    ) -> Optional[SMSConsentRecord]:
        key = self._key(phone, campaign_id)
        if self._backend:
            data = self._backend.get(key)
            record = SMSConsentRecord(**data) if data else None
        else:
            record = self._store.get(key)
        if record is not None and self._marketing_revoked(phone):
            record.marketing_opted_out = True
        return record

    def is_opted_out(self, phone: str, campaign_id: Optional[str] = None) -> bool:
        record = self.get_consent(phone, campaign_id)
        return record is not None and record.opted_out

    def blocks_message(
        self,
        phone: str,
        campaign_id: Optional[str] = None,
        message_type: str = "transactional",
        informational_category: Optional[str] = None,
    ) -> bool:
        """Return whether this send is inside a recorded revocation."""
        record = self.get_consent(phone, campaign_id)
        if record is not None and record.opted_out:
            return True
        if message_type == "marketing" and (
            self._marketing_revoked(phone)
            or (record is not None and record.marketing_opted_out)
        ):
            return True
        if message_type != "marketing" and record is not None and record.informational_opted_out:
            labels = record.informational_categories
            if not labels or informational_category is None or informational_category in labels:
                return True
        return False

    def overdue_revocations(
        self,
        now: Optional[datetime.datetime] = None,
    ) -> List[RevocationRecord]:
        """Return revocations that were not honored by the ten-business-day deadline."""
        current = _as_utc(now or datetime.datetime.now(datetime.timezone.utc))
        overdue: List[RevocationRecord] = []
        for revocation in self._iter_revocations():
            if revocation.honored_at:
                continue
            deadline = datetime.datetime.fromisoformat(revocation.honor_by)
            if deadline.tzinfo is None:
                deadline = deadline.replace(tzinfo=datetime.timezone.utc)
            if current > deadline:
                overdue.append(revocation)
        return overdue

    def _marketing_revoked(self, phone: str) -> bool:
        if phone in self._marketing_phones:
            return True
        if self._backend:
            data = self._backend.get(f"marketing-opt-out:{phone}")
            return bool(data and data.get("opted_out"))
        return False

    def _iter_revocations(self) -> List[RevocationRecord]:
        if not self._backend:
            return list(self._revocations)
        phones = set(self._revocation_phones)
        phones.update(self._backend.get("revocation-phones") or [])
        found: List[RevocationRecord] = []
        for phone in phones:
            for item in self._backend.get(f"revocations:{phone}") or []:
                found.append(RevocationRecord(**item))
        return found
