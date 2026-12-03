"""
Twilio SMS adapter for voice-ai-governance.

Builds TCPA-compliant outbound SMS messages, post-call case summary SMS,
and omnichannel warm transfer notifications. Integrates with Twilio
Programmable Messaging and Twilio Conversations APIs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from voice_ai_governance.pii import PIIScrubber
from voice_ai_governance.sms import (
    A2PCampaignConfig,
    A2PCampaignType,
    MessageCategory,
    OmnichannelConsentStore,
    OptOutHandler,
    SMSComplianceResult,
    TCPAPolicy,
    contains_standard_opt_out_keyword,
    one_way_revocation_ready,
)

__all__ = [
    "TwilioSMSMessage",
    "TwilioSMSAdapter",
    "PostCallSMSBuilder",
]

# PHI/PII URL parameter patterns — HIPAA requires scrubbing before SMS
_PHI_URL_PARAM_RE = re.compile(
    r"([?&](?:ssn|dob|date_of_birth|mrn|patient_id|acct|account_number|"
    r"member_id|npi|diagnosis|icd|rxn|ndc)=)[^&\s#]+",
    re.IGNORECASE,
)


def _scrub_url_params(url: str) -> str:
    """Replace PHI URL parameters with [REDACTED] to prevent PHI leakage in SMS links."""
    return _PHI_URL_PARAM_RE.sub(r"\1[REDACTED]", url)


@dataclass
class TwilioSMSMessage:
    """Represents a validated, compliance-checked outbound SMS message."""

    to: str
    from_: str
    body: str
    messaging_service_sid: Optional[str] = None
    status_callback: Optional[str] = None
    compliance_passed: bool = True
    compliance_violations: List[str] = field(default_factory=list)

    def to_twilio_params(self) -> Dict[str, Any]:
        params: Dict[str, Any] = {"to": self.to, "body": self.body}
        if self.from_:
            params["from_"] = self.from_
        if self.messaging_service_sid:
            params["messaging_service_sid"] = self.messaging_service_sid
        if self.status_callback:
            params["status_callback"] = self.status_callback
        return params


class TwilioSMSAdapter:
    """
    Twilio Programmable Messaging adapter with TCPA + HIPAA compliance.

    Validates consent, enforces quiet hours, scrubs PHI from message body
    and any embedded URLs before building the Twilio message params.

    Example::

        consent_store = OmnichannelConsentStore()
        adapter = TwilioSMSAdapter(
            from_number="+18005550100",
            consent_store=consent_store,
            campaign_config=A2PCampaignConfig(
                campaign_id="C1234",
                brand_name="Acme Health",
                campaign_type=A2PCampaignType.HEALTHCARE,
                use_case_description="AI appointment reminders",
            ),
        )

        message = adapter.build_message(
            to="+15551234567",
            body="Your appointment is confirmed. View details at https://portal.example.com/appt?patient_id=9876",
            message_type="transactional",
            recipient_hour=10,
        )

        if message.compliance_passed:
            twilio_client.messages.create(**message.to_twilio_params())
    """

    def __init__(
        self,
        from_number: str = "",
        consent_store: Optional[OmnichannelConsentStore] = None,
        tcpa_policy: Optional[TCPAPolicy] = None,
        campaign_config: Optional[A2PCampaignConfig] = None,
        scrub_phi: bool = True,
        messaging_service_sid: Optional[str] = None,
    ):
        self.from_number = from_number
        self.consent_store = consent_store or OmnichannelConsentStore()
        self.tcpa_policy = tcpa_policy or TCPAPolicy()
        self.campaign_config = campaign_config
        self.scrub_phi = scrub_phi
        self.messaging_service_sid = messaging_service_sid
        self._pii_scrubber = PIIScrubber()

    def process_inbound(self, from_number: str, body: str) -> SMSComplianceResult:
        """Process an inbound SMS — detect opt-out/help before routing to AI agent."""
        category = _campaign_message_category(self.campaign_config)
        handler = OptOutHandler(
            exclusive_methods=(
                self.campaign_config.exclusive_revocation_methods if self.campaign_config else ()
            ),
        )
        result = handler.process(body, phone=from_number, category=category)
        if result.is_opt_out:
            revocation = self.consent_store.record_opt_out(
                from_number,
                campaign_id=self.campaign_config.campaign_id if self.campaign_config else None,
                category=category,
                keyword=body,
            )
            result.revocation_honor_by = revocation.honor_by
            result.revocation_scope = revocation.category or "legacy"
        return result

    def build_message(
        self,
        to: str,
        body: str,
        message_type: str = "transactional",
        recipient_hour: Optional[int] = None,
        campaign_id: Optional[str] = None,
        informational_category: Optional[str] = None,
    ) -> TwilioSMSMessage:
        """Build a compliance-validated Twilio SMS message."""
        cid = campaign_id or (self.campaign_config.campaign_id if self.campaign_config else None)
        consent = self.consent_store.get_consent(to, campaign_id=cid)
        blocked = self.consent_store.blocks_message(
            to,
            campaign_id=cid,
            message_type=message_type,
            informational_category=informational_category,
        )

        compliance = self.tcpa_policy.check(
            message_type=message_type,
            recipient_hour=recipient_hour,
            consent=consent,
            context={"informational_category": informational_category},
            category_blocked=blocked,
        )

        if self.scrub_phi:
            # Scrub PHI URL params first, then scrub text-level PII
            body = _scrub_url_params(body)
            scrub_result = self._pii_scrubber.scrub_text(body)
            body = scrub_result.scrubbed_text

        body, footer_violations = _apply_outbound_revocation_footer(
            body, self.campaign_config, message_type,
        )
        compliance.violations.extend(footer_violations)
        if footer_violations:
            compliance.passed = False

        return TwilioSMSMessage(
            to=to,
            from_=self.from_number,
            body=body,
            messaging_service_sid=self.messaging_service_sid,
            compliance_passed=compliance.passed,
            compliance_violations=compliance.violations,
        )


class PostCallSMSBuilder:
    """
    Builds a post-call summary with optional pattern-based redaction.

    After a voice call escalation, sends a plain-text summary to the
    human agent or patient/student. Pattern matching cannot detect all PHI;
    this builder does not certify HIPAA/FERPA compliance. The caller must
    secure portal URLs and authorize recipients. No access token is generated.

    Example::

        builder = PostCallSMSBuilder(portal_base_url="https://portal.example.com/cases")
        message = builder.build(
            to_agent="+15551119999",
            from_number="+18005550100",
            caller_number="+15554445555",
            session_id="sess_abc123",
            intent="billing_inquiry",
            turn_count=6,
            escalation_reason="low_confidence",
            entities={"ssn": "123-45-6789", "topic": "billing"},  # SSN will be stripped
        )
        twilio_client.messages.create(**message.to_twilio_params())
    """

    def __init__(
        self,
        portal_base_url: str = "",
        scrub_phi: bool = True,
    ):
        self.portal_base_url = portal_base_url
        self.scrub_phi = scrub_phi
        self._pii_scrubber = PIIScrubber()

    def build(
        self,
        to_agent: str,
        from_number: str,
        caller_number: str,
        session_id: str,
        intent: str = "",
        turn_count: int = 0,
        escalation_reason: str = "",
        entities: Optional[Dict[str, Any]] = None,
        summary_text: Optional[str] = None,
    ) -> TwilioSMSMessage:
        caller_display = f"...{caller_number[-4:]}" if len(caller_number) >= 4 else "Unknown"
        intent_display = intent.replace("_", " ").title() if intent else "General"
        reason_display = escalation_reason.replace("_", " ").title() if escalation_reason else "Escalated"

        if summary_text:
            body = summary_text
        else:
            body = (
                f"[CASE ALERT] New inbound case\n"
                f"Caller: {caller_display}\n"
                f"Intent: {intent_display} | Turns: {turn_count}\n"
                f"Reason: {reason_display}"
            )

            if self.portal_base_url:
                body += f"\nDetails: {self.portal_base_url}/{session_id}"

        if self.scrub_phi:
            body = _scrub_url_params(body)
            scrub_result = self._pii_scrubber.scrub_text(body)
            body = scrub_result.scrubbed_text

        return TwilioSMSMessage(
            to=to_agent,
            from_=from_number,
            body=body,
            compliance_passed=True,
        )


def _campaign_message_category(
    config: Optional[A2PCampaignConfig],
) -> Optional[MessageCategory]:
    """Map a campaign to an FCC revocation scope. Unknown and mixed stay legacy."""
    if config is None or config.campaign_type == A2PCampaignType.MIXED:
        return None
    if config.campaign_type == A2PCampaignType.MARKETING:
        return MessageCategory.MARKETING
    return MessageCategory.INFORMATIONAL


def _apply_outbound_revocation_footer(
    body: str,
    config: Optional[A2PCampaignConfig],
    message_type: str,
) -> tuple:
    """Append revocation text that the campaign says each message must carry."""
    violations: List[str] = []
    if config is None:
        return body, violations
    if message_type == "marketing" and config.opt_out_message and config.opt_out_message not in body:
        body = f"{body}\n{config.opt_out_message}"
    methods = {getattr(item, "value", item) for item in (config.exclusive_revocation_methods or ())}
    if "reply_text" in methods and not contains_standard_opt_out_keyword(body):
        disclosure = config.revocation_disclosure or config.opt_out_message
        if disclosure and contains_standard_opt_out_keyword(disclosure) and disclosure not in body:
            body = f"{body}\n{disclosure}"
        if not contains_standard_opt_out_keyword(body):
            violations.append(
                "A2P-REVOKE-03: Reply-text exclusive revocation must show at least "
                "one standardized opt-out word"
            )
    if config.one_way_text:
        if not one_way_revocation_ready(
            config.replies_unavailable_disclosure,
            config.alternative_opt_out,
        ):
            violations.append(
                "A2P-ONEWAY-01: One-way texts must say replies are unavailable "
                "and include an alternative revocation method"
            )
        else:
            if config.replies_unavailable_disclosure not in body:
                body = f"{body}\n{config.replies_unavailable_disclosure}"
            if config.alternative_opt_out not in body:
                body = f"{body}\n{config.alternative_opt_out}"
    return body, violations
