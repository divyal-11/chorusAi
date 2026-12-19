import os
from pathlib import Path
from dotenv import load_dotenv
from pydantic import BaseModel, Field

BACKEND_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseModel):
    deepgram_api_key: str = ""
    groq_api_key: str = ""
    cartesia_api_key: str = ""
    sarvam_api_key: str = ""
    tavily_api_key: str = ""
    tts_provider: str = "edge"
    groq_model: str = "openai/gpt-oss-120b"
    cartesia_voice_id: str = "7e8cb11d-37af-476b-ab8f-25da99b18644"
    host: str = "0.0.0.0"
    port: int = Field(default=7860, ge=1, le=65535)
    allowed_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
    )

    def missing_keys(self) -> list[str]:
        missing: list[str] = []
        if not self.deepgram_api_key or self.deepgram_api_key.startswith("your_"):
            missing.append("DEEPGRAM_API_KEY")
        if not self.groq_api_key or self.groq_api_key.startswith("your_"):
            missing.append("GROQ_API_KEY")
        provider = self.tts_provider.strip().lower()
        if provider == "cartesia" and (
            not self.cartesia_api_key or self.cartesia_api_key.startswith("your_")
        ):
            missing.append("CARTESIA_API_KEY")
        elif provider == "sarvam" and (
            not self.sarvam_api_key or self.sarvam_api_key.startswith("your_")
        ):
            missing.append("SARVAM_API_KEY")
        return missing


def _parse_origins(raw: str) -> list[str]:
    items = [part.strip() for part in raw.split(",") if part.strip()]
    return items or ["http://localhost:5173", "http://127.0.0.1:5173"]


def get_settings() -> Settings:
    load_dotenv(dotenv_path=BACKEND_ENV_PATH, override=True)
    return Settings(
        deepgram_api_key=os.getenv("DEEPGRAM_API_KEY", "").strip(),
        groq_api_key=os.getenv("GROQ_API_KEY", "").strip(),
        cartesia_api_key=os.getenv("CARTESIA_API_KEY", "").strip(),
        sarvam_api_key=os.getenv("SARVAM_API_KEY", "").strip(),
        tavily_api_key=os.getenv("TAVILY_API_KEY", "").strip(),
        tts_provider=os.getenv("TTS_PROVIDER", "edge").strip().lower(),
        groq_model=os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip(),
        cartesia_voice_id=os.getenv(
            "CARTESIA_VOICE_ID", "7e8cb11d-37af-476b-ab8f-25da99b18644"
        ).strip(),
        host=os.getenv("HOST", "0.0.0.0").strip(),
        port=int(os.getenv("PORT", "7860")),
        allowed_origins=_parse_origins(os.getenv("ALLOWED_ORIGINS", "")),
    )
