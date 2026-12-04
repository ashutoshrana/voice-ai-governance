"""Caller-attested Colorado voice checks.

SB26-189 (ADMT in consequential decisions) and the disclosure duties in
HB26-1263 (conversational AI) are implemented as metadata checks. They do not
decide coverage, exceptions, commercial reasonableness, or legal compliance.

The Attorney General adopted ADMT and chatbot rules on 19 November 2026. The
Department of Law's rulemaking page, reviewed 3 December 2026, said those rules
were still awaiting the Attorney General's opinion and Secretary of State
publication, after which they become final twenty days later. This module does
not encode that unpublished rule text.

Minor-safety operations, suicide and self-harm protocols, age-estimation
methods, and the annual Attorney General report in HB26-1263 are not evaluated.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from voice_ai_governance.compliance import (
    ComplianceCheckResult,
    CompliancePolicy,
    ComplianceViolation,
    ViolationSeverity,
)
from voice_ai_governance.regulatory_timeline import (
    STATUS_AS_OF,
    OBLIGATIONS,
    parse_iso_date,
)

__all__ = [
    "ColoradoADMTVoicePolicy",
    "ColoradoConversationalAIPolicy",
]


def _within_three_hours(hours: Any) -> bool:
    return isinstance(hours, (int, float)) and not isinstance(hours, bool) and hours <= 3


class ColoradoADMTVoicePolicy(CompliancePolicy):
    """Point-of-interaction and adverse-decision attestations for covered ADMT.

    In scope only when the caller sets both ``covered_admt`` and
    ``consequential_decision``. A ``decision_date`` before 1 January 2027 is
    outside SB26-189's applicability sentence. A missing date does not skip
    the check once those two flags are set.

    ``point_of_interaction_notice`` covers either the direct notice or the
    statute's prominent public notice. ``ferpa_process_satisfies_notice`` and
    ``ferpa_process_satisfies_review`` record the education-record carve-outs;
    they are attestations, not a FERPA audit. Human review is checked when
    ``human_review_requested`` is true. Record retention is an attestation that
    deployer records will be kept at least three years (C.R.S. 6-1-1703).
    """

    def __init__(self, *, block_on_violation: bool = True):
        self.block_on_violation = block_on_violation
        self._applies_from = OBLIGATIONS["colorado-sb26-189"].applies_from

    @property
    def regulation_name(self) -> str:
        return "Colorado ADMT"

    def check(self, context: Dict[str, Any]) -> ComplianceCheckResult:
        violations: List[ComplianceViolation] = []
        required_actions: List[str] = []
        decision_date = parse_iso_date(context.get("decision_date"))
        in_scope = (
            context.get("covered_admt") is True
            and context.get("consequential_decision") is True
            and (decision_date is None or decision_date >= self._applies_from)
        )
        if not in_scope:
            return ComplianceCheckResult(
                passed=True,
                audit_log=self._audit(context, decision_date, applicable=False),
            )

        if (
            context.get("ferpa_process_satisfies_notice") is not True
            and context.get("point_of_interaction_notice") is not True
        ):
            violations.append(ComplianceViolation(
                regulation="Colorado ADMT",
                rule_id="CO-ADMT-1704-NOTICE",
                description=(
                    "Covered ADMT consequential decision lacks a point-of-interaction "
                    "or prominent public notice attestation"
                ),
                severity=ViolationSeverity.VIOLATION,
                recommended_action="Provide the ADMT notice before the decision",
            ))
            required_actions.append("provide_point_of_interaction_notice")

        if context.get("adverse_outcome") is True and context.get("adverse_explanation_provided") is not True:
            as_of = parse_iso_date(context.get("as_of")) or date.today()
            overdue = decision_date is None or as_of > decision_date + timedelta(days=30)
            violations.append(ComplianceViolation(
                regulation="Colorado ADMT",
                rule_id="CO-ADMT-1704-ADVERSE",
                description=(
                    "Adverse consequential decision lacks the plain-language explanation "
                    "due within 30 calendar days"
                ),
                severity=ViolationSeverity.VIOLATION if overdue else ViolationSeverity.WARNING,
                recommended_action="Provide the adverse-outcome explanation within 30 days",
            ))
            required_actions.append("provide_adverse_outcome_explanation")

        if (
            context.get("human_review_requested") is True
            and context.get("ferpa_process_satisfies_review") is not True
            and context.get("human_review_available") is not True
        ):
            violations.append(ComplianceViolation(
                regulation="Colorado ADMT",
                rule_id="CO-ADMT-1705-REVIEW",
                description=(
                    "Human review was requested and no review attestation is present"
                ),
                severity=ViolationSeverity.VIOLATION,
                recommended_action="Offer human review and reconsideration of the decision",
            ))
            required_actions.append("provide_human_review")

        if context.get("record_retention_attested") is not True:
            violations.append(ComplianceViolation(
                regulation="Colorado ADMT",
                rule_id="CO-ADMT-1703-RETENTION",
                description=(
                    "Deployer record-retention attestation is missing for a covered "
                    "consequential decision"
                ),
                severity=ViolationSeverity.VIOLATION,
                recommended_action="Retain compliance records for at least three years",
            ))
            required_actions.append("retain_admt_records")

        passed = not any(
            v.severity == ViolationSeverity.CRITICAL
            or (self.block_on_violation and v.severity == ViolationSeverity.VIOLATION)
            for v in violations
        )
        return ComplianceCheckResult(
            passed=passed,
            violations=violations,
            required_actions=required_actions,
            audit_log=self._audit(context, decision_date, applicable=True),
        )

    def _audit(
        self, context: Dict[str, Any], decision_date: Optional[date], *, applicable: bool,
    ) -> Dict[str, Any]:
        return {
            "regulation": "Colorado ADMT",
            "status_as_of": STATUS_AS_OF.isoformat(),
            "applies_from": self._applies_from.isoformat(),
            "applicable": applicable,
            "decision_date": decision_date.isoformat() if decision_date else None,
            "source": OBLIGATIONS["colorado-sb26-189"].source,
            "rules_encoded": False,
            "context_keys_checked": list(context.keys()),
        }

    def on_violation(self, violation: ComplianceViolation) -> None:
        return None


class ColoradoConversationalAIPolicy(CompliancePolicy):
    """Disclosure-cadence attestation for a public conversational AI service.

    Checks the HB26-1263 consumer disclosure timing: the first interaction of
    the day, and a repeat at least every three hours unless the disclosure is
    persistent. An audio-only session must carry an audible disclosure because
    a screen disclaimer is not available. Other chatbot duties are listed in
    the module docstring and are not scored here.
    """

    def __init__(self, *, block_on_violation: bool = True):
        self.block_on_violation = block_on_violation
        self._applies_from = OBLIGATIONS["colorado-hb26-1263-disclosure"].applies_from

    @property
    def regulation_name(self) -> str:
        return "Colorado conversational AI"

    def check(self, context: Dict[str, Any]) -> ComplianceCheckResult:
        interaction_date = parse_iso_date(context.get("interaction_date")) or date.today()
        in_scope = (
            context.get("conversational_ai_service") is True
            and interaction_date >= self._applies_from
        )
        audit = {
            "regulation": "Colorado conversational AI",
            "status_as_of": STATUS_AS_OF.isoformat(),
            "applies_from": self._applies_from.isoformat(),
            "applicable": in_scope,
            "interaction_date": interaction_date.isoformat(),
            "minor_duties_evaluated": False,
            "source": OBLIGATIONS["colorado-hb26-1263-disclosure"].source,
        }
        if not in_scope:
            return ComplianceCheckResult(passed=True, audit_log=audit)

        violations: List[ComplianceViolation] = []
        required_actions: List[str] = []
        persistent = context.get("persistent_ai_disclosure") is True
        audible = context.get("audible_ai_disclosure") is True
        audio_only = context.get("audio_only") is True
        disclosed_start = context.get("ai_disclosed_at_interaction_start") is True
        recent_disclosure = _within_three_hours(context.get("hours_since_ai_disclosure"))

        start_ok = audible if audio_only else (persistent or disclosed_start)
        if context.get("first_interaction_of_day") is True and not start_ok:
            violations.append(ComplianceViolation(
                regulation="Colorado conversational AI",
                rule_id="CO-CAI-1708-START",
                description=(
                    "First interaction of the day lacks an AI disclosure attestation"
                ),
                severity=ViolationSeverity.VIOLATION,
                recommended_action="Disclose that the caller is speaking with AI at the start of the day's first interaction",
            ))
            required_actions.append("disclose_ai_at_first_interaction")

        cadence_ok = persistent or recent_disclosure
        if audio_only:
            cadence_ok = audible and (persistent or recent_disclosure)
        if not cadence_ok:
            violations.append(ComplianceViolation(
                regulation="Colorado conversational AI",
                rule_id="CO-CAI-1708-CADENCE",
                description=(
                    "Conversational AI disclosure is not persistent and is not attested "
                    "within the three-hour interval"
                ),
                severity=ViolationSeverity.VIOLATION,
                recommended_action="Repeat the AI disclosure at least every three hours or keep it persistent",
            ))
            required_actions.append("refresh_ai_disclosure")

        passed = not any(
            self.block_on_violation and v.severity == ViolationSeverity.VIOLATION
            for v in violations
        )
        return ComplianceCheckResult(
            passed=passed,
            violations=violations,
            required_actions=required_actions,
            audit_log=audit,
        )

    def on_violation(self, violation: ComplianceViolation) -> None:
        return None
