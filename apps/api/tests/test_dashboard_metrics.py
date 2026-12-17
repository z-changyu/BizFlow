"""P5 dashboard metrics and HR whitelist tests."""

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    AuditLog,
    FollowupTask,
    OpportunityStageEvent,
    Team,
    Visit,
)
from tests.helpers import (
    auth_headers,
    create_customer,
    create_opportunity,
    create_user,
    login,
    seed_role,
)


async def _seed_metrics(
    db: AsyncSession, org: dict[str, Team]
) -> dict:
    await seed_role(db, "sales")
    await seed_role(db, "sales_manager")
    await seed_role(db, "hr_ops")
    sales = await create_user(
        db,
        email="metrics-sales@test.dev",
        role_code="sales",
        team_id=org["east"].id,
    )
    manager = await create_user(
        db,
        email="metrics-manager@test.dev",
        role_code="sales_manager",
        team_id=org["root"].id,
    )
    hr = await create_user(
        db,
        email="metrics-hr@test.dev",
        role_code="hr_ops",
        team_id=org["root"].id,
    )
    customer = await create_customer(db, "指标客户", sales, org["east"])
    opportunity = await create_opportunity(
        db, customer, sales, org["east"], name="指标商机"
    )
    now = datetime.now(UTC)
    opportunity.stage_code = "needs_confirmed"
    opportunity.amount_mode = "single"
    opportunity.amount_value = 100000
    opportunity.amount_currency = "CNY"
    opportunity.amount_is_estimate = False
    opportunity.created_at = now - timedelta(days=10)
    visit = Visit(
        customer_id=customer.id,
        owner_user_id=sales.id,
        team_id=org["east"].id,
        visit_at=now - timedelta(days=2),
        raw_notes="指标测试拜访",
        status="completed",
    )
    db.add(visit)
    db.add(
        OpportunityStageEvent(
            opportunity_id=opportunity.id,
            from_stage="initial_contact",
            to_stage="needs_confirmed",
            changed_by=sales.id,
            changed_at=now - timedelta(days=5),
            source_visit_id=visit.id,
        )
    )
    db.add_all(
        [
            FollowupTask(
                opportunity_id=opportunity.id,
                assignee_id=sales.id,
                created_by=sales.id,
                due_at=now - timedelta(days=1),
                title="逾期任务",
                status="open",
                priority="high",
            ),
            FollowupTask(
                opportunity_id=opportunity.id,
                assignee_id=sales.id,
                created_by=sales.id,
                due_at=now - timedelta(days=3),
                title="已完成任务",
                status="done",
                priority="normal",
            ),
        ]
    )
    await db.flush()
    return {
        "sales": sales,
        "manager": manager,
        "hr": hr,
        "customer": customer,
        "opportunity": opportunity,
    }


async def test_business_metrics_are_scoped_and_computed(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_metrics(db_session, org)
    headers = auth_headers(await login(client, env["sales"].email))

    response = await client.get("/api/dashboard/metrics?days=30", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert len(body["visit_trend"]) == 30
    assert sum(item["count"] for item in body["visit_trend"]) == 1
    stage = next(
        item for item in body["stage_distribution"]
        if item["stage_code"] == "needs_confirmed"
    )
    assert stage["count"] == 1
    assert stage["amount_total"] == "100000.00"
    assert body["amount_total"] == "100000.00"
    assert body["amount_known_count"] == 1
    assert body["amount_unknown_count"] == 0
    assert body["tasks"]["open_count"] == 1
    assert body["tasks"]["overdue_count"] == 1
    assert body["tasks"]["overdue_rate"] == 1.0
    assert body["tasks"]["completed_in_range"] == 1
    assert body["teams"] == []
    assert {item["stage_code"] for item in body["stage_dwell"]} >= {
        "initial_contact",
        "needs_confirmed",
    }


async def test_manager_metrics_include_team_rows(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_metrics(db_session, org)
    headers = auth_headers(await login(client, env["manager"].email))

    response = await client.get("/api/dashboard/metrics?days=30", headers=headers)
    assert response.status_code == 200
    body = response.json()
    east = next(item for item in body["teams"] if item["team_name"] == "华东组")
    assert east["opportunity_count"] == 1
    assert east["amount_total"] == "100000.00"
    assert east["overdue_task_count"] == 1

    summary = await client.get(
        "/api/dashboard/opportunity-stage-summary?days=30",
        headers=headers,
    )
    assert summary.status_code == 200
    stages = {item["stage_code"]: item for item in summary.json()}
    assert stages["needs_confirmed"]["count"] == 1
    assert stages["needs_confirmed"]["amount_total"] == "100000.00"


def _iso_z(value: datetime) -> str:
    """Query-safe UTC instant: a trailing Z avoids '+' being read as a space."""
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


async def test_metrics_snapshot_is_reproducible_with_as_of(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_metrics(db_session, org)
    headers = auth_headers(await login(client, env["manager"].email))
    past = datetime.now(UTC) - timedelta(days=10)

    first = await client.get(
        f"/api/dashboard/metrics?days=30&as_of={_iso_z(past)}", headers=headers
    )
    second = await client.get(
        f"/api/dashboard/metrics?days=30&as_of={_iso_z(past)}", headers=headers
    )
    assert first.status_code == 200
    # Same as_of must give a byte-identical snapshot, dwell included.
    assert first.json() == second.json()

    body = first.json()
    assert body["end_date"] == past.date().isoformat()
    # The overdue task was not overdue yet at that instant.
    assert body["tasks"]["open_count"] == 1
    assert body["tasks"]["overdue_count"] == 0
    assert body["tasks"]["overdue_rate"] == 0.0

    # Without as_of the same dashboard sees the task as overdue.
    live = await client.get("/api/dashboard/metrics?days=30", headers=headers)
    assert live.json()["tasks"]["overdue_count"] == 1


async def test_hr_dashboard_has_no_amounts_and_suppresses_small_teams(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_metrics(db_session, org)
    second = await create_opportunity(
        db_session,
        env["customer"],
        env["sales"],
        org["east"],
        name="指标商机二",
    )
    db_session.add(
        Visit(
            customer_id=env["customer"].id,
            owner_user_id=env["sales"].id,
            team_id=org["east"].id,
            visit_at=datetime.now(UTC) - timedelta(days=3),
            raw_notes="第二拜访",
            status="completed",
        )
    )
    await db_session.flush()
    assert second.id
    headers = auth_headers(await login(client, env["hr"].email))

    response = await client.get("/api/dashboard/hr?days=30", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert "amount" not in response.text
    assert "customer" not in response.text
    assert [item["team_name"] for item in body["teams"]] == ["华东组"]
    assert body["suppressed_team_count"] >= 1
    assert body["teams"][0]["stage_distribution"] == {
        "initial_contact": 1,
        "needs_confirmed": 1,
    }


async def test_hr_can_export_csv_and_audit(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_metrics(db_session, org)
    headers = auth_headers(await login(client, env["hr"].email))

    response = await client.get(
        "/api/dashboard/hr/export?days=30", headers=headers
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    text = response.content.decode("utf-8-sig")
    assert "team,members,visits,opportunities" in text

    audit = await db_session.scalar(
        select(AuditLog).where(AuditLog.action == "hr.export")
    )
    assert audit is not None
    assert audit.after_snapshot["days"] == 30


async def test_business_user_cannot_read_hr_dashboard(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_metrics(db_session, org)
    headers = auth_headers(await login(client, env["sales"].email))

    response = await client.get("/api/dashboard/hr", headers=headers)
    assert response.status_code == 403


async def test_hr_can_record_baseline_and_business_can_read(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_metrics(db_session, org)
    hr_headers = auth_headers(await login(client, env["hr"].email))
    created = await client.post(
        "/api/dashboard/baselines",
        json={
            "metric_key": "handoff_count",
            "value": "12.5",
            "unit": "次/周",
            "sample_size": 4,
            "notes": "两周人工记录",
        },
        headers=hr_headers,
    )
    assert created.status_code == 201
    assert created.json()["metric_key"] == "handoff_count"
    assert created.json()["value"] == "12.5000"

    sales_headers = auth_headers(await login(client, env["sales"].email))
    listed = await client.get("/api/dashboard/baselines", headers=sales_headers)
    assert listed.status_code == 200
    assert listed.json()[0]["metric_key"] == "handoff_count"

    forbidden = await client.post(
        "/api/dashboard/baselines",
        json={"metric_key": "x", "value": "1", "unit": "次"},
        headers=sales_headers,
    )
    assert forbidden.status_code == 403
