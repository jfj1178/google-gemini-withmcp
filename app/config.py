from __future__ import annotations

from pathlib import Path
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application configuration derived from environment variables."""

    app_name: str = "Gemini with MCP"
    gemini_api_key: Optional[str] = Field(default=None, env="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-1.5-flash", env="GEMINI_MODEL")
    gemini_safety: bool = Field(default=True)
    mcp_config_path: Path = Field(default=Path("config/mcp_servers.yaml"))
    request_timeout: float = Field(default=30.0)

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


_settings: Settings | None = None


def get_settings() -> Settings:
    """Return cached application settings."""

    global _settings
    if _settings is None:
        _settings = Settings()  # type: ignore[call-arg]
    return _settings
