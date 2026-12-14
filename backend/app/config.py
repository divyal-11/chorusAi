import os
from dotenv import load_dotenv
from pydantic import BaseModel, Field


class Settings(BaseModel):
    deepgram_api_key: str = ""
    groq_api_key: str = ""
    cartesia_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    cartesia_voice_id: str = "79a125e8-cd45-4c13-8a67-188112f4dd22"
    host: str = "0.0.0.0"
    port: int = Field(default=7860, ge=1, le=65535)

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
