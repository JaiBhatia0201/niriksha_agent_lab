from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


REPO_ROOT = Path(__file__).resolve().parent.parent


class SandboxSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(REPO_ROOT / ".env"), extra="ignore")

    LLM_BASE_URL: str = ""
    LLM_API_KEY: str = ""
    LLM_MODEL: str = "muse-glimmer-1.5-30b"

    RUNPOD_CONTEXT_WINDOW: int = 262144
    RUNPOD_SAFE_PROMPT_CHARS: int = 90000
    RUNPOD_DEFAULT_MAX_TOKENS: int = 32768
    RUNPOD_HARD_CAP_MAX_TOKENS: int = 32768
    RUNPOD_MAX_CONCURRENT_REQUESTS: int = 3
    RUNPOD_TIMEOUT_SECONDS: int = 300

    MAX_OUTER_ROUNDS: int = 3
    MAX_TOOL_STEPS_PER_ROUND: int = 10

    SANDBOX_DATA_DIR: Path = REPO_ROOT / "sandbox_data"
    STUDIO_HOST: str = "127.0.0.1"
    STUDIO_PORT: int = 8090

    @property
    def is_llm_configured(self) -> bool:
        return bool(
            self.LLM_BASE_URL.strip()
            and self.LLM_API_KEY.strip()
            and not self.LLM_API_KEY.startswith("rk_your_")
        )


@lru_cache
def get_settings() -> SandboxSettings:
    return SandboxSettings()
