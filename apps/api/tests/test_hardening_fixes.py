"""Fixes for amount precision, provider audit accuracy and strict write schemas."""

from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.runner import execute_agent_run
from app.agent.runs import create_agent_run
from app.core.config import settings
from app.llm.fake import FakeProvider
from app.llm.replay import ReplayProvider
from app.models import Team
from app.services.dashboard import money
from tests.helpers import auth_headers, create_customer, create_user, login, seed_role
from tests.test_agent_workflow import _base_extraction, _seed_agent_env


def test_money_quantises_to_two_decimals() -> None:
    assert money(Decimal("7650000.000000000000")) == Decimal("7650000.00")
    assert money(Decimal("1.005")) == Decimal("1.01")
    assert money(Decimal("0")) == Decimal("0.00")
    assert money(None) is None


async def test_metrics_amounts_have_two_decimals(
    client: AsyncClient,
    db_session: AsyncSession,
    org: dict[str, Team],
) -> None:
    """Range amounts use a midpoint; dividing by 2 must not leak 18 decimals."""
    await seed_role(db_session, "sales_manager")
    user = await create_user(
        db_session, email="money@test.dev", role_code="sales_manager",
        team_id=org["root"].id,
    )
    customer = await create_customer(db_session, "金额客户", user, org["root"])
    from tests.helpers import create_opportunity

    await create_opportunity(
        db_session, customer, user, org["root"], name="区间商机"
    )
    headers = auth_headers(await login(client, user.email))

    response = await client.get("/api/dashboard/metrics?days=90", headers=headers)

    assert response.status_code == 200
    body = response.json()
    values = [body.get("amount_total")]
    values += [item.get("amount_total") for item in body.get("stage_distribution", [])]
    values += [item.get("amount_total") for item in body.get("teams", [])]
    for value in values:
        if value is None:
            continue
        assert "." in value, value
        assert len(value.split(".")[1]) == 2, value


async def test_range_amount_midpoint_is_rounded(
    client: AsyncClient,
    db_session: AsyncSession,
    org: dict[str, Team],
) -> None:
    from tests.helpers import create_opportunity

    await seed_role(db_session, "sales_manager")
    user = await create_user(
        db_session, email="range@test.dev", role_code="sales_manager",
        team_id=org["root"].id,
    )
    customer = await create_customer(db_session, "区间客户", user, org["root"])
    opportunity = await create_opportunity(
        db_session, customer, user, org["root"], name="奇数区间"
    )
    opportunity.amount_mode = "range"
    opportunity.amount_min_value = Decimal("1.00")
    opportunity.amount_max_value = Decimal("2.00")
    opportunity.amount_currency = "CNY"
    opportunity.amount_is_estimate = False
    await db_session.flush()
    headers = auth_headers(await login(client, user.email))

    response = await client.get("/api/dashboard/metrics?days=90", headers=headers)

    assert response.status_code == 200
    total = response.json()["amount_total"]
    assert total is not None
    assert len(total.split(".")[1]) == 2


async def test_provider_is_rewritten_to_replay(
    db_session: AsyncSession, org: dict[str, Team]
) -> None:
    """A run created by a LIVE API but executed by a replay worker must say so."""
    env = await _seed_agent_env(db_session, org)
    run = await create_agent_run(
        db_session, visit=env["visit"], principal=env["principal"]
    )
    assert run.provider != "replay"

    result = await execute_agent_run(
        db_session,
        run.id,
        ReplayProvider([{"raw_output": _base_extraction(env)}]),
    )

    assert result is not None
    assert result.status == "completed"
    assert result.provider == "replay"


async def test_provider_is_rewritten_to_fake(
    db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_agent_env(db_session, org)
    run = await create_agent_run(
        db_session, visit=env["visit"], principal=env["principal"]
    )

    result = await execute_agent_run(
        db_session, run.id, FakeProvider([_base_extraction(env)])
    )

    assert result is not None
    assert result.provider == "fake"


async def test_provider_is_rewritten_to_fixture_mode(
    db_session: AsyncSession, org: dict[str, Team], monkeypatch
) -> None:
    monkeypatch.setattr(settings, "app_mode", "FIXTURE")
    env = await _seed_agent_env(db_session, org)
    run = await create_agent_run(
        db_session, visit=env["visit"], principal=env["principal"]
    )

    result = await execute_agent_run(
        db_session,
        run.id,
        ReplayProvider([{"raw_output": _base_extraction(env)}]),
    )

    assert result is not None
    assert result.provider == "replay"


async def test_create_opportunity_rejects_unknown_fields(
    client: AsyncClient,
    db_session: AsyncSession,
    org: dict[str, Team],
) -> None:
    await seed_role(db_session, "sales")
    user = await create_user(
        db_session, email="strict@test.dev", role_code="sales",
        team_id=org["east"].id,
    )
    customer = await create_customer(db_session, "严格客户", user, org["east"])
    headers = auth_headers(await login(client, user.email))

    response = await client.post(
        "/api/opportunities",
        json={
            "customer_id": str(customer.id),
            "name": "带阶段",
            "stage_code": "needs_confirmed",
        },
        headers=headers,
    )

    assert response.status_code == 422
    assert "stage_code" in response.text


async def test_update_opportunity_rejects_unknown_fields(
    client: AsyncClient,
    db_session: AsyncSession,
    org: dict[str, Team],
) -> None:
    from tests.helpers import create_opportunity

    await seed_role(db_session, "sales")
    user = await create_user(
        db_session, email="strict2@test.dev", role_code="sales",
        team_id=org["east"].id,
    )
    customer = await create_customer(db_session, "严格客户2", user, org["east"])
    opportunity = await create_opportunity(
        db_session, customer, user, org["east"], name="待改名"
    )
    headers = auth_headers(await login(client, user.email))

    response = await client.patch(
        f"/api/opportunities/{opportunity.id}",
        json={"base_version": 1, "name": "新名", "bogus": "x"},
        headers=headers,
    )

    assert response.status_code == 422
    assert "bogus" in response.text


@pytest.mark.parametrize(
    ("path", "payload"),
    [
        ("/api/customers", {"name": "客户", "bogus": 1}),
        ("/api/contacts", {"customer_id": "x", "name": "人", "bogus": 1}),
        ("/api/tasks", {"title": "任务", "bogus": 1}),
    ],
)
async def test_other_write_schemas_reject_unknown_fields(
    client: AsyncClient,
    db_session: AsyncSession,
    org: dict[str, Team],
    path: str,
    payload: dict,
) -> None:
    await seed_role(db_session, "sales")
    user = await create_user(
        db_session, email=f"strict-{path.strip('/')[-3:]}@test.dev",
        role_code="sales", team_id=org["east"].id,
    )
    headers = auth_headers(await login(client, user.email))

    response = await client.post(path, json=payload, headers=headers)

    assert response.status_code == 422
    assert "bogus" in response.text
