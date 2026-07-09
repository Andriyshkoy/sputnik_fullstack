import asyncio
import importlib
import os
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy.engine import make_url

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

os.environ.setdefault("POSTGRES_USER", "test")
os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("POSTGRES_HOST", "localhost")
os.environ.setdefault("PGPORT", "5432")
os.environ.setdefault("POSTGRES_DB", "test")

from src.core.settings import (  # noqa: E402
    DEFAULT_CORS_ALLOWED_ORIGINS,
    DEFAULT_PAGINATION_LIMIT,
    DEFAULT_PAGINATION_MAX_LIMIT,
    DEFAULT_REDIS_URL,
    DEFAULT_STORAGE_DIR,
    DEFAULT_UPLOAD_MAX_BYTES,
    DEFAULT_UPLOAD_MAX_REQUEST_BYTES,
    AppSettings,
)


def import_file_service():
    return importlib.import_module("src.services.files")


def test_database_url_is_built_with_url_encoding():
    settings = AppSettings.from_env(
        {
            "POSTGRES_USER": "user@example.com",
            "POSTGRES_PASSWORD": "p@ss/word",
            "POSTGRES_HOST": "db.internal",
            "PGPORT": "6543",
            "POSTGRES_DB": "sputnik",
        }
    )

    parsed = make_url(settings.database_url)

    assert (
        settings.database_url
        == "postgresql+asyncpg://user%40example.com:p%40ss%2Fword@db.internal:6543/sputnik"
    )
    assert parsed.username == "user@example.com"
    assert parsed.password == "p@ss/word"


def test_settings_apply_existing_defaults():
    settings = AppSettings.from_env(
        {
            "POSTGRES_USER": "postgres",
            "POSTGRES_PASSWORD": "postgres",
            "POSTGRES_HOST": "backend-db",
            "POSTGRES_DB": "test",
        }
    )

    assert settings.database.port == 5432
    assert settings.redis_url == DEFAULT_REDIS_URL
    assert settings.storage_dir == DEFAULT_STORAGE_DIR
    assert settings.api_auth_enabled is False
    assert settings.api_auth_token is None
    assert settings.upload_max_bytes == DEFAULT_UPLOAD_MAX_BYTES
    assert settings.upload_max_request_bytes == DEFAULT_UPLOAD_MAX_REQUEST_BYTES
    assert settings.pagination_default_limit == DEFAULT_PAGINATION_LIMIT
    assert settings.pagination_max_limit == DEFAULT_PAGINATION_MAX_LIMIT
    assert settings.cors_allowed_origins == list(DEFAULT_CORS_ALLOWED_ORIGINS)


def test_cors_allowed_origins_parse_comma_separated_env():
    settings = AppSettings.from_env(
        {
            "POSTGRES_USER": "postgres",
            "POSTGRES_PASSWORD": "postgres",
            "POSTGRES_HOST": "backend-db",
            "POSTGRES_DB": "test",
            "CORS_ALLOWED_ORIGINS": (
                "https://app.example.com, https://admin.example.com"
            ),
        }
    )

    assert settings.cors_allowed_origins == [
        "https://app.example.com",
        "https://admin.example.com",
    ]


def test_auth_settings_require_token_only_when_enabled():
    base_env = {
        "POSTGRES_USER": "postgres",
        "POSTGRES_PASSWORD": "postgres",
        "POSTGRES_HOST": "backend-db",
        "PGPORT": "5432",
        "POSTGRES_DB": "test",
    }

    disabled = AppSettings.from_env(base_env | {"API_AUTH_ENABLED": "false"})
    enabled = AppSettings.from_env(
        base_env | {"API_AUTH_ENABLED": "true", "API_AUTH_TOKEN": "secret-token"}
    )

    assert disabled.api_auth_enabled is False
    assert disabled.api_auth_token is None
    assert enabled.api_auth_enabled is True
    assert enabled.api_auth_token == "secret-token"

    with pytest.raises(ValidationError):
        AppSettings.from_env(base_env | {"API_AUTH_ENABLED": "true"})


def test_get_settings_does_not_create_storage_dir(monkeypatch, tmp_path):
    from src.core import settings as settings_module

    storage_dir = tmp_path / "missing-storage"
    monkeypatch.setenv("POSTGRES_USER", "postgres")
    monkeypatch.setenv("POSTGRES_PASSWORD", "postgres")
    monkeypatch.setenv("POSTGRES_HOST", "backend-db")
    monkeypatch.setenv("PGPORT", "5432")
    monkeypatch.setenv("POSTGRES_DB", "test")
    monkeypatch.setenv("STORAGE_DIR", str(storage_dir))

    settings_module.get_settings.cache_clear()

    loaded_settings = settings_module.get_settings()

    assert loaded_settings.storage_dir == storage_dir
    assert not storage_dir.exists()

    settings_module.get_settings.cache_clear()


def test_importing_settings_does_not_create_storage_dir(tmp_path):
    storage_dir = tmp_path / "import-storage"
    env = os.environ.copy()
    env.update(
        {
            "POSTGRES_USER": "postgres",
            "POSTGRES_PASSWORD": "postgres",
            "POSTGRES_HOST": "backend-db",
            "PGPORT": "5432",
            "POSTGRES_DB": "test",
            "STORAGE_DIR": str(storage_dir),
            "PYTHONPATH": str(BACKEND_ROOT),
        }
    )
    code = (
        "from pathlib import Path\n"
        "import src.core.settings\n"
        f"raise SystemExit(1 if Path({str(storage_dir)!r}).exists() else 0)\n"
    )

    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=BACKEND_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert not storage_dir.exists()


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("POSTGRES_USER", ""),
        ("PGPORT", "70000"),
        ("REDIS_URL", "http://backend-redis:6379/0"),
        ("STORAGE_DIR", ""),
        ("UPLOAD_MAX_BYTES", "0"),
        ("UPLOAD_MAX_REQUEST_BYTES", "0"),
        ("PAGINATION_DEFAULT_LIMIT", "0"),
        ("PAGINATION_MAX_LIMIT", "0"),
        ("CORS_ALLOWED_ORIGINS", ""),
    ],
)
def test_settings_validate_invalid_values(key, value):
    env = {
        "POSTGRES_USER": "postgres",
        "POSTGRES_PASSWORD": "postgres",
        "POSTGRES_HOST": "backend-db",
        "PGPORT": "5432",
        "POSTGRES_DB": "test",
        "REDIS_URL": DEFAULT_REDIS_URL,
        "STORAGE_DIR": str(DEFAULT_STORAGE_DIR),
        "UPLOAD_MAX_BYTES": str(DEFAULT_UPLOAD_MAX_BYTES),
        "UPLOAD_MAX_REQUEST_BYTES": str(DEFAULT_UPLOAD_MAX_REQUEST_BYTES),
        "PAGINATION_DEFAULT_LIMIT": str(DEFAULT_PAGINATION_LIMIT),
        "PAGINATION_MAX_LIMIT": str(DEFAULT_PAGINATION_MAX_LIMIT),
    }
    env[key] = value

    with pytest.raises(ValidationError):
        AppSettings.from_env(env)


def test_pagination_default_limit_cannot_exceed_max_limit():
    with pytest.raises(ValidationError):
        AppSettings.from_env(
            {
                "POSTGRES_USER": "postgres",
                "POSTGRES_PASSWORD": "postgres",
                "POSTGRES_HOST": "backend-db",
                "PGPORT": "5432",
                "POSTGRES_DB": "test",
                "PAGINATION_DEFAULT_LIMIT": "101",
                "PAGINATION_MAX_LIMIT": "100",
            }
        )


def test_worker_tasks_do_not_reexport_db_compatibility_api():
    from src.workers import tasks

    assert "DB_URL" not in tasks.__dict__
    assert "engine" not in tasks.__dict__
    assert "async_session_maker" not in tasks.__dict__


def test_create_file_creates_storage_dir_when_writing(monkeypatch, tmp_path):
    class FakeUploadFile:
        filename = "sample.txt"
        content_type = "text/plain"

        def __init__(self):
            self.read_once = False

        async def read(self, size=-1):
            if self.read_once:
                return b""
            self.read_once = True
            return b"sample"

    class FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        def add(self, item):
            self.item = item

        async def commit(self):
            pass

        async def rollback(self):
            pass

        async def refresh(self, item):
            pass

    storage_dir = tmp_path / "files"
    session = FakeSession()
    file_service = import_file_service()
    monkeypatch.setattr(file_service, "STORAGE_DIR", storage_dir)

    file_item = asyncio.run(
        file_service.create_file(
            "Sample",
            FakeUploadFile(),
            session_maker=lambda: session,
        )
    )

    assert storage_dir.is_dir()
    assert (storage_dir / file_item.stored_name).read_bytes() == b"sample"
