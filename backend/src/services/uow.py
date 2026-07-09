from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from types import TracebackType
from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession
from src.core.db import async_session_maker as default_session_maker


class AsyncSessionContext(Protocol):
    async def __aenter__(self) -> AsyncSession: ...

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> bool | None: ...


class AsyncSessionFactory(Protocol):
    def __call__(self) -> AsyncSessionContext: ...


@asynccontextmanager
async def readonly_session(
    session_maker: AsyncSessionFactory = default_session_maker,
) -> AsyncIterator[AsyncSession]:
    async with session_maker() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


@asynccontextmanager
async def transactional_session(
    session_maker: AsyncSessionFactory = default_session_maker,
) -> AsyncIterator[AsyncSession]:
    async with session_maker() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
