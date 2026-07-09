import os
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path
from typing import Any, cast
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy.engine import URL

BASE_DIR = Path(__file__).resolve().parents[2]
DEFAULT_STORAGE_DIR = BASE_DIR / "storage" / "files"
DEFAULT_REDIS_URL = "redis://backend-redis:6379/0"
DEFAULT_UPLOAD_MAX_BYTES = 50 * 1024 * 1024
DEFAULT_UPLOAD_MAX_REQUEST_BYTES = DEFAULT_UPLOAD_MAX_BYTES + 1024 * 1024
DEFAULT_PAGINATION_LIMIT = 100
DEFAULT_PAGINATION_MAX_LIMIT = 1000
DEFAULT_CORS_ALLOWED_ORIGINS = (
    "http://localhost:3000",
    "http://127.0.0.1:3000",
)


class DatabaseSettings(BaseModel):
    user: str
    password: str
    host: str
    port: int = Field(default=5432, ge=1, le=65535)
    name: str
    driver: str = "postgresql+asyncpg"

    @field_validator("user", "password", "host", "name", "driver")
    @classmethod
    def validate_non_empty(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("must not be empty")
        return value

    @property
    def url(self) -> str:
        return URL.create(
            drivername=self.driver,
            username=self.user,
            password=self.password,
            host=self.host,
            port=self.port,
            database=self.name,
        ).render_as_string(hide_password=False)


class RedisSettings(BaseModel):
    url: str = DEFAULT_REDIS_URL

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("must not be empty")

        parsed = urlparse(value)
        if parsed.scheme not in {"redis", "rediss"} or not parsed.netloc:
            raise ValueError("must be a redis:// or rediss:// URL")
        return value


class StorageSettings(BaseModel):
    directory: Path = DEFAULT_STORAGE_DIR

    @field_validator("directory", mode="before")
    @classmethod
    def validate_directory(cls, value: Any) -> Path:
        if value is None:
            raise ValueError("must not be empty")
        if isinstance(value, str) and not value.strip():
            raise ValueError("must not be empty")

        path = Path(value)
        if not str(path).strip():
            raise ValueError("must not be empty")
        return path.expanduser()


class AuthSettings(BaseModel):
    enabled: bool = False
    token: str | None = None

    @model_validator(mode="after")
    def validate_token_when_enabled(self) -> AuthSettings:
        if self.enabled and (self.token is None or not self.token.strip()):
            raise ValueError("API_AUTH_TOKEN must be set when API_AUTH_ENABLED=true")
        return self


class UploadSettings(BaseModel):
    max_bytes: int = Field(default=DEFAULT_UPLOAD_MAX_BYTES, ge=1)
    max_request_bytes: int = Field(default=DEFAULT_UPLOAD_MAX_REQUEST_BYTES, ge=1)


class PaginationSettings(BaseModel):
    default_limit: int = Field(default=DEFAULT_PAGINATION_LIMIT, ge=1)
    max_limit: int = Field(default=DEFAULT_PAGINATION_MAX_LIMIT, ge=1)

    @model_validator(mode="after")
    def validate_default_not_above_max(self) -> PaginationSettings:
        if self.default_limit > self.max_limit:
            raise ValueError(
                "PAGINATION_DEFAULT_LIMIT must not exceed PAGINATION_MAX_LIMIT"
            )
        return self


class CorsSettings(BaseModel):
    allowed_origins: list[str] = Field(
        default_factory=lambda: list(DEFAULT_CORS_ALLOWED_ORIGINS)
    )

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def parse_allowed_origins(cls, value: Any) -> Any:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("allowed_origins")
    @classmethod
    def validate_allowed_origins(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError("must not be empty")
        if any(not origin.strip() for origin in value):
            raise ValueError("origins must not be empty")
        return value


class AppSettings(BaseModel):
    database: DatabaseSettings
    redis: RedisSettings = Field(default_factory=RedisSettings)
    storage: StorageSettings = Field(default_factory=StorageSettings)
    auth: AuthSettings = Field(default_factory=AuthSettings)
    upload: UploadSettings = Field(default_factory=UploadSettings)
    pagination: PaginationSettings = Field(default_factory=PaginationSettings)
    cors: CorsSettings = Field(default_factory=CorsSettings)

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> AppSettings:
        env = os.environ if environ is None else environ
        return cls(
            database=DatabaseSettings(
                user=cast(str, env.get("POSTGRES_USER")),
                password=cast(str, env.get("POSTGRES_PASSWORD")),
                host=cast(str, env.get("POSTGRES_HOST")),
                port=cast(int, env.get("PGPORT", "5432")),
                name=cast(str, env.get("POSTGRES_DB")),
            ),
            redis=RedisSettings(url=env.get("REDIS_URL", DEFAULT_REDIS_URL)),
            storage=StorageSettings(
                directory=cast(Path, env.get("STORAGE_DIR", DEFAULT_STORAGE_DIR))
            ),
            auth=AuthSettings(
                enabled=cast(bool, env.get("API_AUTH_ENABLED", "false")),
                token=env.get("API_AUTH_TOKEN"),
            ),
            upload=UploadSettings(
                max_bytes=cast(
                    int, env.get("UPLOAD_MAX_BYTES", DEFAULT_UPLOAD_MAX_BYTES)
                ),
                max_request_bytes=cast(
                    int,
                    env.get(
                        "UPLOAD_MAX_REQUEST_BYTES", DEFAULT_UPLOAD_MAX_REQUEST_BYTES
                    ),
                ),
            ),
            pagination=PaginationSettings(
                default_limit=cast(
                    int,
                    env.get("PAGINATION_DEFAULT_LIMIT", DEFAULT_PAGINATION_LIMIT),
                ),
                max_limit=cast(
                    int,
                    env.get("PAGINATION_MAX_LIMIT", DEFAULT_PAGINATION_MAX_LIMIT),
                ),
            ),
            cors=CorsSettings(
                allowed_origins=cast(
                    list[str],
                    env.get("CORS_ALLOWED_ORIGINS", list(DEFAULT_CORS_ALLOWED_ORIGINS)),
                )
            ),
        )

    @property
    def database_url(self) -> str:
        return self.database.url

    @property
    def redis_url(self) -> str:
        return self.redis.url

    @property
    def storage_dir(self) -> Path:
        return self.storage.directory

    @property
    def api_auth_enabled(self) -> bool:
        return self.auth.enabled

    @property
    def api_auth_token(self) -> str | None:
        return self.auth.token

    @property
    def upload_max_bytes(self) -> int:
        return self.upload.max_bytes

    @property
    def upload_max_request_bytes(self) -> int:
        return self.upload.max_request_bytes

    @property
    def pagination_default_limit(self) -> int:
        return self.pagination.default_limit

    @property
    def pagination_max_limit(self) -> int:
        return self.pagination.max_limit

    @property
    def cors_allowed_origins(self) -> list[str]:
        return self.cors.allowed_origins


@lru_cache
def get_settings() -> AppSettings:
    return AppSettings.from_env()


settings = get_settings()
DB_URL = settings.database_url
REDIS_URL = settings.redis_url
STORAGE_DIR = settings.storage_dir
UPLOAD_MAX_BYTES = settings.upload_max_bytes
UPLOAD_MAX_REQUEST_BYTES = settings.upload_max_request_bytes
PAGINATION_DEFAULT_LIMIT = settings.pagination_default_limit
PAGINATION_MAX_LIMIT = settings.pagination_max_limit
CORS_ALLOWED_ORIGINS = settings.cors_allowed_origins
