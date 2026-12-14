import pytest

from app.personas import (
    DEFAULT_PERSONA_ID,
    PERSONAS,
    get_persona,
    list_persona_summaries,
)
from app.schemas import PersonaId


def test_all_four_personas_registered():
    assert len(PERSONAS) == 4
    assert DEFAULT_PERSONA_ID == PersonaId.NOVA


def test_personas_have_distinct_voices():
    voice_ids = [p.voice_id for p in PERSONAS.values()]
    assert len(set(voice_ids)) == len(PERSONAS)


def test_get_persona_case_insensitive():
    persona = get_persona("ATLAS")
    assert persona.id == PersonaId.ATLAS
    assert persona.name == "Atlas"


def test_get_persona_invalid_raises():
    with pytest.raises(ValueError):
        get_persona("nonexistent")


def test_list_persona_summaries_shape():
    summaries = list_persona_summaries()
    assert len(summaries) == 4
    assert {s.id for s in summaries} == {
        PersonaId.NOVA,
        PersonaId.ATLAS,
        PersonaId.SAGE,
        PersonaId.SPARK,
    }
