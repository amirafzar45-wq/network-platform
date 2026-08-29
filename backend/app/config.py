from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "Network Health Platform"
    environment: str = "development"

    database_url: str = "postgresql://netplatform:netplatform@postgres:5432/netplatform"
    redis_url: str = "redis://redis:6379/0"

    secret_key: str = "change-me"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440

    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None

    default_scan_subnets: str = "192.168.10.0/24"

    backup_storage_path: str = "/app/storage/backups"

    class Config:
        env_file = ".env"
        case_sensitive = False


settings = Settings()
