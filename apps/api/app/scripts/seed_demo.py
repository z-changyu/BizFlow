"""Seed a visit for the P6 FIXTURE demo without calling any model."""

import asyncio
from datetime import UTC, datetime

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import Customer, User, Visit
from app.scripts.seed import seed

DEMO_NOTE = "P6 FIXTURE 演示：客户确认需求，预算 80 万，计划明年上半年签约。"


async def seed_demo() -> int:
    result = await seed()
    if result != 0:
        return result
    async with SessionLocal() as db:
        sales = (
            await db.execute(
                select(User).where(User.email == "sales@bizflow.dev")
            )
        ).scalar_one()
        customer = (
            await db.execute(
                select(Customer).where(
                    Customer.name == "华东制造",
                    Customer.owner_user_id == sales.id,
                )
            )
        ).scalar_one()
        visit = (
            await db.execute(
                select(Visit).where(
                    Visit.customer_id == customer.id,
                    Visit.raw_notes == DEMO_NOTE,
                )
            )
        ).scalar_one_or_none()
        if visit is None:
            visit = Visit(
                customer_id=customer.id,
                owner_user_id=sales.id,
                team_id=sales.team_id,
                visit_at=datetime.now(UTC),
                raw_notes=DEMO_NOTE,
                status="completed",
            )
            db.add(visit)
            await db.commit()
            await db.refresh(visit)
            print("created demo visit", visit.id)
        else:
            print("exists demo visit", visit.id)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(seed_demo()))
