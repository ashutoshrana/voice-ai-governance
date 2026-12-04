"""Tests for SMS compliance modules."""

import pytest
import datetime

from voice_ai_governance.sms import (
    A2PCampaignConfig,
    A2PCampaignType,
    A2PCampaignValidator,
    ConsentType,
    ExclusiveRevocationMethod,
    MessageCategory,
    OmnichannelConsentStore,
    OptOutHandler,
    SMSConsentRecord,
    TCPAPolicy,
    add_business_days,
)
from voice_ai_governance.pii import SMSPIIScrubber
from voice_ai_governance.adapters.twilio_sms import PostCallSMSBuilder, TwilioSMSAdapter


class TestTCPAPolicy:
    def test_quiet_hours_violation(self):
        policy = TCPAPolicy(enforce_quiet_hours=True)
        result = policy.check(recipient_hour=22)  # 10pm — after 9pm cutoff
        assert not result.passed
        assert any("QUIET-HOURS" in v for v in result.violations)
        assert "delay_until_quiet_hours_end" in result.required_actions

    def test_quiet_hours_early_morning(self):
        policy = TCPAPolicy(enforce_quiet_hours=True)
        result = policy.check(recipient_hour=7)  # 7am — before 8am
        assert not result.passed

    def test_allowed_hours_pass(self):
        policy = TCPAPolicy(enforce_quiet_hours=True, require_consent_for_transactional=False)
        result = policy.check(recipient_hour=10)  # 10am — allowed
        assert result.passed

    def test_no_consent_marketing_violation(self):
        policy = TCPAPolicy(require_pewc_for_marketing=True)
        result = policy.check(message_type="marketing", consent=None)
        assert not result.passed
        assert any("PEWC" in v for v in result.violations)
        assert "obtain_pewc_before_sending" in result.required_actions

    def test_opted_out_suppressed(self):
        policy = TCPAPolicy()
        consent = SMSConsentRecord(
            phone_number="+15551234567",
            consent_type=ConsentType.PRIOR_EXPRESS_WRITTEN,
            timestamp="2026-01-01T10:00:00",
            opted_out=True,
        )
        result = policy.check(consent=consent)
        assert not result.passed
        assert "suppress_message" in result.required_actions

    def test_valid_pewc_marketing_passes(self):
        policy = TCPAPolicy(require_pewc_for_marketing=True)
        consent = SMSConsentRecord(
            phone_number="+15551234567",
            consent_type=ConsentType.PRIOR_EXPRESS_WRITTEN,
            timestamp="2026-01-01T10:00:00",
            opted_out=False,
        )
        result = policy.check(message_type="marketing", recipient_hour=10, consent=consent)
        assert result.passed

    def test_transactional_no_consent_violation(self):
        policy = TCPAPolicy(require_consent_for_transactional=True)
        result = policy.check(message_type="transactional", consent=None)
        assert not result.passed


class TestA2PCampaignValidator:
    def test_missing_opt_out_message(self):
        config = A2PCampaignConfig(
            campaign_id="C1",
            brand_name="Test",
            campaign_type=A2PCampaignType.HEALTHCARE,
            use_case_description="AI appointment reminder",
            opt_out_message="",
        )
        validator = A2PCampaignValidator()
        result = validator.validate(config)
        assert not result.passed
        assert "add_opt_out_message" in result.required_actions

    def test_ai_not_in_description(self):
        config = A2PCampaignConfig(
            campaign_id="C1",
            brand_name="Test",
            campaign_type=A2PCampaignType.HEALTHCARE,
            use_case_description="appointment reminders",  # no "AI"
            ai_generated=True,
            opt_out_message="Reply STOP to unsubscribe.",
        )
        validator = A2PCampaignValidator()
        result = validator.validate(config)
        assert not result.passed
        assert "add_ai_disclosure_to_description" in result.required_actions

    def test_valid_config_passes(self):
        config = A2PCampaignConfig(
            campaign_id="C1",
            brand_name="Acme Health",
            campaign_type=A2PCampaignType.HEALTHCARE,
            use_case_description="AI-generated appointment reminders for patients",
            ai_generated=True,
            opt_out_message="Reply STOP to unsubscribe. Msg&data rates may apply.",
            regulated_content=True,
            privacy_policy_url="https://example.com/privacy",
            terms_and_conditions_url="https://example.com/terms",
        )
        validator = A2PCampaignValidator()
        result = validator.validate(config)
        assert result.passed

    def test_mixed_campaign_type_warned(self):
        config = A2PCampaignConfig(
            campaign_id="C2",
            brand_name="Test",
            campaign_type=A2PCampaignType.MIXED,
            use_case_description="AI notifications",
            opt_out_message="Reply STOP to unsubscribe.",
        )
        validator = A2PCampaignValidator()
        result = validator.validate(config)
        assert not result.passed
        assert "change_to_dedicated_campaign_type" in result.required_actions


class TestOptOutHandler:
    def test_stop_keyword_detected(self):
        handler = OptOutHandler()
        result = handler.process("STOP")
        assert result.is_opt_out
        assert "record_opt_out" in result.required_actions

    def test_unsubscribe_keyword_detected(self):
        handler = OptOutHandler()
        result = handler.process("UNSUBSCRIBE")
        assert result.is_opt_out

    def test_help_keyword_detected(self):
        handler = OptOutHandler()
        result = handler.process("HELP")
        assert result.is_help_request
        assert not result.is_opt_out

    def test_normal_message_passes(self):
        handler = OptOutHandler()
        result = handler.process("I need help with my account")
        assert not result.is_opt_out
        assert not result.is_help_request
        assert result.passed

    def test_case_insensitive_stop(self):
        handler = OptOutHandler()
        result = handler.process("stop")
        assert result.is_opt_out


class TestOmnichannelConsentStore:
    def test_record_and_retrieve_consent(self):
        store = OmnichannelConsentStore()
        store.record_consent("+15551234567", ConsentType.PRIOR_EXPRESS_WRITTEN, channel="voice")
        record = store.get_consent("+15551234567")
        assert record is not None
        assert record.consent_type == ConsentType.PRIOR_EXPRESS_WRITTEN
        assert record.channel == "voice"

    def test_opt_out_recorded(self):
        store = OmnichannelConsentStore()
        store.record_consent("+15551234567", ConsentType.PRIOR_EXPRESS_WRITTEN)
        store.record_opt_out("+15551234567")
        assert store.is_opted_out("+15551234567")

    def test_no_consent_returns_none(self):
        store = OmnichannelConsentStore()
        assert store.get_consent("+15559999999") is None

    def test_valid_for_transactional(self):
        store = OmnichannelConsentStore()
        store.record_consent("+15551234567", ConsentType.PRIOR_EXPRESS)
        record = store.get_consent("+15551234567")
        assert record.is_valid_for_transactional()
        assert not record.is_valid_for_ai_marketing()

    def test_voice_consent_bridges_to_sms_campaign(self):
        store = OmnichannelConsentStore()
        store.record_consent("+15551234567", ConsentType.PRIOR_EXPRESS_WRITTEN, channel="voice", campaign_id="C1")
        record = store.get_consent("+15551234567", campaign_id="C1")
        assert record.channel == "voice"
        assert record.is_valid_for_ai_marketing()


class TestSMSPIIScrubber:
    def test_url_phi_param_scrubbed(self):
        scrubber = SMSPIIScrubber()
        result = scrubber.scrub_text("Visit https://portal.example.com/appt?patient_id=12345&dob=04/15/85")
        assert "patient_id=12345" not in result.scrubbed_text
        assert "[REDACTED]" in result.scrubbed_text
        assert result.scrubbed

    def test_mrn_url_param_scrubbed(self):
        scrubber = SMSPIIScrubber()
        result = scrubber.scrub_text("https://health.example.com/record?mrn=9876543")
        assert "mrn=9876543" not in result.scrubbed_text

    def test_ssn_in_text_still_scrubbed(self):
        scrubber = SMSPIIScrubber()
        result = scrubber.scrub_text("SSN: 123-45-6789 see portal at https://example.com?ssn=123-45-6789")
        assert "123-45-6789" not in result.scrubbed_text

    def test_clean_sms_not_modified(self):
        scrubber = SMSPIIScrubber()
        result = scrubber.scrub_text("Your appointment is confirmed for Monday at 2pm.")
        assert not result.scrubbed
        assert result.replacements_made == 0


class TestTwilioSMSAdapter:
    def test_opted_out_message_fails_compliance(self):
        store = OmnichannelConsentStore()
        store.record_opt_out("+15551234567")
        adapter = TwilioSMSAdapter(from_number="+18005550100", consent_store=store)
        msg = adapter.build_message(to="+15551234567", body="Your appointment is confirmed.")
        assert not msg.compliance_passed

    def test_phi_url_params_scrubbed_in_body(self):
        adapter = TwilioSMSAdapter(from_number="+18005550100", scrub_phi=True)
        msg = adapter.build_message(
            to="+15551234567",
            body="Details: https://portal.example.com/case?patient_id=99999",
        )
        assert "patient_id=99999" not in msg.body

    def test_inbound_stop_records_opt_out(self):
        store = OmnichannelConsentStore()
        adapter = TwilioSMSAdapter(from_number="+18005550100", consent_store=store)
        result = adapter.process_inbound(from_number="+15551234567", body="STOP")
        assert result.is_opt_out
        assert store.is_opted_out("+15551234567")


class TestPostCallSMSBuilder:
    def test_builds_case_summary(self):
        builder = PostCallSMSBuilder(portal_base_url="https://portal.example.com/cases")
        msg = builder.build(
            to_agent="+15559999999",
            from_number="+18005550100",
            caller_number="+15554445678",
            session_id="sess_abc123",
            intent="billing_inquiry",
            turn_count=5,
            escalation_reason="low_confidence",
        )
        assert "5678" in msg.body  # last 4 of caller
        assert "billing_inquiry" in msg.body.lower() or "Billing Inquiry" in msg.body
        assert "sess_abc123" in msg.body
        assert msg.compliance_passed

    def test_phi_stripped_from_summary(self):
        builder = PostCallSMSBuilder(scrub_phi=True)
        msg = builder.build(
            to_agent="+15559999999",
            from_number="+18005550100",
            caller_number="+15554445678",
            session_id="sess123",
            summary_text="Patient SSN 123-45-6789 called about billing.",
        )
        assert "123-45-6789" not in msg.body


class TestFCCRevocation:
    @pytest.mark.parametrize("keyword", ["REVOKE", "revoke", "OPT OUT", "opt-out", "STOPALL"])
    def test_standardized_and_ctia_keywords(self, keyword):
        result = OptOutHandler().process(keyword)
        assert result.is_opt_out
        assert "honor_within_10_business_days" in result.required_actions

    def test_sentence_is_not_an_exact_keyword(self):
        result = OptOutHandler().process("please stop texting me")
        assert not result.is_opt_out

    def test_exclusive_website_ignores_reply_keyword(self):
        handler = OptOutHandler(
            exclusive_methods=(ExclusiveRevocationMethod.WEBSITE_OR_TELEPHONE,),
        )
        result = handler.process("STOP")
        assert not result.is_opt_out
        assert "revocation_not_exclusive_method" in result.required_actions

    def test_reply_text_exclusive_still_accepts_every_standardized_word(self):
        handler = OptOutHandler(exclusive_methods=("reply_text",))
        assert handler.process("UNSUBSCRIBE").is_opt_out

    def test_marketing_opt_out_does_not_block_informational(self):
        store = OmnichannelConsentStore()
        store.record_consent("+15551230000", ConsentType.PRIOR_EXPRESS, campaign_id="info")
        store.record_consent(
            "+15551230000", ConsentType.PRIOR_EXPRESS_WRITTEN, campaign_id="ads",
        )
        store.record_opt_out(
            "+15551230000", campaign_id="ads", category=MessageCategory.MARKETING,
        )
        assert store.blocks_message("+15551230000", "ads", "marketing")
        assert store.blocks_message("+15551230000", "other", "marketing")
        assert not store.blocks_message("+15551230000", "info", "transactional")
        policy = TCPAPolicy()
        info = store.get_consent("+15551230000", "info")
        result = policy.check(
            message_type="transactional",
            recipient_hour=10,
            consent=info,
            category_blocked=store.blocks_message("+15551230000", "info", "transactional"),
        )
        assert result.passed

    def test_informational_category_stays_narrow(self):
        store = OmnichannelConsentStore()
        store.record_consent("+15551230001", ConsentType.PRIOR_EXPRESS, campaign_id="info")
        store.record_opt_out(
            "+15551230001",
            campaign_id="info",
            category=MessageCategory.INFORMATIONAL,
            informational_category="appointments",
        )
        assert store.blocks_message(
            "+15551230001", "info", "transactional", informational_category="appointments",
        )
        assert not store.blocks_message(
            "+15551230001", "info", "transactional", informational_category="outages",
        )
        assert not store.blocks_message("+15551230001", "info", "marketing")

    def test_legacy_opt_out_still_suppresses_the_campaign_key(self):
        store = OmnichannelConsentStore()
        store.record_opt_out("+15551230002")
        assert store.is_opted_out("+15551230002")

    def test_ten_business_days_skips_weekends_and_caller_holidays(self):
        received = datetime.datetime(2026, 11, 27, 15, 0, tzinfo=datetime.timezone.utc)
        assert add_business_days(received).date() == datetime.date(2026, 12, 11)
        with_holiday = add_business_days(received, holidays={datetime.date(2026, 12, 1)})
        assert with_holiday.date() == datetime.date(2026, 12, 14)

    def test_unhonored_revocation_becomes_overdue_after_deadline(self):
        store = OmnichannelConsentStore()
        received = datetime.datetime(2026, 11, 27, 15, 0, tzinfo=datetime.timezone.utc)
        revocation = store.record_opt_out(
            "+15551230003", received_at=received, honor_immediately=False,
        )
        assert revocation.honor_by.startswith("2026-12-11T15:00:00")
        assert store.overdue_revocations(received) == []
        later = datetime.datetime(2026, 12, 11, 15, 0, 1, tzinfo=datetime.timezone.utc)
        assert store.overdue_revocations(later)[0].phone_number == "+15551230003"

    def test_backend_marketing_revocation_is_visible_to_a_new_store(self):
        class Backend:
            def __init__(self):
                self.data = {}

            def set(self, key, value):
                self.data[key] = value

            def get(self, key):
                return self.data.get(key)

        backend = Backend()
        OmnichannelConsentStore(backend).record_opt_out(
            "+15551230004", category=MessageCategory.MARKETING,
        )
        restored = OmnichannelConsentStore(backend)
        assert restored.blocks_message("+15551230004", message_type="marketing")
        assert not restored.blocks_message("+15551230004", message_type="transactional")


class TestA2PRegistrationAndOneWay:
    def _config(self, **overrides):
        values = dict(
            campaign_id="C1",
            brand_name="Acme",
            campaign_type=A2PCampaignType.TRANSACTIONAL,
            use_case_description="AI account alerts",
            opt_out_message="Reply STOP to unsubscribe.",
            privacy_policy_url="https://example.com/privacy",
            terms_and_conditions_url="https://example.com/terms",
        )
        values.update(overrides)
        return A2PCampaignConfig(**values)

    def test_urls_required_when_submission_date_is_absent(self):
        result = A2PCampaignValidator().validate(self._config(
            privacy_policy_url="", terms_and_conditions_url="",
        ))
        assert any("A2P-URL-01" in item for item in result.violations)

    def test_urls_not_required_on_or_before_cutoff(self):
        result = A2PCampaignValidator().validate(self._config(
            campaign_submitted_on="2026-06-30",
            privacy_policy_url="",
            terms_and_conditions_url="",
        ))
        assert result.passed

    def test_non_http_url_rejected(self):
        result = A2PCampaignValidator().validate(self._config(
            privacy_policy_url="javascript:alert(1)",
        ))
        assert any("A2P-URL-01" in item for item in result.violations)

    def test_one_way_text_requires_alternative(self):
        result = A2PCampaignValidator().validate(self._config(one_way_text=True))
        assert any("A2P-ONEWAY-01" in item for item in result.violations)

    def test_one_way_text_passes_with_disclosure_and_alternative(self):
        result = A2PCampaignValidator().validate(self._config(
            one_way_text=True,
            replies_unavailable_disclosure="Replies are unavailable on this number.",
            alternative_opt_out="https://example.com/opt-out",
            exclusive_revocation_methods=(ExclusiveRevocationMethod.WEBSITE_OR_TELEPHONE,),
            revocation_disclosure="Opt out at https://example.com/opt-out",
        ))
        assert result.passed

    def test_reply_only_exclusive_method_rejected_for_one_way(self):
        result = A2PCampaignValidator().validate(self._config(
            one_way_text=True,
            replies_unavailable_disclosure="Replies are unavailable.",
            alternative_opt_out="Call 1-800-555-0100",
            exclusive_revocation_methods=("reply_text",),
        ))
        assert any("A2P-ONEWAY-02" in item for item in result.violations)


class TestTwilioCategoryAndOneWay:
    def test_marketing_stop_does_not_suppress_informational_campaign(self):
        store = OmnichannelConsentStore()
        store.record_consent("+15551230005", ConsentType.PRIOR_EXPRESS, campaign_id="info")
        adapter = TwilioSMSAdapter(
            from_number="+18005550100",
            consent_store=store,
            campaign_config=A2PCampaignConfig(
                campaign_id="ads",
                brand_name="Acme",
                campaign_type=A2PCampaignType.MARKETING,
                use_case_description="AI offers",
                privacy_policy_url="https://example.com/privacy",
                terms_and_conditions_url="https://example.com/terms",
            ),
        )
        result = adapter.process_inbound("+15551230005", "REVOKE")
        assert result.is_opt_out
        assert result.revocation_scope == "marketing"
        info = TwilioSMSAdapter(from_number="+18005550100", consent_store=store)
        message = info.build_message(
            to="+15551230005",
            body="Your appointment is tomorrow.",
            message_type="transactional",
            recipient_hour=10,
            campaign_id="info",
        )
        assert message.compliance_passed
        marketing = adapter.build_message(
            to="+15551230005",
            body="Sale today",
            message_type="marketing",
            recipient_hour=10,
        )
        assert not marketing.compliance_passed

    def test_one_way_outbound_includes_alternative(self):
        store = OmnichannelConsentStore()
        store.record_consent("+15551230006", ConsentType.PRIOR_EXPRESS, campaign_id="alerts")
        adapter = TwilioSMSAdapter(
            consent_store=store,
            from_number="+18005550100",
            campaign_config=A2PCampaignConfig(
                campaign_id="alerts",
                brand_name="Acme",
                campaign_type=A2PCampaignType.TRANSACTIONAL,
                use_case_description="AI alerts",
                one_way_text=True,
                replies_unavailable_disclosure="Replies are unavailable.",
                alternative_opt_out="https://example.com/opt-out",
                privacy_policy_url="https://example.com/privacy",
                terms_and_conditions_url="https://example.com/terms",
            ),
        )
        message = adapter.build_message(
            to="+15551230006",
            body="Your code is 123456",
            recipient_hour=10,
        )
        assert "Replies are unavailable." in message.body
        assert "https://example.com/opt-out" in message.body
        assert message.compliance_passed
