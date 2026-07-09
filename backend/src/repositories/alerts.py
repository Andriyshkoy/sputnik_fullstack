from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from src.models import Alert

DEDUPE_INDEX_NAME = "uq_alerts_dedupe_key_not_null"
UNIQUE_VIOLATION_SQLSTATE = "23505"


async def list_alerts(
    session,
    *,
    limit: int | None = None,
    offset: int = 0,
) -> list[Alert]:
    statement = select(Alert).order_by(Alert.created_at.desc())
    if limit is not None:
        statement = statement.limit(limit)
    if offset:
        statement = statement.offset(offset)

    result = await session.execute(statement)
    return list(result.scalars().all())


async def _get_alert_by_dedupe_key(session, dedupe_key: str) -> Alert | None:
    result = await session.execute(select(Alert).where(Alert.dedupe_key == dedupe_key))
    return result.scalar_one_or_none()


async def _get_alert_by_id(session, alert_id: int) -> Alert:
    get = getattr(session, "get", None)
    if get is not None:
        alert = await get(Alert, alert_id)
        if alert is not None:
            return alert

    result = await session.execute(select(Alert).where(Alert.id == alert_id))
    return result.scalar_one()


def _get_local_alert_by_dedupe_key(session, dedupe_key: str) -> Alert | None:
    for alert in getattr(session, "added", []):
        if isinstance(alert, Alert) and alert.dedupe_key == dedupe_key:
            return alert
    return None


async def _insert_alert_with_dedupe_key(
    session,
    *,
    file_id: str,
    level: str,
    message: str,
    dedupe_key: str,
) -> Alert:
    statement = (
        insert(Alert)
        .values(
            file_id=file_id,
            level=level,
            message=message,
            dedupe_key=dedupe_key,
        )
        .on_conflict_do_nothing(
            index_elements=[Alert.dedupe_key],
            index_where=Alert.dedupe_key.is_not(None),
        )
        .returning(Alert.id)
    )
    result = await session.execute(statement)
    alert_id = result.scalar_one_or_none()
    if alert_id is not None:
        return await _get_alert_by_id(session, alert_id)

    existing = await _get_alert_by_dedupe_key(session, dedupe_key)
    if existing is None:
        raise RuntimeError("deduped alert insert conflicted but alert was not found")
    return existing


def _walk_integrity_error_context(error: IntegrityError):
    stack = [error]
    seen: set[int] = set()
    while stack:
        candidate = stack.pop()
        if candidate is None or id(candidate) in seen:
            continue
        seen.add(id(candidate))
        yield candidate

        for attribute in ("orig", "__cause__", "__context__"):
            nested = getattr(candidate, attribute, None)
            if nested is not None:
                stack.append(nested)

        for arg in getattr(candidate, "args", ()):
            if arg is not None and not isinstance(arg, str | bytes):
                stack.append(arg)


def _integrity_error_sqlstate(error: IntegrityError) -> str | None:
    for candidate in _walk_integrity_error_context(error):
        for attribute in ("sqlstate", "pgcode"):
            value = getattr(candidate, attribute, None)
            if value is not None:
                return str(value)
    return None


def _integrity_error_constraint_name(error: IntegrityError) -> str | None:
    for candidate in _walk_integrity_error_context(error):
        value = getattr(candidate, "constraint_name", None)
        if value is not None:
            return str(value)

        diag = getattr(candidate, "diag", None)
        if diag is not None:
            value = getattr(diag, "constraint_name", None)
            if value is not None:
                return str(value)

    if DEDUPE_INDEX_NAME in str(getattr(error, "orig", "")):
        return DEDUPE_INDEX_NAME
    return None


def _is_dedupe_unique_integrity_error(error: IntegrityError) -> bool:
    return (
        _integrity_error_sqlstate(error) == UNIQUE_VIOLATION_SQLSTATE
        and _integrity_error_constraint_name(error) == DEDUPE_INDEX_NAME
    )


async def add_alert(
    session,
    *,
    file_id: str,
    level: str,
    message: str,
    dedupe_key: str | None = None,
) -> Alert:
    if dedupe_key is not None:
        execute = getattr(session, "execute", None)
        if execute is not None:
            return await _insert_alert_with_dedupe_key(
                session,
                file_id=file_id,
                level=level,
                message=message,
                dedupe_key=dedupe_key,
            )
        else:
            existing = _get_local_alert_by_dedupe_key(session, dedupe_key)
            if existing is not None:
                return existing

    alert = Alert(file_id=file_id, level=level, message=message, dedupe_key=dedupe_key)
    session.add(alert)
    return alert


async def create_alert(
    session,
    *,
    file_id: str,
    level: str,
    message: str,
    dedupe_key: str | None = None,
) -> Alert:
    try:
        return await add_alert(
            session,
            file_id=file_id,
            level=level,
            message=message,
            dedupe_key=dedupe_key,
        )
    except IntegrityError as error:
        if dedupe_key is None or not _is_dedupe_unique_integrity_error(error):
            raise

        existing = await _get_alert_by_dedupe_key(session, dedupe_key)
        if existing is None:
            raise
        return existing
