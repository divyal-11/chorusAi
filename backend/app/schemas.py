from enum import Enum
from typing import Any, Literal
from pydantic import BaseModel, Field


class PersonaId(str, Enum):
    NOVA = "nova"
    ATLAS = "atlas"
    SAGE = "sage"
    SPARK = "spark"


class PersonaConfig(BaseModel):
    id: PersonaId
    name: str = Field(..., min_length=2)
    role: str = Field(..., min_length=2)
    specialty: str = Field(..., min_length=5)
    voice_id: str = Field(..., min_length=8)
    accent_color: str = Field(..., pattern=r"^#[0-9a-fA-F]{6}$")
    greeting: str = Field(..., min_length=5)
    system_prompt: str = Field(..., min_length=20)


class TransferPersonaArgs(BaseModel):
    target_persona: PersonaId = Field(
        ..., description="Target persona ID: nova, atlas, sage, or spark"
    )
    reason: str = Field(
        ...,
        min_length=3,
        max_length=240,
        description="Short reason explaining why this persona is best suited",
    )
    handoff_summary: str = Field(
        default="",
        max_length=400,
        description="Brief context summary passed to the next persona",
    )


class PersonaSummary(BaseModel):
    id: PersonaId
    name: str
    role: str
    specialty: str
    accent_color: str


class PersonaSwitchedEvent(BaseModel):
    type: Literal["persona_switched"] = "persona_switched"
    persona: PersonaSummary
    previous_persona_id: PersonaId | None = None
    reason: str = ""


class LatencyEvent(BaseModel):
    type: Literal["latency_metric"] = "latency_metric"
    turn: int = Field(..., ge=1)
    response_ms: float = Field(..., ge=0.0)


class ClientSwitchPersonaData(BaseModel):
    persona_id: PersonaId


class HandoffResult(BaseModel):
    success: bool
    active_persona: PersonaSummary
    handoff_prompt: str
    error: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class RagQueryArgs(BaseModel):
    query: str = Field(..., min_length=2, max_length=400)
    top_k: int = Field(default=3, ge=1, le=5)


class KnowledgeChunk(BaseModel):
    doc_id: str
    title: str
    topic: str
    content: str
    distance: float = Field(..., ge=0.0)


class RagResult(BaseModel):
    query: str
    chunks: list[KnowledgeChunk]
    elapsed_ms: float = Field(..., ge=0.0)


class SentimentLabel(str, Enum):
    NEUTRAL = "neutral"
    HAPPY = "happy"
    CURIOUS = "curious"
    FRUSTRATED = "frustrated"
    URGENT = "urgent"


class SentimentResult(BaseModel):
    label: SentimentLabel
    confidence: float = Field(..., ge=0.0, le=1.0)
    tone_guidance: str
    source: Literal["audio_text_hybrid", "text_only"] = "audio_text_hybrid"


class SentimentUpdatedEvent(BaseModel):
    type: Literal["sentiment_updated"] = "sentiment_updated"
    sentiment: SentimentResult
