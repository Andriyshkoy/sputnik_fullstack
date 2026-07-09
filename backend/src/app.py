from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from src.api.auth import api_auth_satisfied
from src.api.router import router
from src.core.settings import AppSettings, get_settings
from starlette import status
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

NOSNIFF_HEADER = "X-Content-Type-Options"
NOSNIFF_VALUE = "nosniff"
UPLOAD_PATH = "/files"
REQUEST_TOO_LARGE_DETAIL = "Uploaded request is too large"
UNAUTHORIZED_DETAIL = "Unauthorized"


class UploadBodyTooLargeError(Exception):
    pass


def _is_upload_request(scope: Scope) -> bool:
    return scope.get("method") == "POST" and scope.get("path") == UPLOAD_PATH


def _header_value(scope: Scope, header_name: bytes) -> str | None:
    for name, value in scope.get("headers", []):
        if name.lower() == header_name:
            return value.decode("latin-1")
    return None


def _upload_body_limit(settings: AppSettings) -> int:
    return settings.upload_max_request_bytes


def _upload_content_length_exceeds_limit(scope: Scope, settings: AppSettings) -> bool:
    if not _is_upload_request(scope):
        return False

    content_length = _header_value(scope, b"content-length")
    if content_length is None:
        return False

    try:
        request_size = int(content_length)
    except ValueError:
        return False

    return request_size > _upload_body_limit(settings)


def _with_nosniff(headers: list[tuple[bytes, bytes]]) -> list[tuple[bytes, bytes]]:
    return [
        (name, value)
        for name, value in headers
        if name.lower() != b"x-content-type-options"
    ] + [(NOSNIFF_HEADER.lower().encode(), NOSNIFF_VALUE.encode())]


def _json_response(
    detail: str,
    status_code: int,
    *,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(
        {"detail": detail},
        status_code=status_code,
        headers={NOSNIFF_HEADER: NOSNIFF_VALUE} | (headers or {}),
    )


class UploadReceiveGuard:
    def __init__(self, receive: Receive, limit: int) -> None:
        self.receive = receive
        self.limit = limit
        self.received_size = 0
        self.rejected = False

    async def __call__(self) -> Message:
        message = await self.receive()
        if message["type"] != "http.request":
            return message

        self.received_size += len(message.get("body", b""))
        if self.received_size > self.limit:
            self.rejected = True
            raise UploadBodyTooLargeError()

        return message


class HardeningMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        settings = get_settings()
        response_started = False
        upload_receive_guard: UploadReceiveGuard | None = None

        async def send_with_hardening(message: Message) -> None:
            nonlocal response_started

            if upload_receive_guard is not None and upload_receive_guard.rejected:
                return

            if message["type"] == "http.response.start":
                message = {
                    **message,
                    "headers": _with_nosniff(list(message.get("headers", []))),
                }
                response_started = True
            await send(message)

        if _is_upload_request(scope):
            authorization = _header_value(scope, b"authorization")
            if not api_auth_satisfied(settings, authorization):
                response = _json_response(
                    UNAUTHORIZED_DETAIL,
                    status.HTTP_401_UNAUTHORIZED,
                    headers={"WWW-Authenticate": "Bearer"},
                )
                await response(scope, receive, send)
                return

            if _upload_content_length_exceeds_limit(scope, settings):
                response = _json_response(
                    REQUEST_TOO_LARGE_DETAIL,
                    status.HTTP_413_CONTENT_TOO_LARGE,
                )
                await response(scope, receive, send)
                return

            upload_receive_guard = UploadReceiveGuard(
                receive, _upload_body_limit(settings)
            )
            receive = upload_receive_guard

        try:
            await self.app(scope, receive, send_with_hardening)
        except UploadBodyTooLargeError:
            if response_started:
                raise

        if upload_receive_guard is not None and upload_receive_guard.rejected:
            if response_started:
                raise UploadBodyTooLargeError()

            response = _json_response(
                REQUEST_TOO_LARGE_DETAIL,
                status.HTTP_413_CONTENT_TOO_LARGE,
            )
            await response(scope, receive, send)


def create_app() -> FastAPI:
    app = FastAPI()

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(HardeningMiddleware)
    app.include_router(router)
    return app


app = create_app()
