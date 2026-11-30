from collections.abc import AsyncIterator

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from config import settings


engine = create_async_engine(settings.database_url, pool_pre_ping=True, connect_args={"timeout": 30})


@event.listens_for(engine.sync_engine, "connect")
def _enable_sqlite_constraints(dbapi_connection, _connection_record) -> None:
    """Enable foreign key enforcement for each SQLite connection."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA busy_timeout=30000")
    cursor.close()


SessionFactory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def get_session() -> AsyncIterator[AsyncSession]:
    """Yield a database session for application services and API dependencies."""
    async with SessionFactory() as session:
        yield session
