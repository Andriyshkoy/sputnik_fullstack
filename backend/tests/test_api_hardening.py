import asyncio
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

os.environ.setdefault("POSTGRES_USER", "test")
os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("POSTGRES_HOST", "localhost")
os.environ.setdefault("PGPORT", "5432")
os.environ.setdefault("POSTGRES_DB", "test")

from src.app import create_app  # noqa: E402
from src.core.settings import (  # noqa: E402
    DEFAULT_PAGINATION_LIMIT,
    DEFAULT_PAGINATION_MAX_LIMIT,
)
from src.domain.errors import EmptyFileError, FileRecordNotFoundError  # noqa: E402
from src.domain.files import FILE_TITLE_MAX_LENGTH, FILE_TITLE_MIN_LENGTH  # noqa: E402
from src.domain.pagination import (  # noqa: E402
    PAGINATION_LIMIT_MIN,
    PAGINATION_OFFSET_MIN,
)


def _file_payload(file_id: str = "file-1", title: str = "Sample") -> dict:
    now = datetime(2024, 1, 1, tzinfo=UTC)
    return {
        "id": file_id,
        "title": title,
        "original_name": "sample.txt",
        "mime_type": "text/plain",
        "size": 7,
        "processing_status": "uploaded",
        "scan_status": None,
        "scan_details": None,
        "metadata_json": None,
        "requires_attention": False,
        "created_at": now,
        "updated_at": now,
    }


def _alert_payload(alert_id: int = 1, file_id: str = "file-1") -> dict:
    return {
        "id": alert_id,
        "file_id": file_id,
        "level": "warning",
        "message": f"alert {alert_id}",
        "created_at": datetime(2024, 1, 1, tzinfo=UTC),
    }


def _namespace_items(items: list[dict]) -> list[SimpleNamespace]:
    return [SimpleNamespace(**item) for item in items]


def _multipart_body(
    title: str, content: bytes = b"payload"
) -> tuple[bytes, list[tuple[bytes, bytes]]]:
    boundary = "test-boundary"
    body = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="title"\r\n'
        "\r\n"
        f"{title}\r\n"
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="file"; filename="sample.txt"\r\n'
        "Content-Type: text/plain\r\n"
        "\r\n"
    ).encode()
    body += content
    body += f"\r\n--{boundary}--\r\n".encode()
    headers = [(b"content-type", f"multipart/form-data; boundary={boundary}".encode())]
    return body, headers


def _request(
    app, method: str, url: str, *, body: bytes = b"", headers=None
) -> SimpleNamespace:
    headers = list(headers or [])
    if body and not any(name == b"content-length" for name, _value in headers):
        headers.append((b"content-length", str(len(body)).encode()))

    parsed_url = urlsplit(url)
    messages = []
    body_sent = False

    async def receive():
        nonlocal body_sent
        if not body_sent:
            body_sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        messages.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": parsed_url.path,
        "raw_path": parsed_url.path.encode(),
        "query_string": parsed_url.query.encode(),
        "headers": headers,
        "client": ("testclient", 50000),
        "server": ("testserver", 80),
    }

    asyncio.run(app(scope, receive, send))

    start = next(
        message for message in messages if message["type"] == "http.response.start"
    )
    response_body = b"".join(
        message.get("body", b"")
        for message in messages
        if message["type"] == "http.response.body"
    )
    return SimpleNamespace(
        status_code=start["status"],
        headers=dict(start.get("headers", [])),
        content=response_body,
        json=lambda: json.loads(response_body.decode()),
    )


def _streaming_request(
    app,
    method: str,
    url: str,
    *,
    chunks: list[bytes],
    headers=None,
) -> SimpleNamespace:
    headers = list(headers or [])
    parsed_url = urlsplit(url)
    messages = []
    chunk_index = 0
    receive_calls = 0

    async def receive():
        nonlocal chunk_index, receive_calls
        receive_calls += 1
        if chunk_index < len(chunks):
            body = chunks[chunk_index]
            chunk_index += 1
            return {
                "type": "http.request",
                "body": body,
                "more_body": chunk_index < len(chunks),
            }
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        messages.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": parsed_url.path,
        "raw_path": parsed_url.path.encode(),
        "query_string": parsed_url.query.encode(),
        "headers": headers,
        "client": ("testclient", 50000),
        "server": ("testserver", 80),
    }

    asyncio.run(app(scope, receive, send))

    start = next(
        message for message in messages if message["type"] == "http.response.start"
    )
    response_body = b"".join(
        message.get("body", b"")
        for message in messages
        if message["type"] == "http.response.body"
    )
    return SimpleNamespace(
        status_code=start["status"],
        headers=dict(start.get("headers", [])),
        content=response_body,
        receive_calls=receive_calls,
        json=lambda: json.loads(response_body.decode()),
    )


@pytest.fixture(autouse=True)
def reset_settings_cache():
    from src.core import settings as settings_module

    settings_module.get_settings.cache_clear()
    yield
    settings_module.get_settings.cache_clear()


@pytest.fixture
def app():
    return create_app()


def test_auth_disabled_allows_business_endpoint_without_header(monkeypatch, app):
    from src.api import router as router_module

    async def fake_list_files(*, limit=None, offset=0):
        return _namespace_items([_file_payload()])

    monkeypatch.setattr(router_module.file_service, "list_files", fake_list_files)

    response = _request(app, "GET", "/files")

    assert response.status_code == 200
    assert response.json()[0]["id"] == "file-1"


@pytest.mark.parametrize(
    ("method", "path", "body", "headers"),
    [
        ("GET", "/files", b"", []),
        ("GET", "/alerts", b"", []),
        ("POST", "/files", *_multipart_body("Valid title")),
        (
            "GET",
            "/files/file-1",
            b"",
            [],
        ),
        (
            "PATCH",
            "/files/file-1",
            json.dumps({"title": "New title"}).encode(),
            [(b"content-type", b"application/json")],
        ),
        ("GET", "/files/file-1/download", b"", []),
        ("DELETE", "/files/file-1", b"", []),
    ],
)
def test_auth_enabled_requires_bearer_for_all_business_endpoints(
    monkeypatch,
    app,
    method,
    path,
    body,
    headers,
):
    from src.api import router as router_module
    from src.core import settings as settings_module

    monkeypatch.setenv("API_AUTH_ENABLED", "true")
    monkeypatch.setenv("API_AUTH_TOKEN", "secret-token")
    settings_module.get_settings.cache_clear()

    async def fail_service(*args, **kwargs):
        pytest.fail("service should not be touched without auth")

    monkeypatch.setattr(router_module.file_service, "list_files", fail_service)
    monkeypatch.setattr(router_module.file_service, "list_alerts", fail_service)
    monkeypatch.setattr(router_module.file_service, "create_file", fail_service)
    monkeypatch.setattr(router_module.file_service, "get_file", fail_service)
    monkeypatch.setattr(router_module.file_service, "update_file", fail_service)
    monkeypatch.setattr(router_module.file_service, "get_file_path", fail_service)
    monkeypatch.setattr(router_module.file_service, "delete_file", fail_service)

    response = _request(app, method, path, body=body, headers=headers)

    assert response.status_code == 401
    assert response.json() == {"detail": "Unauthorized"}
    assert response.headers[b"www-authenticate"] == b"Bearer"


def test_auth_enabled_accepts_matching_bearer_token(monkeypatch, app):
    from src.api import router as router_module
    from src.core import settings as settings_module

    monkeypatch.setenv("API_AUTH_ENABLED", "true")
    monkeypatch.setenv("API_AUTH_TOKEN", "secret-token")
    settings_module.get_settings.cache_clear()

    async def fake_list_files(*, limit=None, offset=0):
        return _namespace_items([_file_payload()])

    monkeypatch.setattr(router_module.file_service, "list_files", fake_list_files)

    response = _request(
        app,
        "GET",
        "/files",
        headers=[(b"authorization", b"Bearer secret-token")],
    )

    assert response.status_code == 200
    assert response.json()[0]["id"] == "file-1"


def test_auth_enabled_rejects_upload_before_body_receive(monkeypatch, app):
    from src.core import settings as settings_module

    monkeypatch.setenv("API_AUTH_ENABLED", "true")
    monkeypatch.setenv("API_AUTH_TOKEN", "secret-token")
    monkeypatch.setenv("UPLOAD_MAX_BYTES", "10")
    monkeypatch.setenv("UPLOAD_MAX_REQUEST_BYTES", "10")
    settings_module.get_settings.cache_clear()

    body, headers = _multipart_body("Valid title", b"x" * 1024)
    response = _streaming_request(
        app,
        "POST",
        "/files",
        chunks=[body],
        headers=headers,
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "Unauthorized"}
    assert response.headers[b"www-authenticate"] == b"Bearer"
    assert response.headers[b"x-content-type-options"] == b"nosniff"
    assert response.receive_calls == 0


def test_auth_enabled_accepts_matching_bearer_token_for_upload(monkeypatch, app):
    from src.api import router as router_module
    from src.core import settings as settings_module

    monkeypatch.setenv("API_AUTH_ENABLED", "true")
    monkeypatch.setenv("API_AUTH_TOKEN", "secret-token")
    settings_module.get_settings.cache_clear()

    calls = []

    async def fake_create_file(title, upload_file):
        calls.append((title, upload_file.filename, upload_file.content_type))
        return SimpleNamespace(**_file_payload(title=title))

    monkeypatch.setattr(router_module.file_service, "create_file", fake_create_file)

    body, headers = _multipart_body("Valid title")
    response = _request(
        app,
        "POST",
        "/files",
        body=body,
        headers=headers + [(b"authorization", b"Bearer secret-token")],
    )

    assert response.status_code == 201
    assert calls == [("Valid title", "sample.txt", "text/plain")]


def test_upload_title_trimmed_and_response_shape_kept_without_router_celery_handoff(
    monkeypatch,
    app,
):
    from src.api import router as router_module

    calls = []

    async def fake_create_file(title, upload_file):
        calls.append((title, upload_file.filename, upload_file.content_type))
        return SimpleNamespace(**_file_payload(title=title))

    monkeypatch.setattr(router_module.file_service, "create_file", fake_create_file)

    body, headers = _multipart_body("  Trimmed upload  ")
    response = _request(app, "POST", "/files", body=body, headers=headers)

    assert response.status_code == 201
    assert calls == [("Trimmed upload", "sample.txt", "text/plain")]
    assert not hasattr(router_module, "scan_file_for_threats")
    payload = response.json()
    assert payload["title"] == "Trimmed upload"
    assert payload["id"] == "file-1"


def test_upload_blank_title_returns_422_before_service_or_scan(monkeypatch, app):
    from src.api import router as router_module

    async def fail_create_file(title, upload_file):
        pytest.fail("service should not be touched for invalid title")

    monkeypatch.setattr(router_module.file_service, "create_file", fail_create_file)

    body, headers = _multipart_body("   ")
    response = _request(app, "POST", "/files", body=body, headers=headers)

    assert response.status_code == 422
    assert not hasattr(router_module, "scan_file_for_threats")


def test_update_title_is_trimmed_before_service(monkeypatch, app):
    from src.api import router as router_module

    calls = []

    async def fake_update_file(file_id, title):
        calls.append((file_id, title))
        return SimpleNamespace(**_file_payload(file_id=file_id, title=title))

    monkeypatch.setattr(router_module.file_service, "update_file", fake_update_file)

    response = _request(
        app,
        "PATCH",
        "/files/file-1",
        body=json.dumps({"title": "  Trimmed update  "}).encode(),
        headers=[(b"content-type", b"application/json")],
    )

    assert response.status_code == 200
    assert calls == [("file-1", "Trimmed update")]
    assert response.json()["title"] == "Trimmed update"


def test_update_blank_title_returns_422_before_service(monkeypatch, app):
    from src.api import router as router_module

    async def fail_update_file(file_id, title):
        pytest.fail("service should not be touched for invalid title")

    monkeypatch.setattr(router_module.file_service, "update_file", fail_update_file)

    response = _request(
        app,
        "PATCH",
        "/files/file-1",
        body=json.dumps({"title": "   "}).encode(),
        headers=[(b"content-type", b"application/json")],
    )

    assert response.status_code == 422


def test_domain_error_route_maps_not_found_to_404(monkeypatch, app):
    from src.api import router as router_module

    async def raise_not_found(file_id: str):
        raise FileRecordNotFoundError()

    monkeypatch.setattr(router_module.file_service, "get_file", raise_not_found)

    response = _request(app, "GET", "/files/missing")

    assert response.status_code == 404
    assert response.json() == {"detail": "File not found"}


def test_domain_error_route_maps_empty_upload_to_400_without_scan(monkeypatch, app):
    from src.api import router as router_module

    async def raise_empty_file(title, upload_file):
        raise EmptyFileError()

    monkeypatch.setattr(router_module.file_service, "create_file", raise_empty_file)

    body, headers = _multipart_body("Valid title")
    response = _request(app, "POST", "/files", body=body, headers=headers)

    assert response.status_code == 400
    assert response.json() == {"detail": "File is empty"}
    assert not hasattr(router_module, "scan_file_for_threats")


def test_upload_content_length_above_request_cap_returns_413_before_service(
    monkeypatch,
    app,
):
    from src.api import router as router_module
    from src.core import settings as settings_module

    monkeypatch.setenv("UPLOAD_MAX_REQUEST_BYTES", "10")
    settings_module.get_settings.cache_clear()

    async def fail_create_file(title, upload_file):
        pytest.fail("service should not be touched when Content-Length is too large")

    monkeypatch.setattr(router_module.file_service, "create_file", fail_create_file)

    body, headers = _multipart_body("Valid title", b"payload")
    response = _streaming_request(
        app,
        "POST",
        "/files",
        chunks=[body],
        headers=headers + [(b"content-length", str(len(body)).encode())],
    )

    assert response.status_code == 413
    assert response.json() == {"detail": "Uploaded request is too large"}
    assert response.headers[b"x-content-type-options"] == b"nosniff"
    assert response.receive_calls == 0


def test_upload_request_cap_allows_multipart_overhead_above_file_cap(
    monkeypatch,
    app,
):
    from src.api import router as router_module
    from src.core import settings as settings_module

    content = b"x" * 64
    body, headers = _multipart_body("Valid title", content)
    assert len(body) > len(content)

    monkeypatch.setenv("UPLOAD_MAX_BYTES", str(len(content)))
    monkeypatch.setenv("UPLOAD_MAX_REQUEST_BYTES", str(len(body)))
    settings_module.get_settings.cache_clear()

    calls = []

    async def fake_create_file(title, upload_file):
        data = await upload_file.read()
        calls.append((title, upload_file.filename, len(data)))
        payload = _file_payload(title=title)
        payload["size"] = len(data)
        return SimpleNamespace(**payload)

    monkeypatch.setattr(router_module.file_service, "create_file", fake_create_file)

    response = _request(app, "POST", "/files", body=body, headers=headers)

    assert response.status_code == 201
    assert calls == [("Valid title", "sample.txt", len(content))]
    assert response.json()["size"] == len(content)


def test_upload_without_content_length_above_request_cap_returns_413_before_service(
    monkeypatch,
    app,
):
    from src.api import router as router_module
    from src.core import settings as settings_module

    monkeypatch.setenv("UPLOAD_MAX_BYTES", "1000")
    monkeypatch.setenv("UPLOAD_MAX_REQUEST_BYTES", "220")
    settings_module.get_settings.cache_clear()

    async def fail_create_file(title, upload_file):
        pytest.fail("service should not be touched when body stream is too large")

    monkeypatch.setattr(router_module.file_service, "create_file", fail_create_file)

    body, headers = _multipart_body("Valid title", b"x" * 400)
    response = _streaming_request(
        app,
        "POST",
        "/files",
        chunks=[body[:100], body[100:260], body[260:]],
        headers=headers,
    )

    assert response.status_code == 413
    assert response.json() == {"detail": "Uploaded request is too large"}
    assert response.headers[b"x-content-type-options"] == b"nosniff"
    assert response.receive_calls == 2


def test_upload_streaming_cap_returns_413_cleans_temp_and_skips_db_job(
    monkeypatch,
    tmp_path,
    app,
):
    from src.api import router as router_module
    from src.core import settings as settings_module

    monkeypatch.setenv("UPLOAD_MAX_BYTES", "5")
    monkeypatch.setenv("UPLOAD_MAX_REQUEST_BYTES", "1000")
    settings_module.get_settings.cache_clear()
    monkeypatch.setattr(router_module.file_service, "STORAGE_DIR", tmp_path)

    async def fail_create_file(*args, **kwargs):
        pytest.fail("database should not be touched when stream exceeds cap")

    monkeypatch.setattr(
        router_module.file_service.file_repository,
        "create_file",
        fail_create_file,
    )
    monkeypatch.setattr(
        router_module.file_service.job_dispatcher,
        "publish_file_processing_job",
        lambda job_id: pytest.fail(
            "job should not be published when stream exceeds cap"
        ),
    )

    body, headers = _multipart_body("Valid title", b"123456")
    response = _request(app, "POST", "/files", body=body, headers=headers)

    assert response.status_code == 413
    assert response.json() == {"detail": "Uploaded file is too large"}
    assert list(tmp_path.iterdir()) == []


def test_files_pagination_defaults_to_bounded_limit_and_passes_query_params(
    monkeypatch,
    app,
):
    from src.api import router as router_module

    items = [_file_payload(f"file-{index}") for index in range(1, 4)]
    calls = []

    async def fake_list_files(*, limit=None, offset=0):
        calls.append((limit, offset))
        selected_items = items[offset:]
        if limit is not None:
            selected_items = selected_items[:limit]
        return _namespace_items(selected_items)

    monkeypatch.setattr(router_module.file_service, "list_files", fake_list_files)

    default_response = _request(app, "GET", "/files")
    paginated_response = _request(app, "GET", "/files?limit=1&offset=1")

    assert default_response.status_code == 200
    assert [item["id"] for item in default_response.json()] == [
        "file-1",
        "file-2",
        "file-3",
    ]
    assert paginated_response.status_code == 200
    assert [item["id"] for item in paginated_response.json()] == ["file-2"]
    assert calls == [(DEFAULT_PAGINATION_LIMIT, 0), (1, 1)]


def test_alerts_pagination_defaults_to_bounded_limit_and_passes_query_params(
    monkeypatch,
    app,
):
    from src.api import router as router_module

    items = [_alert_payload(index) for index in range(1, 4)]
    calls = []

    async def fake_list_alerts(*, limit=None, offset=0):
        calls.append((limit, offset))
        selected_items = items[offset:]
        if limit is not None:
            selected_items = selected_items[:limit]
        return _namespace_items(selected_items)

    monkeypatch.setattr(router_module.file_service, "list_alerts", fake_list_alerts)

    default_response = _request(app, "GET", "/alerts")
    paginated_response = _request(app, "GET", "/alerts?limit=2&offset=1")

    assert default_response.status_code == 200
    assert [item["id"] for item in default_response.json()] == [1, 2, 3]
    assert paginated_response.status_code == 200
    assert [item["id"] for item in paginated_response.json()] == [2, 3]
    assert calls == [(DEFAULT_PAGINATION_LIMIT, 0), (2, 1)]


@pytest.mark.parametrize(
    "path",
    [
        "/files?limit=0",
        f"/files?limit={DEFAULT_PAGINATION_MAX_LIMIT + 1}",
        "/files?offset=-1",
        "/alerts?limit=0",
        f"/alerts?limit={DEFAULT_PAGINATION_MAX_LIMIT + 1}",
        "/alerts?offset=-1",
    ],
)
def test_invalid_pagination_returns_422_before_service(monkeypatch, app, path):
    from src.api import router as router_module

    async def fail_list(*, limit=None, offset=0):
        pytest.fail("service should not be touched for invalid pagination")

    monkeypatch.setattr(router_module.file_service, "list_files", fail_list)
    monkeypatch.setattr(router_module.file_service, "list_alerts", fail_list)

    response = _request(app, "GET", path)

    assert response.status_code == 422


def test_all_api_responses_include_nosniff_header(monkeypatch, app):
    from src.api import router as router_module

    async def fake_list_files(*, limit=None, offset=0):
        return _namespace_items([_file_payload()])

    monkeypatch.setattr(router_module.file_service, "list_files", fake_list_files)

    response = _request(app, "GET", "/files")

    assert response.status_code == 200
    assert response.headers[b"x-content-type-options"] == b"nosniff"


def test_download_response_includes_nosniff_header(monkeypatch, tmp_path, app):
    from src.api import router as router_module

    stored_path = tmp_path / "sample.txt"
    stored_path.write_text("sample", encoding="utf-8")

    async def fake_get_file_path(file_id):
        return SimpleNamespace(**_file_payload(file_id=file_id)), stored_path

    monkeypatch.setattr(router_module.file_service, "get_file_path", fake_get_file_path)

    response = _request(app, "GET", "/files/file-1/download")

    assert response.status_code == 200
    assert response.headers[b"x-content-type-options"] == b"nosniff"


def test_existing_endpoint_paths_remain_registered(app):
    paths = {route.path for route in app.routes}

    assert {
        "/files",
        "/alerts",
        "/files/{file_id}",
        "/files/{file_id}/download",
    } <= paths


def test_openapi_documents_title_and_pagination_constraints(app):
    openapi = app.openapi()

    file_update_title = openapi["components"]["schemas"]["FileUpdate"]["properties"][
        "title"
    ]
    assert file_update_title["minLength"] == FILE_TITLE_MIN_LENGTH
    assert file_update_title["maxLength"] == FILE_TITLE_MAX_LENGTH

    body_ref = openapi["paths"]["/files"]["post"]["requestBody"]["content"][
        "multipart/form-data"
    ]["schema"]["$ref"].split("/")[-1]
    upload_title = openapi["components"]["schemas"][body_ref]["properties"]["title"]
    assert upload_title["minLength"] == FILE_TITLE_MIN_LENGTH
    assert upload_title["maxLength"] == FILE_TITLE_MAX_LENGTH

    files_params = {
        parameter["name"]: parameter["schema"]
        for parameter in openapi["paths"]["/files"]["get"]["parameters"]
    }
    alerts_params = {
        parameter["name"]: parameter["schema"]
        for parameter in openapi["paths"]["/alerts"]["get"]["parameters"]
    }

    assert files_params["limit"]["minimum"] == PAGINATION_LIMIT_MIN
    assert files_params["limit"]["maximum"] == DEFAULT_PAGINATION_MAX_LIMIT
    assert files_params["limit"]["default"] == DEFAULT_PAGINATION_LIMIT
    assert files_params["offset"]["minimum"] == PAGINATION_OFFSET_MIN
    assert alerts_params["limit"]["minimum"] == PAGINATION_LIMIT_MIN
    assert alerts_params["limit"]["maximum"] == DEFAULT_PAGINATION_MAX_LIMIT
    assert alerts_params["limit"]["default"] == DEFAULT_PAGINATION_LIMIT
    assert alerts_params["offset"]["minimum"] == PAGINATION_OFFSET_MIN


def test_dev_compose_uses_storage_volume_and_scheduler_service():
    compose_text = (BACKEND_ROOT.parent / "docker-compose.dev.yml").read_text(
        encoding="utf-8"
    )

    assert compose_text.count("backend-storage-volume:/var/lib/sputnik/files") >= 2
    assert "backend-storage-volume:" in compose_text
    assert "backend-scheduler:" in compose_text
    assert "'beat'" in compose_text
    assert "'src.workers.tasks.celery_app'" in compose_text
