# test_db.py
import asyncio
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text
from app.core.config import settings

async def test_connection():
    print('Testing DB URL:', settings.async_database_url)
    engine = create_async_engine(settings.async_database_url)
    try:
        async with engine.connect() as conn:
            result = await conn.execute(text('SELECT 1'))
            print('Result:', result.scalar())
    except Exception as e:
        print('Connection failed:', type(e), e)
    finally:
        await engine.dispose()

if __name__ == '__main__':
    asyncio.run(test_connection())
