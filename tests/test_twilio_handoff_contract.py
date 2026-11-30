"""Provider-free checks for the ConversationRelay end-message boundary."""
import json

from examples.handoff_contract import Receipt, ReceiptFixture
from voice_ai_governance.adapters.twilio import TwilioWarmTransferAdapter
from voice_ai_governance.pii import PIIScrubber
from voice_ai_governance.state import TransferStatus, WarmTransferStateManager


def test_missing_session_end_message_uses_wire_string():
    adapter = TwilioWarmTransferAdapter(default_reason_code="synthetic-fallback")
    frame = json.loads(json.dumps(adapter.build_end_session_message("unknown")))
    assert frame["type"] == "end"
    assert isinstance(frame["handoffData"], str)
    assert json.loads(frame["handoffData"]) == {"reasonCode": "synthetic-fallback"}


def test_end_message_does_not_complete_a_handoff():
    manager = WarmTransferStateManager(pii_scrubber=PIIScrubber())
    session = manager.create_session(call_sid="synthetic-call")
    fixture = ReceiptFixture(manager, session)
    adapter = TwilioWarmTransferAdapter(state_manager=manager)
    frame = json.loads(json.dumps(adapter.build_end_session_message(session)))
    assert frame["type"] == "end"
    assert isinstance(frame["handoffData"], str)
    assert json.loads(frame["handoffData"])["reasonCode"] == "warm_transfer"
    assert manager.get_state(session).status == TransferStatus.ACTIVE
    assert fixture.completions == 0

    # A synthetic host-confirmed connection, not an end/action callback or a
    # real provider event, completes the local handoff.
    receipt = Receipt(fixture.attempt_id, session, fixture.recipient, "connected")
    assert fixture.receive(receipt)
    assert not fixture.receive(receipt)
    assert fixture.completions == 1
    assert manager.get_state(session).status == TransferStatus.TRANSFERRED
