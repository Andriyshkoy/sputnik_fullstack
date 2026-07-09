from src.domain.errors import InvalidPaginationError

PAGINATION_LIMIT_MIN = 1
PAGINATION_OFFSET_MIN = 0


def validate_pagination(
    limit: int | None,
    offset: int,
    *,
    default_limit: int,
    max_limit: int,
) -> tuple[int, int]:
    effective_limit = default_limit if limit is None else limit
    if effective_limit < PAGINATION_LIMIT_MIN:
        raise InvalidPaginationError("limit must be greater than or equal to 1")
    if effective_limit > max_limit:
        raise InvalidPaginationError(f"limit must be less than or equal to {max_limit}")
    if offset < PAGINATION_OFFSET_MIN:
        raise InvalidPaginationError("offset must be greater than or equal to 0")
    return effective_limit, offset
