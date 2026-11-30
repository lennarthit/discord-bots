from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Validated application settings loaded from environment variables."""

    app_env: str = "production"
    log_level: str = "INFO"
    discord_token: str = ""
    database_url: str = "sqlite+aiosqlite:////app/data/forge_economy.db"
    bot_heartbeat_path: str = "/app/data/bot-heartbeat"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


settings = Settings()
