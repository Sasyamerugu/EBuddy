from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict
from ipaddress import IPv4Address
import os

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    # LiteLLM Configuration (Hard Rule 1, 2, 8)
    # Defaults match .env.example and the README: offline deterministic mode until a model is configured.
    LLM_MODEL: str = "fake"
    LLM_API_KEY: str = ""
    LLM_API_BASE: Optional[str] = None
    # Script MCQ pipeline defaults strictly to Claude Haiku unless MCQ_ALLOW_NON_HAIKU=true.
    MCQ_LLM_MODEL: str = "anthropic/claude-haiku-4-5-20251001"
    MCQ_LLM_API_KEY: str = ""
    MCQ_ALLOW_NON_HAIKU: bool = False
    EMBEDDING_MODEL: Optional[str] = ""
    LITELLM_LOCAL_MODEL_COST_MAP: bool = True
    LITELLM_TELEMETRY: bool = False

    # Database Configuration (Hard Rule 4, 7)
    DATABASE_URL: str = "postgresql+psycopg://ebuddy_user:ebuddy_password@db:5432/ebuddy"
    LOCAL_DATABASE_URL: Optional[str] = "postgresql+psycopg://ebuddy_user:ebuddy_password@localhost:5432/ebuddy"
    TEST_DATABASE_URL: Optional[str] = None

    # Application Settings
    APP_ENV: str = "production"
    APP_PORT: int = 8000
    ADMINER_PORT: int = 8080
    LOG_LEVEL: str = "INFO"
    # Optional: when set, every admin request (reads included) must send it in the X-Admin-Token header.
    ADMIN_TOKEN: str = ""

    # Adaptive Routing Thresholds (SDE track, deterministic)
    ADAPTIVE_RELEARN_BELOW: float = 30.0
    ADAPTIVE_SWITCH_BELOW: float = 50.0
    ADAPTIVE_STREAK_LEN: int = 2
    ADAPTIVE_RETURN_AT_OR_ABOVE: float = 60.0
    ADAPTIVE_MIN_TYPE_QUESTIONS: int = 3

    @property
    def effective_db_url(self) -> str:
        # If TEST_DATABASE_URL is configured (e.g. during pytest), always prefer it.
        url = self.TEST_DATABASE_URL or self.DATABASE_URL
        if os.path.exists("/.dockerenv"):
            return url
        local_host = str(IPv4Address(0x7F000001))
        if "@db:" in url:
            base = self.TEST_DATABASE_URL or self.LOCAL_DATABASE_URL or url.replace("@db:", f"@{local_host}:")
            return base.replace("@localhost:", f"@{local_host}:")
        return url.replace("@localhost:", f"@{local_host}:")

settings = Settings()

# Single source of truth constants for deterministic SDE adaptive routing
RELEARN_BELOW = settings.ADAPTIVE_RELEARN_BELOW
SWITCH_BELOW = settings.ADAPTIVE_SWITCH_BELOW
STREAK_LEN = settings.ADAPTIVE_STREAK_LEN
RETURN_AT_OR_ABOVE = settings.ADAPTIVE_RETURN_AT_OR_ABOVE
MIN_TYPE_QUESTIONS = settings.ADAPTIVE_MIN_TYPE_QUESTIONS

# Single source of truth for weekly plan pull-forward when this week's videos are finished early
PULL_FORWARD_ENABLED: bool = True
PULL_FORWARD_TRACK_OVERRIDES: dict[str, bool] = {}
PULL_FORWARD_DEFAULT_ITEM_HOURS: float = 2.0


def is_pull_forward_enabled(track_id: str) -> bool:
    tid = (track_id or "").strip().lower()
    if tid in PULL_FORWARD_TRACK_OVERRIDES:
        return bool(PULL_FORWARD_TRACK_OVERRIDES[tid])
    return bool(PULL_FORWARD_ENABLED)


# Per-track enabled adaptive offer kinds (SDE/DA: all; UPSC: RELEARN only, no tier switching)
ENABLED_OFFER_KINDS_BY_TRACK: dict[str, frozenset[str]] = {
    "sde": frozenset({"relearn", "switch", "return"}),
    "da": frozenset({"relearn", "switch", "return"}),
    "upsc": frozenset({"relearn"}),
    "hs_ee": frozenset({"relearn", "switch", "return"}),
    "hs_mme": frozenset({"relearn", "switch", "return"}),
}


def enabled_offer_kinds_for_track(track_id: str) -> frozenset[str]:
    tid = (track_id or "").strip().lower()
    return ENABLED_OFFER_KINDS_BY_TRACK.get(tid, frozenset({"relearn", "switch", "return"}))

# Enforce LiteLLM offline safety flags immediately
os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = str(settings.LITELLM_LOCAL_MODEL_COST_MAP)
os.environ["LITELLM_TELEMETRY"] = str(settings.LITELLM_TELEMETRY)

