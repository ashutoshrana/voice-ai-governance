"""
Pipecat governance adapter for voice-ai-governance.

Integrates compliance enforcement, PII scrubbing, and warm transfer
state management into Pipecat (pipecat-ai) voice AI pipelines.

Pipecat has 4,200+ GitHub stars and has zero compliance enforcement —
this adapter fills that gap for enterprise deployments in regulated industries.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from voice_ai_governance.compliance import ComplianceCheckResult, CompliancePolicy
from voice_ai_governance.escalation import (
    ConfidenceGatedEscalationPolicy,
    EscalationResult,
)
from voice_ai_governance.pii import PIIScrubber
from voice_ai_governance.state import WarmTransferStateManager


class PipecatGovernanceAdapter:
    """
    Governance middleware adapter for Pipecat voice AI pipelines.

    Wraps Pipecat frame processors with:
    - Pre-turn compliance checking
    - PII scrubbing on transcript frames
    - Confidence-gated escalation evaluation
    - Warm transfer state synchronization

    Pipecat 1.x replaced provider-specific contexts with ``LLMContext`` and
    removed ``TranscriptProcessor``. Final user text arrives on
    ``on_user_turn_stopped`` as ``UserTurnStoppedMessage.content``.
    ``TranscriptionFrame.text`` still exists for a single transcript frame.
    This helper does not import Pipecat; pass either object to
    ``text_from_event``. Removed 0.x parameters are silently ignored by
    Pipecat itself, so this adapter does not set them.

    Example:
        from pipecat.frames.frames import TranscriptionFrame
        from pipecat.processors.aggregators.llm_context import LLMContext

        adapter = PipecatGovernanceAdapter(
            compliance_policies=[HIPAAVoicePolicy(), EUAIActVoicePolicy()],
            escalation_policy=ConfidenceGatedEscalationPolicy(thresholds=[...]),
            state_manager=WarmTransferStateManager(redis_client=r),
        )
        context = LLMContext(messages=[])
        frame = TranscriptionFrame(text="hello", user_id="caller", timestamp="t")
        scrubbed = adapter.scrub_event_text(frame)

    Install ``voice-ai-governance[pipecat]`` (pipecat-ai>=1.17,<2 and
    Pillow>=13,<14). Qualified against pipecat-ai 1.17.0. Python 3.11+ is
    required. The 1.0 migration guide also describes a 3.14 ceiling; the
    1.17.0 package metadata does not state an upper bound.
    """

    def __init__(
        self,
        compliance_policies: Optional[List[CompliancePolicy]] = None,
        escalation_policy: Optional[ConfidenceGatedEscalationPolicy] = None,
        state_manager: Optional[WarmTransferStateManager] = None,
        pii_scrubber: Optional[PIIScrubber] = None,
        on_warm_transfer: Optional[Callable[[str, Dict[str, Any]], None]] = None,
    ):
        self.compliance_policies = compliance_policies or []
        self.escalation_policy = escalation_policy
        self.state_manager = state_manager or WarmTransferStateManager()
        self.pii_scrubber = pii_scrubber or PIIScrubber()
        self.on_warm_transfer = on_warm_transfer

    def check_compliance(
        self,
        context: Dict[str, Any],
    ) -> ComplianceCheckResult:
        """Run all compliance policies against the current context."""
        all_violations = []
        all_actions = []
        all_audit = {}

        for policy in self.compliance_policies:
            result = policy.check(context)
            all_violations.extend(result.violations)
            all_actions.extend(result.required_actions)
            all_audit.update(result.audit_log)
            for v in result.violations:
                policy.on_violation(v)

        passed = not any(True for v in all_violations if v.severity.value == "critical")
        from voice_ai_governance.compliance import ComplianceCheckResult
        return ComplianceCheckResult(
            passed=passed,
            violations=all_violations,
            required_actions=list(set(all_actions)),
            audit_log=all_audit,
        )

    def evaluate_escalation(
        self,
        confidence_score: float,
        context: Dict[str, Any],
        additional_signals: Optional[Dict[str, float]] = None,
    ) -> Optional[EscalationResult]:
        """Evaluate confidence-gated escalation. Returns result if escalation triggered."""
        if not self.escalation_policy:
            return None
        result = self.escalation_policy.evaluate(
            confidence_score, context, additional_signals
        )
        return result if result.triggered else None

    def scrub_transcript(self, transcript: str) -> str:
        """Scrub PII from a voice transcript before logging or transfer."""
        return self.pii_scrubber.scrub_text(transcript).scrubbed_text

    def text_from_event(self, event: Any) -> Optional[str]:
        """Read text from a TranscriptionFrame or a user-turn message.

        ``TranscriptionFrame`` exposes ``text``. Pipecat 1.x turn events expose
        ``content``, which is ``None`` for some realtime turn-stop messages.
        """
        text = getattr(event, "text", None)
        if isinstance(text, str):
            return text
        content = getattr(event, "content", None)
        if isinstance(content, str):
            return content
        return None

    def scrub_event_text(self, event: Any) -> Optional[str]:
        """Scrub transcript text carried by a Pipecat frame or turn message."""
        text = self.text_from_event(event)
        if text is None:
            return None
        return self.scrub_transcript(text)

    def build_transfer_context(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Build Pipecat-compatible warm transfer context dictionary."""
        payload = self.state_manager.build_handoff_payload(
            session_id, reason="governance_escalation", scrub_pii=True
        )
        if not payload:
            return None
        return payload.to_dict()
