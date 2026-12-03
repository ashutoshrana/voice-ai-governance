"""Dated obligation register used by the voice policies."""

from datetime import date

from voice_ai_governance.regulatory_timeline import (
    OBLIGATIONS,
    STATUS_AS_OF,
    obligation_applies,
)


def test_status_date_and_verified_obligations():
    assert STATUS_AS_OF == date(2026, 12, 3)
    assert OBLIGATIONS["fcc-26-67"].applies_from == date(2026, 11, 25)
    assert OBLIGATIONS["eu-ai-act-annex-iii"].applies_from == date(2027, 12, 2)
    assert OBLIGATIONS["eu-ai-act-annex-i"].applies_from == date(2028, 8, 2)
    assert OBLIGATIONS["colorado-sb26-189"].applies_from == date(2027, 1, 1)
    assert obligation_applies("fcc-26-67", date(2026, 11, 25))
    assert not obligation_applies("fcc-26-67", date(2026, 11, 24))
    assert "91 FR 67214" in OBLIGATIONS["fcc-26-67"].summary
