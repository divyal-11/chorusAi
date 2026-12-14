from app.agent_graph import run_persona_handoff
from app.schemas import PersonaId


def test_langgraph_handoff_success():
    result = run_persona_handoff(
        current_persona=PersonaId.NOVA,
        target_persona="atlas",
        reason="User wants backend debugging help",
        handoff_summary="FastAPI WebSocket disconnect issue",
    )
    assert result.success is True
    assert result.active_persona.id == PersonaId.ATLAS
    assert "Atlas" in result.handoff_prompt
    assert "FastAPI WebSocket disconnect issue" in result.handoff_prompt
    assert result.error is None


def test_langgraph_handoff_rejects_same_persona():
    result = run_persona_handoff(
        current_persona=PersonaId.SAGE,
        target_persona="sage",
        reason="Already talking about interviews",
    )
    assert result.success is False
    assert result.active_persona.id == PersonaId.SAGE
    assert result.error is not None


def test_langgraph_handoff_invalid_target_falls_back_cleanly():
    result = run_persona_handoff(
        current_persona=PersonaId.NOVA,
        target_persona="bogus_agent",
        reason="Switch requested",
    )
    assert result.success is False
    assert result.active_persona.id == PersonaId.NOVA
    assert result.error is not None


def test_langgraph_handoff_short_reason_falls_back():
    result = run_persona_handoff(
        current_persona=PersonaId.NOVA,
        target_persona="spark",
        reason="hi",
    )
    assert result.success is False
    assert result.active_persona.id == PersonaId.NOVA
    assert "Invalid handoff request" in (result.error or "")
