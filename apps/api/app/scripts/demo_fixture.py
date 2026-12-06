"""Run one FIXTURE-mode AgentRun end to end without network access.

Usage (from apps/api)::

    APP_MODE=FIXTURE ../../.venv/bin/python -m app.scripts.demo_fixture
"""

import asyncio

from sqlalchemy import select

from app.agent.runner import execute_agent_run
from app.agent.runs import create_agent_run
from app.db.session import SessionLocal
from app.llm.factory import build_provider
from app.models import Role, User, Visit
from app.scripts.seed_demo import DEMO_NOTE, seed_demo
from app.security.principal import CurrentUser, Principal


async def run_demo() -> int:
    if await seed_demo() != 0:
        return 1
    async with SessionLocal() as db:
        user = (
            await db.execute(
                select(User).where(User.email == "sales@bizflow.dev")
            )
        ).scalar_one()
        role = await db.get(Role, user.role_id)
        if role is None:
            print("role missing")
            return 1
        visit = (
            await db.execute(
                select(Visit).where(Visit.raw_notes == DEMO_NOTE)
            )
        ).scalar_one()
        current = CurrentUser(
            id=user.id,
            email=user.email,
            name=user.name,
            role_id=role.id,
            role_code=role.role_code,
            team_id=user.team_id,
            session_id=user.id,
            session_token="fixture-demo",
        )
        principal = Principal(user=current, scope_type="own")
        run = await create_agent_run(db, visit=visit, principal=principal)
        await db.commit()
        await db.refresh(run)
        completed = await execute_agent_run(db, run.id, build_provider())
        if completed is None:
            print("run missing")
            return 1
        print("run", completed.id)
        print("status", completed.status)
        print("provider", completed.provider)
        print("fields", len((completed.diff_snapshot or {}).get("fields", [])))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run_demo()))
