"""Visit opportunity backfill test."""

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Team, Visit
from app.scripts.backfill_visit_links import backfill_visit_links
from tests.helpers import (
    create_customer,
    create_opportunity,
    create_user,
    seed_role,
)


async def test_backfill_only_unique_customer_opportunity(
    db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "sales")
    sales = await create_user(
        db_session,
        email="backfill@test.dev",
        role_code="sales",
        team_id=org["east"].id,
    )
    unique_customer = await create_customer(
        db_session, "唯一商机客户", sales, org["east"]
    )
    unique_opportunity = await create_opportunity(
        db_session, unique_customer, sales, org["east"], name="唯一商机"
    )
    multi_customer = await create_customer(
        db_session, "多商机客户", sales, org["east"]
    )
    await create_opportunity(
        db_session, multi_customer, sales, org["east"], name="商机一"
    )
    await create_opportunity(
        db_session, multi_customer, sales, org["east"], name="商机二"
    )
    unique_visit = Visit(
        customer_id=unique_customer.id,
        owner_user_id=sales.id,
        team_id=org["east"].id,
        visit_at=datetime.now(UTC),
        status="completed",
    )
    multi_visit = Visit(
        customer_id=multi_customer.id,
        owner_user_id=sales.id,
        team_id=org["east"].id,
        visit_at=datetime.now(UTC),
        status="completed",
    )
    db_session.add_all([unique_visit, multi_visit])
    await db_session.flush()

    result = await backfill_visit_links(db_session, apply=True)

    assert result.scanned == 2
    assert result.linked == 1
    assert result.skipped == 1
    await db_session.refresh(unique_visit)
    await db_session.refresh(multi_visit)
    assert unique_visit.opportunity_id == unique_opportunity.id
    assert multi_visit.opportunity_id is None
