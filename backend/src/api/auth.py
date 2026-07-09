import secrets
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status
from src.core.settings import AppSettings, get_settings

SettingsDependency = Annotated[AppSettings, Depends(get_settings)]


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Unauthorized",
        headers={"WWW-Authenticate": "Bearer"},
    )


def api_auth_satisfied(settings: AppSettings, authorization: str | None) -> bool:
    if not settings.api_auth_enabled:
        return True

    scheme, separator, token = (authorization or "").partition(" ")
    expected_token = settings.api_auth_token
    return (
        scheme.lower() == "bearer"
        and bool(separator)
        and expected_token is not None
        and secrets.compare_digest(token, expected_token)
    )


async def require_api_auth(
    settings: SettingsDependency,
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    if not api_auth_satisfied(settings, authorization):
        raise _unauthorized()
