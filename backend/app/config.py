import os
from decimal import Decimal
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", env_file_encoding="utf-8"
    )
    database_url: str
    jwt_secret: str
    allowed_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000"
    )
    frontend_url: str = ""
    cookie_secure: bool = Field(default_factory=lambda: os.getenv("RENDER") == "true")
    cookie_samesite: Literal["strict", "lax", "none"] = "strict"
    ai_api_key: str = ""
    ai_base_url: str = "https://api.openai.com/v1"
    ai_model: str = "gpt-4.1-mini"
    ai_file_budget_usd: Decimal = Field(
        default=Decimal("0.03"), gt=0, le=Decimal("0.03")
    )
    upload_dir: str = "backend/uploads"
    storage_backend: Literal["supabase", "local"] = "supabase"
    supabase_url: str = ""
    supabase_service_role_key: SecretStr = SecretStr("")
    supabase_secret_key: SecretStr = SecretStr("")
    supabase_storage_bucket: str = Field(
        default="studyous-media", pattern=r"^[a-z0-9][a-z0-9._-]{0,62}$"
    )
    serve_frontend: bool = True
    access_minutes: int = 15

    @field_validator("ai_api_key")
    @classmethod
    def validate_ai_api_key(cls, value: str) -> str:
        value = value.strip()
        # Generation is deliberately priced and enabled only for OpenAI's
        # public API. Catch pasted prompt text / malformed env values at boot.
        if value and (
            not value.startswith("sk-")
            or len(value) > 256
            or any(not (c.isascii() and (c.isalnum() or c in "-_")) for c in value)
        ):
            raise ValueError("AI_API_KEY contains invalid characters")
        return value

    @property
    def origins(self) -> list[str]:
        origins = [
            origin.strip().rstrip("/")
            for origin in self.allowed_origins.split(",")
            if origin.strip()
        ]
        if self.frontend_url:
            origins.append(self.frontend_url)
        return list(dict.fromkeys(origins))

    @field_validator("frontend_url", "supabase_url")
    @classmethod
    def origin_only(cls, value: str) -> str:
        value = value.strip().rstrip("/")
        if value:
            parsed = urlsplit(value)
            if (
                parsed.scheme not in ("http", "https")
                or not parsed.hostname
                or parsed.path
                or parsed.query
                or parsed.fragment
                or parsed.username
                or parsed.password
            ):
                raise ValueError("Use an HTTP(S) origin without a path or credentials")
        return value

    @model_validator(mode="after")
    def secure_cross_site_cookies(self):
        if self.cookie_samesite == "none" and not self.cookie_secure:
            raise ValueError("COOKIE_SAMESITE=none requires COOKIE_SECURE=true")
        return self

    @field_validator("database_url")
    @classmethod
    def postgres_driver(cls, value: str) -> str:
        # Supabase's Connect panel supplies the plain PostgreSQL URI.
        if value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql+psycopg://", 1)
        if value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+psycopg://", 1)
        if not value.startswith("postgresql+psycopg://"):
            raise ValueError("DATABASE_URL must be a PostgreSQL connection URI")
        return value


settings = Settings()
if len(settings.jwt_secret) < 32:
    raise ValueError("JWT_SECRET must contain at least 32 characters")
