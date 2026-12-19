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
    assert DEFAULT_PERSONA_ID == PersonaId.KABIR
    assert PERSONAS[PersonaId.KABIR].language == "hi"
    for pid in (PersonaId.ARIA, PersonaId.JOE, PersonaId.SAM):
        assert PERSONAS[pid].language == "en"


def test_personas_have_distinct_voices():
    voice_ids = [p.voice_id for p in PERSONAS.values()]
    assert len(set(voice_ids)) == len(PERSONAS)


def test_get_persona_case_insensitive():
    persona = get_persona("JOE")
    assert persona.id == PersonaId.JOE
    assert persona.name == "Joe"


def test_get_persona_invalid_raises():
    with pytest.raises(ValueError):
        get_persona("nonexistent")


def test_list_persona_summaries_shape():
    summaries = list_persona_summaries()
    assert len(summaries) == 4
    assert {s.id for s in summaries} == {
        PersonaId.KABIR,
        PersonaId.ARIA,
        PersonaId.JOE,
        PersonaId.SAM,
    }
