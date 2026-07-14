# test_tables.py
import asyncio
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text
from app.core.config import settings

async def list_tables():
    engine = create_async_engine(settings.async_database_url)
    async with engine.connect() as conn:
        result = await conn.execute(text("SELECT name FROM sqlite_master WHERE type='table';"))
        tables = [row[0] for row in result]
        print('Tables:', tables)
    await engine.dispose()

if __name__ == '__main__':
    asyncio.run(list_tables())
