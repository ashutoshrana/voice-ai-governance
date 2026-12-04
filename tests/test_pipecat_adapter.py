"""Duck-typed Pipecat 1.x event helpers. The installed SDK is qualified separately."""

from types import SimpleNamespace

from voice_ai_governance.adapters.pipecat import PipecatGovernanceAdapter


def test_transcription_frame_and_turn_message_text():
    adapter = PipecatGovernanceAdapter()
    frame = SimpleNamespace(text="Account 123-45-6789")
    turn = SimpleNamespace(content="Account 123-45-6789", timestamp="t")
    realtime_turn = SimpleNamespace(content=None, timestamp="t")
    assert "123-45-6789" not in adapter.scrub_event_text(frame)
    assert "123-45-6789" not in adapter.scrub_event_text(turn)
    assert adapter.scrub_event_text(realtime_turn) is None
