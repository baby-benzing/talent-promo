"""Configuration for the Talent Promo API."""

import logging
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

# Find project root by looking for .env file
CURRENT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = CURRENT_DIR.parent.parent  # apps/api -> apps -> project root

# Look for .env in multiple locations
ENV_LOCATIONS = [
    PROJECT_ROOT / ".env",  # Project root
    CURRENT_DIR / ".env",  # apps/api/
    Path.cwd() / ".env",  # Current working directory
]

# Find the first .env that exists
ENV_FILE = None
for env_path in ENV_LOCATIONS:
    if env_path.exists():
        ENV_FILE = env_path
        break


class Settings(BaseSettings):
    """Application settings with environment variable support."""

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE) if ENV_FILE else ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # OpenAI Configuration
    openai_api_key: str
    openai_model: str = "gpt-5-mini"  # Default model for the legacy /analyze path
    openai_timeout: int = 60

    # Anthropic Configuration (for the resume diff-review revision flow)
    anthropic_api_key: str = ""  # Optional: required for /resume/review-feedback revisions
    anthropic_model: str = "claude-sonnet-4-6"
    allow_local_revision_fallback: bool = False  # If true, revisions work offline w/o Anthropic

    # Tavily Configuration (for deep research)
    tavily_api_key: str = ""  # Optional: Only required for deep research

    # Exa.ai Configuration (for LinkedIn and web search)
    exa_api_key: str = ""  # Optional: Required for LinkedIn profile research

    # Deep Research Configuration
    max_research_queries: int = 25  # Maximum search queries per research session
    max_research_iterations: int = 3  # Maximum reflection/improvement iterations
    # Models for the deep-research (resume tailoring) pipeline. Kept distinct from
    # openai_model (which governs only the legacy /analyze path) because the deep pipeline
    # passes a temperature param that some newer models reject.
    deep_research_model: str = "gpt-4o"  # research + synthesis
    deep_report_model: str = "gpt-4o-mini"  # report + resume drafting

    # Temporal Configuration
    temporal_address: str = "localhost:7233"  # Temporal server address
    temporal_namespace: str = "default"  # Temporal namespace
    temporal_task_queue: str = "research-task-queue"  # Task queue for research workflows

    # Logging
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    settings = Settings()  # type: ignore[call-arg]

    # Configure logging
    logging.basicConfig(
        level=getattr(logging, settings.log_level),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    if ENV_FILE:
        logger.info(f"Loaded config from: {ENV_FILE}")
    else:
        logger.warning("No .env file found, using environment variables only")

    logger.info(f"Settings loaded: model={settings.openai_model}")

    return settings
