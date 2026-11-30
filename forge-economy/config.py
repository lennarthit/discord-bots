from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Validated application settings loaded from environment variables."""

    app_env: str = "production"
    log_level: str = "INFO"
    discord_token: str = ""
    database_url: str = "sqlite+aiosqlite:////app/data/forge_economy.db"
    bot_heartbeat_path: str = "/app/data/bot-heartbeat"
    work_min_reward: int = Field(default=50, ge=1)
    work_max_reward: int = Field(default=100, ge=1)
    work_cooldown_seconds: int = Field(default=3600, ge=1)
    daily_reward: int = Field(default=250, ge=1)
    daily_streak_bonus: int = Field(default=50, ge=0)
    daily_max_streak_bonus_days: int = Field(default=7, ge=1)
    economy_timezone: str = "Europe/Berlin"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


settings = Settings()
