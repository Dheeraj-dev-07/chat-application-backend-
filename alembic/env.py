import asyncio
import sys
from os.path import dirname, abspath
from logging.config import fileConfig

# Add the parent directory to sys.path to enable app module imports
sys.path.insert(0, dirname(dirname(abspath(__file__))))

from alembic import context
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import create_async_engine

# Import app configuration, Base class, and models to register table metadata
from app.core.config import settings
from app.db.base import Base
from app.models.user import User
from app.models.conversation import Conversation, ConversationMember
from app.models.message import Message, MessageRead

# Retrieve the Alembic Config object
config = context.config

# Interpret the config file for Python logging
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Set the metadata target for autogenerate support
target_metadata = Base.metadata

def run_migrations_offline() -> None:
    """
    Run migrations in 'offline' mode.
    Configures the migration context using the Database URL from settings.
    """
    url = settings.async_database_url
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()

def do_run_migrations(connection) -> None:
    """
    Runs migrations within a transaction.
    """
    context.configure(connection=connection, target_metadata=target_metadata)

    with context.begin_transaction():
        context.run_migrations()

async def run_async_migrations() -> None:
    """
    Creates an async engine and executes migrations in 'online' mode.
    """
    # Build connection args based on database engine
    connect_args = {}
    is_sqlite = settings.async_database_url.startswith("sqlite")
    
    if is_sqlite:
        connect_args["check_same_thread"] = False
        
    connectable = create_async_engine(
        settings.async_database_url,
        connect_args=connect_args,
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()

def run_migrations_online() -> None:
    """
    Run migrations in 'online' mode.
    """
    # Start the async migration process
    asyncio.run(run_async_migrations())

if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
