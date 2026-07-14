# init_db.py
import asyncio
from sqlalchemy.ext.asyncio import create_async_engine
from app.core.config import settings
from app.db.base import Base
# Import all models to register them with Base.metadata
from app.models.user import User
# Assuming other models exist
# from app.models.conversation import Conversation
# from app.models.message import Message

async def create_tables():
    print(f"Creating tables using URL: {settings.async_database_url}")
    engine = create_async_engine(settings.async_database_url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await engine.dispose()
    print("Tables created successfully")

if __name__ == "__main__":
    asyncio.run(create_tables())
