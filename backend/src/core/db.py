from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from src.core.settings import DB_URL


def create_engine(database_url: str = DB_URL) -> AsyncEngine:
    return create_async_engine(database_url)


def create_session_maker(
    bind: AsyncEngine,
    *,
    expire_on_commit: bool = False,
) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(bind, expire_on_commit=expire_on_commit)


engine = create_engine()
async_session_maker = create_session_maker(engine)
