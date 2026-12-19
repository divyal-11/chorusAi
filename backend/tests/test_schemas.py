import pytest
from pydantic import ValidationError

from app.config import Settings
from app.schemas import (
    ClientSwitchPersonaData,
    LatencyEvent,
    PersonaConfig,
    PersonaId,
    TransferPersonaArgs,
)


def test_transfer_args_valid():
    args = TransferPersonaArgs(
        target_persona=PersonaId.JOE,
        reason="User asked about FastAPI architecture",
        handoff_summary="Discussing backend APIs",
    )
    assert args.target_persona == PersonaId.JOE
    assert args.handoff_summary == "Discussing backend APIs"


def test_transfer_args_rejects_unknown_persona():
    with pytest.raises(ValidationError):
        TransferPersonaArgs(
            target_persona="unknown_agent",  # type: ignore[arg-type]
            reason="Valid reason text",
        )


def test_transfer_args_rejects_short_reason():
    with pytest.raises(ValidationError):
        TransferPersonaArgs(target_persona=PersonaId.ARIA, reason="no")


def test_persona_config_validates_hex_color():
    with pytest.raises(ValidationError):
        PersonaConfig(
            id=PersonaId.KABIR,
            name="Kabir",
            role="Hinglish Dost",
            specialty="General assistant routing",
            voice_id="12345678-abcd",
            accent_color="blue",
            greeting="Arre bhai hello!",
            system_prompt="You are a helpful voice assistant for testing.",
        )


def test_client_switch_persona_parses_enum():
    payload = ClientSwitchPersonaData(persona_id="sam")  # type: ignore[arg-type]
    assert payload.persona_id == PersonaId.SAM


def test_latency_event_rejects_negative_ms():
    with pytest.raises(ValidationError):
        LatencyEvent(turn=1, response_ms=-5.0)


def test_settings_missing_keys_detection():
    empty = Settings()
    assert empty.missing_keys() == [
        "DEEPGRAM_API_KEY",
        "GROQ_API_KEY",
    ]
    cartesia_empty = Settings(tts_provider="cartesia")
    assert cartesia_empty.missing_keys() == [
        "DEEPGRAM_API_KEY",
        "GROQ_API_KEY",
        "CARTESIA_API_KEY",
    ]
    sarvam_empty = Settings(tts_provider="sarvam")
    assert sarvam_empty.missing_keys() == [
        "DEEPGRAM_API_KEY",
        "GROQ_API_KEY",
        "SARVAM_API_KEY",
    ]
    configured = Settings(
        deepgram_api_key="dg_live_key",
        groq_api_key="gsk_live_key",
        cartesia_api_key="cart_live_key",
    )
    assert configured.missing_keys() == []
