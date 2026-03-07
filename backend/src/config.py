from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    database_url: str = "postgresql+asyncpg://dutyguard:dutyguard_dev@localhost:5432/dutyguard"
    redis_url: str = "redis://localhost:6379/0"
    secret_key: str = "dev-secret-key-change-in-production"
    environment: str = "development"

    jwt_algorithm: str = "HS256"
    jwt_expiration_minutes: int = 60

    fatigue_high_threshold: int = 70
    fatigue_moderate_threshold: int = 40

    max_solve_time_seconds: int = 120


@lru_cache
def get_settings() -> Settings:
    return Settings()
