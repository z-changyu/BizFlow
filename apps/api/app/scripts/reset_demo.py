"""Reset a local/demo database and reseed synthetic data.

Refuses to run when APP_ENV=production or DEMO_DATABASE_RESET_ENABLED=false.
"""

import asyncio
import sys

from app.core.config import settings
from app.db.base import Base
from app.db.session import engine
from app.scripts.seed_demo import seed_demo


async def reset() -> int:
    if settings.app_env == "production":
        print("refusing to reset a production database", file=sys.stderr)
        return 1
    if not settings.demo_database_reset_enabled:
        print("DEMO_DATABASE_RESET_ENABLED is false", file=sys.stderr)
        return 1
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    print("database schema recreated")
    return await seed_demo()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(reset()))
