"""Exercise the helper against an installed Pipecat 1.x SDK.

Run separately from pytest:
  python scripts/qualify_pipecat.py

Requires the pipecat extra. This checks imports and frame/turn objects only.
It does not open a transport, place a call, or download a model.
"""

from __future__ import annotations

import importlib
import json
import sys
from importlib.metadata import version
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from voice_ai_governance.adapters.pipecat import PipecatGovernanceAdapter


def qualify() -> dict:
    pipecat_version = version("pipecat-ai")
    pillow_version = version("Pillow")
    assert pipecat_version.split(".")[0] == "1"
    assert int(pillow_version.split(".")[0]) >= 13

    from pipecat.frames.frames import TranscriptionFrame
    from pipecat.pipeline.pipeline import Pipeline
    from pipecat.processors.aggregators.llm_context import LLMContext
    from pipecat.processors.aggregators.llm_response_universal import UserTurnStoppedMessage

    assert Pipeline is not None
    assert LLMContext() is not None
    for removed in (
        "pipecat.processors.transcript_processor",
        "pipecat.processors.aggregators.openai_llm_context",
    ):
        try:
            importlib.import_module(removed)
        except ModuleNotFoundError:
            continue
        raise AssertionError(f"{removed} is still importable")

    frame = TranscriptionFrame(text="SSN 123-45-6789", user_id="caller", timestamp="t")
    message = UserTurnStoppedMessage(content="SSN 123-45-6789", timestamp="t")
    adapter = PipecatGovernanceAdapter()
    assert "123-45-6789" not in adapter.scrub_event_text(frame)
    assert "123-45-6789" not in adapter.scrub_event_text(message)
    return {
        "pipecat_ai": pipecat_version,
        "pillow": pillow_version,
        "python": sys.version.split()[0],
        "llm_context": True,
        "transcription_frame": True,
        "transcript_processor_removed": True,
        "openai_context_removed": True,
        "live_call_verified": False,
    }


if __name__ == "__main__":
    print(json.dumps(qualify(), indent=2))
