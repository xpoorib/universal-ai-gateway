from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "sqlite:///./gateway.db"
    encryption_key: str
    app_url: str = "http://localhost:8000"
    secure_cookies: bool = True
    registration_enabled: bool = True
    provider_hosts: str = "api.openai.com"
    license_public_key: str = ""
    request_body_limit: int = 262144
    retention_days: int = 90


@lru_cache
def settings():
    return Settings()
