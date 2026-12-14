import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv(override=True)


@dataclass(frozen=True)
class Settings:
    deepgram_api_key: str
    groq_api_key: str
    cartesia_api_key: str
    groq_model: str
    cartesia_voice_id: str
    host: str
    port: int

    def missing_keys(self) -> list[str]:
        missing: list[str] = []
        if not self.deepgram_api_key or self.deepgram_api_key.startswith("your_"):
            missing.append("DEEPGRAM_API_KEY")
        if not self.groq_api_key or self.groq_api_key.startswith("your_"):
            missing.append("GROQ_API_KEY")
        if not self.cartesia_api_key or self.cartesia_api_key.startswith("your_"):
            missing.append("CARTESIA_API_KEY")
        return missing


def get_settings() -> Settings:
    load_dotenv(override=True)
    return Settings(
        deepgram_api_key=os.getenv("DEEPGRAM_API_KEY", "").strip(),
        groq_api_key=os.getenv("GROQ_API_KEY", "").strip(),
        cartesia_api_key=os.getenv("CARTESIA_API_KEY", "").strip(),
        groq_model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip(),
        cartesia_voice_id=os.getenv(
            "CARTESIA_VOICE_ID", "79a125e8-cd45-4c13-8a67-188112f4dd22"
        ).strip(),
        host=os.getenv("HOST", "0.0.0.0").strip(),
        port=int(os.getenv("PORT", "7860")),
    )
