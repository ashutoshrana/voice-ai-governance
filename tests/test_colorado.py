"""Colorado ADMT and conversational-AI attestation checks."""

from voice_ai_governance.colorado import (
    ColoradoADMTVoicePolicy,
    ColoradoConversationalAIPolicy,
)


def _admt(**overrides):
    context = {
        "covered_admt": True,
        "consequential_decision": True,
        "decision_date": "2027-01-15",
        "point_of_interaction_notice": True,
        "record_retention_attested": True,
    }
    context.update(overrides)
    return context


def test_admt_before_applicability_date_is_not_scored():
    result = ColoradoADMTVoicePolicy().check(_admt(
        decision_date="2026-12-01",
        point_of_interaction_notice=False,
        record_retention_attested=False,
    ))
    assert result.passed
    assert result.audit_log["applicable"] is False


def test_admt_notice_retention_and_requested_review():
    policy = ColoradoADMTVoicePolicy()
    missing_notice = policy.check(_admt(point_of_interaction_notice=False))
    assert not missing_notice.passed
    assert any(v.rule_id == "CO-ADMT-1704-NOTICE" for v in missing_notice.violations)

    missing_retention = policy.check(_admt(record_retention_attested=False))
    assert any(v.rule_id == "CO-ADMT-1703-RETENTION" for v in missing_retention.violations)

    review = policy.check(_admt(human_review_requested=True, human_review_available=False))
    assert any(v.rule_id == "CO-ADMT-1705-REVIEW" for v in review.violations)
    ferpa = policy.check(_admt(
        human_review_requested=True,
        ferpa_process_satisfies_review=True,
        ferpa_process_satisfies_notice=True,
        point_of_interaction_notice=False,
    ))
    assert ferpa.passed


def test_adverse_explanation_is_pending_until_day_30():
    policy = ColoradoADMTVoicePolicy()
    pending = policy.check(_admt(
        adverse_outcome=True,
        as_of="2027-02-01",
    ))
    assert pending.passed
    assert pending.violations[0].severity.value == "warning"
    overdue = policy.check(_admt(
        adverse_outcome=True,
        as_of="2027-02-15",
    ))
    assert not overdue.passed
    assert overdue.violations[0].rule_id == "CO-ADMT-1704-ADVERSE"


def test_conversational_disclosure_cadence():
    policy = ColoradoConversationalAIPolicy()
    before = policy.check({
        "conversational_ai_service": True,
        "interaction_date": "2026-12-03",
        "first_interaction_of_day": True,
    })
    assert before.passed
    assert before.audit_log["minor_duties_evaluated"] is False

    missing = policy.check({
        "conversational_ai_service": True,
        "interaction_date": "2027-01-02",
        "first_interaction_of_day": True,
        "audio_only": True,
    })
    assert not missing.passed
    assert {v.rule_id for v in missing.violations} >= {
        "CO-CAI-1708-START",
        "CO-CAI-1708-CADENCE",
    }

    audible = policy.check({
        "conversational_ai_service": True,
        "interaction_date": "2027-01-02",
        "first_interaction_of_day": True,
        "audio_only": True,
        "audible_ai_disclosure": True,
        "ai_disclosed_at_interaction_start": True,
        "hours_since_ai_disclosure": 1,
    })
    assert audible.passed
