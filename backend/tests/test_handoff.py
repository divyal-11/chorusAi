from app.handoff import run_persona_handoff
from app.schemas import PersonaId


def test_persona_handoff_success():
    result = run_persona_handoff(
        current_persona=PersonaId.KABIR,
        target_persona="joe",
        reason="User wants backend debugging help",
        handoff_summary="FastAPI WebSocket disconnect issue",
    )
    assert result.success is True
    assert result.active_persona.id == PersonaId.JOE
    assert "Joe" in result.handoff_prompt
    assert "FastAPI WebSocket disconnect issue" in result.handoff_prompt
    assert result.error is None


def test_persona_handoff_rejects_same_persona():
    result = run_persona_handoff(
        current_persona=PersonaId.ARIA,
        target_persona="aria",
        reason="Already debating this idea",
    )
    assert result.success is False
    assert result.active_persona.id == PersonaId.ARIA
    assert result.error is not None


def test_persona_handoff_invalid_target_falls_back_cleanly():
    result = run_persona_handoff(
        current_persona=PersonaId.KABIR,
        target_persona="bogus_agent",
        reason="Switch requested",
    )
    assert result.success is False
    assert result.active_persona.id == PersonaId.KABIR
    assert result.error is not None


def test_persona_handoff_short_reason_falls_back():
    result = run_persona_handoff(
        current_persona=PersonaId.KABIR,
        target_persona="sam",
        reason="hi",
    )
    assert result.success is False
    assert result.active_persona.id == PersonaId.KABIR
    assert "Invalid handoff request" in (result.error or "")
