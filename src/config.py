from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class SandboxSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    SANDBOX_LLM_BASE_URL: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    SANDBOX_LLM_API_KEY: str = ""
    SANDBOX_LLM_MODEL: str = "gemini-2.5-flash"
    SANDBOX_BLOCK_RUNPOD: bool = True
    SANDBOX_MAX_INPUT_TOKENS: int = 5500
    SANDBOX_MAX_OUTPUT_TOKENS: int = 900
    SANDBOX_MAX_IMAGE_EDGE_PX: int = 1024
    SANDBOX_MAX_CONCURRENCY: int = 2
    SANDBOX_RPM_LIMIT: int = 15
    SANDBOX_DATA_DIR: Path = Path("sandbox_data")


@lru_cache
def get_settings() -> SandboxSettings:
    return SandboxSettings()