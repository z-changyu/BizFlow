"""List endpoints expose the unpaginated total through X-Total-Count."""

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import FollowupTask, Team, User, Visit
from tests.helpers import (
    create_customer,
    create_opportunity,
    create_user,
    login,
    seed_role,
)

TOTAL_HEADER = "X-Total-Count"


async def _seed(
    client: AsyncClient, db: AsyncSession, org: dict[str, Team]
) -> tuple[User, list[object]]:
    await seed_role(db, "sales")
    sales = await create_user(
        db, email="paging@test.dev", role_code="sales", team_id=org["east"].id
    )
    customers = [
        await create_customer(db, f"分页客户 {index}", sales, org["east"])
        for index in range(3)
    ]
    await db.flush()
    # Login so the shared client keeps the session cookie for the GET calls.
    await login(client, sales.email)
    return sales, customers


async def test_customer_list_reports_total_and_slices_pages(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await _seed(client, db_session, org)

    first = await client.get("/api/customers?limit=2&offset=0")
    assert first.status_code == 200
    assert len(first.json()) == 2
    assert first.headers[TOTAL_HEADER] == "3"

    second = await client.get("/api/customers?limit=2&offset=2")
    assert len(second.json()) == 1
    assert second.headers[TOTAL_HEADER] == "3"

    # Pages must not overlap.
    first_ids = {item["id"] for item in first.json()}
    second_ids = {item["id"] for item in second.json()}
    assert first_ids.isdisjoint(second_ids)

    # The total follows the same filters as the page.
    filtered = await client.get("/api/customers?q=分页客户 1&limit=2")
    assert len(filtered.json()) == 1
    assert filtered.headers[TOTAL_HEADER] == "1"


async def test_visit_and_opportunity_lists_report_total(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    sales, customers = await _seed(client, db_session, org)
    now = datetime.now(UTC)
    for index in range(3):
        db_session.add(
            Visit(
                customer_id=customers[0].id,
                owner_user_id=sales.id,
                team_id=org["east"].id,
                visit_at=now - timedelta(days=index + 1),
                status="completed",
                raw_notes=f"分页拜访 {index}",
            )
        )
        await create_opportunity(
            db_session,
            customers[0],
            sales,
            org["east"],
            name=f"分页商机 {index}",
        )
    await db_session.flush()

    visits = await client.get("/api/visits?limit=2")
    assert visits.status_code == 200
    assert len(visits.json()) == 2
    assert visits.headers[TOTAL_HEADER] == "3"

    opportunities = await client.get("/api/opportunities?limit=2")
    assert opportunities.status_code == 200
    assert len(opportunities.json()) == 2
    assert opportunities.headers[TOTAL_HEADER] == "3"


async def test_task_list_total_follows_status_filter(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    sales, _customers = await _seed(client, db_session, org)
    now = datetime.now(UTC)
    for index in range(3):
        db_session.add(
            FollowupTask(
                assignee_id=sales.id,
                created_by=sales.id,
                due_at=now + timedelta(days=index),
                title=f"分页任务 {index}",
                status="done" if index == 0 else "open",
                priority="normal",
                idempotency_key=f"paging-task-{index}",
            )
        )
    await db_session.flush()

    everything = await client.get("/api/tasks?limit=2")
    assert everything.status_code == 200
    assert len(everything.json()) == 2
    assert everything.headers[TOTAL_HEADER] == "3"

    open_only = await client.get("/api/tasks?status=open&limit=2")
    assert len(open_only.json()) == 2
    assert open_only.headers[TOTAL_HEADER] == "2"

    done_only = await client.get("/api/tasks?status=done&limit=2")
    assert len(done_only.json()) == 1
    assert done_only.headers[TOTAL_HEADER] == "1"
