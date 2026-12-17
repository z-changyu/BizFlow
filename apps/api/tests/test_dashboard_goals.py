"""Dashboard goal targets, achievement rate and time progress tests."""

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Team, Visit
from tests.helpers import (
    auth_headers,
    create_customer,
    create_opportunity,
    create_user,
    login,
    seed_role,
)


async def _seed_goals(db: AsyncSession, org: dict[str, Team]) -> dict:
    await seed_role(db, "sales")
    await seed_role(db, "sales_manager")
    manager = await create_user(
        db,
        email="goal-manager@test.dev",
        role_code="sales_manager",
        team_id=org["root"].id,
    )
    sales = await create_user(
        db,
        email="goal-sales@test.dev",
        role_code="sales",
        team_id=org["east"].id,
    )
    customer = await create_customer(db, "目标客户", sales, org["east"])
    now = datetime.now(UTC)
    for index in range(2):
        db.add(
            Visit(
                customer_id=customer.id,
                owner_user_id=sales.id,
                team_id=org["east"].id,
                visit_at=now - timedelta(days=index + 1),
                status="completed",
                raw_notes=f"目标拜访 {index}",
            )
        )
    known = await create_opportunity(
        db, customer, sales, org["east"], name="赢单商机"
    )
    known.status = "won"
    known.stage_code = "contract_signed"
    known.amount_mode = "single"
    known.amount_value = 200000
    known.amount_currency = "CNY"
    known.amount_is_estimate = False
    unknown = await create_opportunity(
        db, customer, sales, org["east"], name="金额未知商机"
    )
    unknown.status = "won"
    unknown.stage_code = "contract_signed"
    await db.flush()
    return {"manager": manager, "sales": sales, "customer": customer}


def _period() -> tuple[str, str]:
    today = datetime.now(UTC).date()
    return (
        (today - timedelta(days=9)).isoformat(),
        (today + timedelta(days=10)).isoformat(),
    )


async def test_manager_saves_target_and_reads_goal_dashboard(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_goals(db_session, org)
    headers = auth_headers(await login(client, env["manager"].email))
    start, end = _period()

    created = await client.post(
        "/api/dashboard/goals/targets",
        json={
            "metric_key": "visit_count",
            "scope_type": "global",
            "period_start": start,
            "period_end": end,
            "target_value": "5",
            "unit": "次",
            "notes": "本月拜访目标",
        },
        headers=headers,
    )
    assert created.status_code == 201
    assert created.json()["metric_key"] == "visit_count"
    assert created.json()["scope_type"] == "global"

    response = await client.get(
        f"/api/dashboard/goals?period_start={start}&period_end={end}",
        headers=headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["period"]["days"] == 20
    assert body["period"]["elapsed_days"] == 10
    assert body["period"]["time_progress"] == 50.0

    visits = next(
        item for item in body["metrics"] if item["metric_key"] == "visit_count"
    )
    assert visits["current_value"] == "2"
    assert visits["target_value"] == "5.0000"
    assert visits["achievement_rate"] == 40.0
    assert visits["status"] == "slow"
    assert visits["status_text"] == "进度偏慢"
    # No prior-period data means no comparable base, never a fake 0%.
    assert visits["prior_value"] == "0"
    assert visits["yoy_rate"] is None

    amount = next(
        item for item in body["metrics"] if item["metric_key"] == "won_amount"
    )
    assert amount["current_value"] == "200000.00"
    assert amount["known_count"] == 1
    assert amount["unknown_count"] == 1
    assert amount["incomplete"] is True
    assert amount["target_value"] is None
    assert amount["status"] == "neutral"
    assert amount["status_text"] == "暂无可比目标"


async def test_goal_target_upsert_replaces_same_period_and_scope(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_goals(db_session, org)
    headers = auth_headers(await login(client, env["manager"].email))
    start, end = _period()
    payload = {
        "metric_key": "opportunity_created",
        "scope_type": "global",
        "period_start": start,
        "period_end": end,
        "target_value": "3",
    }
    first = await client.post(
        "/api/dashboard/goals/targets", json=payload, headers=headers
    )
    second = await client.post(
        "/api/dashboard/goals/targets",
        json={**payload, "target_value": "8"},
        headers=headers,
    )
    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["id"] == second.json()["id"]

    listed = await client.get("/api/dashboard/goals/targets", headers=headers)
    assert listed.status_code == 200
    rows = [
        item
        for item in listed.json()
        if item["metric_key"] == "opportunity_created"
    ]
    assert len(rows) == 1
    assert rows[0]["target_value"] == "8.0000"


async def test_sales_cannot_write_targets_but_can_read_goals(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_goals(db_session, org)
    headers = auth_headers(await login(client, env["sales"].email))
    start, end = _period()

    forbidden = await client.post(
        "/api/dashboard/goals/targets",
        json={
            "metric_key": "visit_count",
            "scope_type": "global",
            "period_start": start,
            "period_end": end,
            "target_value": "5",
        },
        headers=headers,
    )
    assert forbidden.status_code == 403

    readable = await client.get(
        f"/api/dashboard/goals?period_start={start}&period_end={end}",
        headers=headers,
    )
    assert readable.status_code == 200
    visits = next(
        item
        for item in readable.json()["metrics"]
        if item["metric_key"] == "visit_count"
    )
    assert visits["current_value"] == "2"


async def test_goal_target_rejects_invalid_payload(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_goals(db_session, org)
    headers = auth_headers(await login(client, env["manager"].email))
    start, end = _period()

    unknown_metric = await client.post(
        "/api/dashboard/goals/targets",
        json={
            "metric_key": "not_a_metric",
            "scope_type": "global",
            "period_start": start,
            "period_end": end,
            "target_value": "1",
        },
        headers=headers,
    )
    assert unknown_metric.status_code == 400

    missing_team = await client.post(
        "/api/dashboard/goals/targets",
        json={
            "metric_key": "visit_count",
            "scope_type": "team",
            "period_start": start,
            "period_end": end,
            "target_value": "1",
        },
        headers=headers,
    )
    assert missing_team.status_code == 400


async def test_target_options_lists_metrics_and_scoped_teams(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_goals(db_session, org)
    headers = auth_headers(await login(client, env["manager"].email))

    response = await client.get(
        "/api/dashboard/goals/target-options", headers=headers
    )
    assert response.status_code == 200
    body = response.json()
    assert [item["key"] for item in body["metrics"]] == [
        "visit_count",
        "opportunity_created",
        "won_amount",
    ]
    # The manager sits in the root team, so the whole subtree is selectable.
    assert {item["name"] for item in body["teams"]} == {
        "销售部",
        "华东组",
        "华北组",
    }
    owner_ids = {item["id"] for item in body["owners"]}
    assert str(env["manager"].id) in owner_ids
    assert str(env["sales"].id) in owner_ids


async def test_sales_cannot_read_target_options(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_goals(db_session, org)
    headers = auth_headers(await login(client, env["sales"].email))

    response = await client.get(
        "/api/dashboard/goals/target-options", headers=headers
    )
    assert response.status_code == 403
