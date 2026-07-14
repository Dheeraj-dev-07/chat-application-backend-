from typing import AsyncGenerator
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.pool import NullPool
from app.core.config import settings


print("Database URL:", settings.async_database_url)

# Parse connection arguments based on database engine
connect_args = {}
is_sqlite = settings.async_database_url.startswith("sqlite")

if is_sqlite:
    # Required for SQLite to allow multiple threads to access it
    connect_args["check_same_thread"] = False

# Neon (Serverless Postgres) recommendations suggest disabling connection pooling 
# in the application layer if using poolers, or using NullPool to prevent connection exhaustion.
engine_options = {
    "connect_args": connect_args,
}

if not is_sqlite:
    # Use NullPool for PostgreSQL/Neon database connection management
    engine_options["poolclass"] = NullPool

engine = create_async_engine(
    settings.async_database_url,
    **engine_options
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False
)

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Dependency generator for async database sessions.
    Ensures that sessions are closed after the request is finished.
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()
