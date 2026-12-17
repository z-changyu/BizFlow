"""P7 visit effectiveness metrics tests."""

import uuid
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    AuditLog,
    FollowupTask,
    OpportunityHistory,
    OpportunityStageEvent,
    Team,
    Visit,
)
from app.security.rbac import ScopeType
from app.services.visit_effectiveness import visit_effectiveness
from tests.helpers import (
    auth_headers,
    create_customer,
    create_opportunity,
    create_user,
    login,
    make_principal,
    seed_role,
)


async def _seed_visits(
    db: AsyncSession, org: dict[str, Team]
) -> dict[str, object]:
    sales_role = await seed_role(db, "sales")
    sales = await create_user(
        db,
        email="effect@test.dev",
        role_code="sales",
        team_id=org["east"].id,
    )
    customer = await create_customer(db, "效能客户", sales, org["east"])
    other_customer = await create_customer(
        db, "无进展客户", sales, org["east"]
    )
    opportunity = await create_opportunity(
        db, customer, sales, org["east"], name="效能商机"
    )
    opportunity.status = "won"
    opportunity.stage_code = "contract_signed"
    now = datetime.now(UTC)
    first = Visit(
        customer_id=customer.id,
        opportunity_id=opportunity.id,
        purpose="needs_confirmed",
        method="onsite",
        owner_user_id=sales.id,
        team_id=org["east"].id,
        visit_at=now - timedelta(days=6),
        status="completed",
    )
    second = Visit(
        customer_id=customer.id,
        opportunity_id=opportunity.id,
        purpose="solution_demo",
        method="remote",
        owner_user_id=sales.id,
        team_id=org["east"].id,
        visit_at=now - timedelta(days=3),
        status="completed",
    )
    other_one = Visit(
        customer_id=other_customer.id,
        owner_user_id=sales.id,
        team_id=org["east"].id,
        visit_at=now - timedelta(days=5),
        status="completed",
    )
    other_two = Visit(
        customer_id=other_customer.id,
        owner_user_id=sales.id,
        team_id=org["east"].id,
        visit_at=now - timedelta(days=2),
        status="completed",
    )
    unlinked = Visit(
        customer_id=other_customer.id,
        owner_user_id=sales.id,
        team_id=org["east"].id,
        visit_at=now - timedelta(days=1),
        status="completed",
    )
    db.add_all([first, second, other_one, other_two, unlinked])
    await db.flush()
    db.add(
        OpportunityStageEvent(
            opportunity_id=opportunity.id,
            from_stage="needs_confirmed",
            to_stage="solution_demo",
            changed_by=sales.id,
            changed_at=now - timedelta(days=4),
            source_visit_id=first.id,
        )
    )
    db.add(
        OpportunityHistory(
            opportunity_id=opportunity.id,
            field_group="amount",
            changed_by=sales.id,
            changed_at=now - timedelta(days=4),
            source_visit_id=first.id,
        )
    )
    await db.flush()
    return {
        "sales": sales,
        "role": sales_role,
        "customer": customer,
        "opportunity": opportunity,
        "visits": [first, second, other_one, other_two, unlinked],
    }


async def test_visit_effectiveness_endpoint(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_visits(db_session, org)
    headers = auth_headers(await login(client, env["sales"].email))

    response = await client.get(
        "/api/dashboard/visit-effectiveness?days=90", headers=headers
    )
    assert response.status_code == 200
    body = response.json()
    summary = body["summary"]
    assert summary["completed_visits"] == 5
    assert summary["covered_customers"] == 2
    assert summary["repeat_groups"] == 2
    assert summary["progressed_groups"] == 1
    assert summary["push_rate"] == 0.5
    assert summary["no_progress_groups"] == 1
    assert summary["linked_visits"] == 2
    assert summary["opportunity_coverage_rate"] == 0.4
    assert summary["effective_visits"] == 1
    assert summary["won_opportunities"] == 1
    assert body["data_quality"]["visits_missing_opportunity"] == 3
    assert body["data_quality"]["visits_missing_purpose"] == 3
    assert body["data_quality"]["visits_missing_method"] == 3
    assert body["repeat_groups"][0]["visit_count"] >= 2
    assert len(body["people"]) == 1
    assert body["people"][0]["visits"] == 5
    assert len(body["teams"]) == 1
    assert len(body["segments"]) == 1


async def test_visit_effectiveness_hr_hides_details(
    db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await _seed_visits(db_session, org)
    hr_role = await seed_role(db_session, "hr_ops")
    hr = await create_user(
        db_session,
        email="effect-hr@test.dev",
        role_code="hr_ops",
        team_id=org["root"].id,
    )
    principal = make_principal(hr, hr_role, ScopeType.ALL)

    result = await visit_effectiveness(db_session, principal, 90)
    assert result.people == []
    assert result.repeat_groups == []
    assert len(result.teams) == 1
    assert result.summary.completed_visits == 5


async def test_visit_effectiveness_filters_by_industry(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_visits(db_session, org)
    headers = auth_headers(await login(client, env["sales"].email))

    response = await client.get(
        "/api/dashboard/visit-effectiveness?days=90&industry=不存在",
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["summary"]["completed_visits"] == 0


async def test_no_progress_followup_tasks_are_idempotent(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_visits(db_session, org)
    headers = auth_headers(await login(client, env["sales"].email))

    first = await client.post(
        "/api/dashboard/visit-effectiveness/follow-up-tasks?days=90",
        headers=headers,
    )
    assert first.status_code == 200
    assert first.json()["created"] == 1
    task = await db_session.scalar(
        select(FollowupTask).where(
            FollowupTask.title.like("跟进「无进展客户%")
        )
    )
    assert task is not None
    assert task.priority == "high"

    second = await client.post(
        "/api/dashboard/visit-effectiveness/follow-up-tasks?days=90",
        headers=headers,
    )
    assert second.status_code == 200
    assert second.json()["created"] == 0
    assert second.json()["skipped"] == 1

    audit = await db_session.scalar(
        select(AuditLog).where(
            AuditLog.action == "visit_effectiveness.tasks_created"
        )
    )
    assert audit is not None


async def test_visit_effectiveness_csv_export(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_visits(db_session, org)
    headers = auth_headers(await login(client, env["sales"].email))

    response = await client.get(
        "/api/dashboard/visit-effectiveness/export?days=90",
        headers=headers,
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    text = response.content.decode("utf-8-sig")
    assert "customer,opportunity,owner,team" in text
    assert "无进展客户" in text

    audit = await db_session.scalar(
        select(AuditLog).where(
            AuditLog.action == "visit_effectiveness.export"
        )
    )
    assert audit is not None


async def test_followup_tasks_can_be_limited_to_one_action(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_visits(db_session, org)
    headers = auth_headers(await login(client, env["sales"].email))

    # The only no-progress group is 2 days old, so it belongs to "routine".
    empty = await client.post(
        "/api/dashboard/visit-effectiveness/follow-up-tasks"
        "?days=90&action=escalate",
        headers=headers,
    )
    assert empty.status_code == 200
    assert empty.json()["created"] == 0
    assert empty.json()["skipped"] == 0

    created = await client.post(
        "/api/dashboard/visit-effectiveness/follow-up-tasks"
        "?days=90&action=routine",
        headers=headers,
    )
    assert created.status_code == 200
    assert created.json()["created"] == 1
    task = await db_session.scalar(
        select(FollowupTask).where(
            FollowupTask.title.like("跟进「无进展客户%")
        )
    )
    assert task is not None
    assert task.idempotency_key is not None
    assert "routine" in task.idempotency_key

    # A second run for the same bucket must not duplicate the task.
    again = await client.post(
        "/api/dashboard/visit-effectiveness/follow-up-tasks"
        "?days=90&action=routine",
        headers=headers,
    )
    assert again.json()["created"] == 0
    assert again.json()["skipped"] == 1


async def test_followup_tasks_reject_progressed_and_unknown_action(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_visits(db_session, org)
    headers = auth_headers(await login(client, env["sales"].email))

    progressed = await client.post(
        "/api/dashboard/visit-effectiveness/follow-up-tasks"
        "?days=90&action=progressed",
        headers=headers,
    )
    assert progressed.status_code == 400
    assert "已推进" in progressed.json()["error"]["message"]

    unknown = await client.post(
        "/api/dashboard/visit-effectiveness/follow-up-tasks"
        "?days=90&action=not-an-action",
        headers=headers,
    )
    assert unknown.status_code == 400


async def test_followup_tasks_do_not_duplicate_legacy_key(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_visits(db_session, org)
    headers = auth_headers(await login(client, env["sales"].email))

    groups = await client.get(
        "/api/dashboard/visit-effectiveness?days=90", headers=headers
    )
    no_progress = next(
        item
        for item in groups.json()["repeat_groups"]
        if not item["progressed"]
    )
    db_session.add(
        FollowupTask(
            opportunity_id=None,
            visit_id=uuid.UUID(no_progress["last_visit_id"]),
            assignee_id=env["sales"].id,
            created_by=env["sales"].id,
            due_at=datetime.now(UTC) + timedelta(days=3),
            title="历史跟进任务",
            status="open",
            priority="high",
            idempotency_key=f"visit-effectiveness:{no_progress['last_visit_id']}",
        )
    )
    await db_session.flush()

    response = await client.post(
        "/api/dashboard/visit-effectiveness/follow-up-tasks"
        "?days=90&action=routine",
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["created"] == 0
    assert response.json()["skipped"] == 1


async def test_visit_effectiveness_api_allows_hr_aggregates(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    """HR reaches the aggregate view through dashboard:read, without detail."""
    await _seed_visits(db_session, org)
    await seed_role(db_session, "hr_ops")
    hr = await create_user(
        db_session,
        email="effect-api-hr@test.dev",
        role_code="hr_ops",
        team_id=org["root"].id,
    )
    headers = auth_headers(await login(client, hr.email))

    response = await client.get(
        "/api/dashboard/visit-effectiveness?days=90", headers=headers
    )

    assert response.status_code == 200
    body = response.json()
    assert body["people"] == []
    assert body["repeat_groups"] == []
    assert body["segments"] == []
    assert body["teams"]
    assert body["summary"]["completed_visits"] > 0


async def test_visit_effectiveness_groups_api_allows_hr(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await _seed_visits(db_session, org)
    await seed_role(db_session, "hr_ops")
    hr = await create_user(
        db_session,
        email="effect-groups-hr@test.dev",
        role_code="hr_ops",
        team_id=org["root"].id,
    )
    headers = auth_headers(await login(client, hr.email))

    response = await client.get(
        "/api/dashboard/visit-effectiveness/groups?days=90", headers=headers
    )

    assert response.status_code == 200
    assert response.json()["items"] == []


async def test_definitions_api_allows_hr(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "hr_ops")
    hr = await create_user(
        db_session,
        email="defs-hr@test.dev",
        role_code="hr_ops",
        team_id=org["root"].id,
    )
    headers = auth_headers(await login(client, hr.email))

    response = await client.get("/api/dashboard/definitions", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["items"]
    assert body["definition_version"]


async def test_visit_effectiveness_export_still_blocks_hr(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    """The CSV export names customers, so it stays business-only."""
    await _seed_visits(db_session, org)
    await seed_role(db_session, "hr_ops")
    hr = await create_user(
        db_session,
        email="export-hr@test.dev",
        role_code="hr_ops",
        team_id=org["root"].id,
    )
    headers = auth_headers(await login(client, hr.email))

    response = await client.get(
        "/api/dashboard/visit-effectiveness/export?days=90", headers=headers
    )

    assert response.status_code == 403


async def test_business_metrics_still_block_hr(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    """Amount-bearing business metrics must stay out of HR reach."""
    await seed_role(db_session, "hr_ops")
    hr = await create_user(
        db_session,
        email="metrics-hr@test.dev",
        role_code="hr_ops",
        team_id=org["root"].id,
    )
    headers = auth_headers(await login(client, hr.email))

    response = await client.get("/api/dashboard/metrics?days=90", headers=headers)

    assert response.status_code == 403
