import asyncio
import sys
from pathlib import Path
import httpx

# Ensure project root is in PYTHONPATH
project_root = Path(__file__).parent.parent
sys.path.append(str(project_root))

from app.db.session import get_db
from sqlalchemy import text

async def check_db_connection():
    async for session in get_db():
        try:
            await session.execute(text("SELECT 1"))
            print("Database connection successful")
        except Exception as e:
            print(f"Database connection failed: {e}")
            raise
        finally:
            await session.close()

async def test_register_and_login(base_url: str):
    async with httpx.AsyncClient(base_url=base_url) as client:
        payload = {
            "username": "testuser",
            "email": "testuser@example.com",
            "password": "TestPass123!",
        }
        reg = await client.post("/api/auth/register", json=payload)
        print("Register status:", reg.status_code)
        try:
            print("Register response:", reg.json())
        except Exception:
            print("Register response not JSON")
        if reg.status_code != 201:
            return
        login = await client.post(
            "/api/auth/login",
            json={"email": payload["email"], "password": payload["password"]},
        )
        print("Login status:", login.status_code)
        try:
            print("Login response:", login.json())
        except Exception:
            print("Login response not JSON")

async def main():
    from dotenv import load_dotenv
    load_dotenv()
    await check_db_connection()
    await test_register_and_login("http://127.0.0.1:8000")

if __name__ == "__main__":
    asyncio.run(main())
