"""
Core configuration module.
"""

from functools import lru_cache
from typing import Optional

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings.

    Manages all application configuration from environment variables
    and .env file with sensible defaults for development.
    """

    # Database
    database_url: str
    async_database_url: str = ""

    # MCP Server
    mcp_server_url: str

    # Security
    secret_key: str
    algorithm: str = "HS256"
    access_token_expire_minutes: int = (
        1440  # 24 hours — prevents logout during long background generation
    )
    refresh_token_expire_days: int = 30

    # App
    app_name: str = "Meal Deal App"
    debug: bool = False

    # AI Provider (Optional - required only when using AI meal planning)
    openai_api_key: Optional[str] = None
    google_api_key: Optional[str] = None
    openrouter_api_key: Optional[str] = None
    llamacpp_url: str = "http://localhost:8080"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
