from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Team
from tests.helpers import auth_headers, create_user, login, seed_role


async def test_opportunity_create_patch_and_stage_events(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "sales")
    sales = await create_user(
        db_session, email="sales@test.dev", role_code="sales", team_id=org["east"].id
    )
    headers = auth_headers(await login(client, sales.email))

    customer = await client.post(
        "/api/customers", json={"name": "客户"}, headers=headers
    )
    customer_id = customer.json()["id"]

    created = await client.post(
        "/api/opportunities",
        json={"customer_id": customer_id, "name": "一期项目"},
        headers=headers,
    )
    assert created.status_code == 201
    body = created.json()
    assert body["stage_code"] == "initial_contact"
    assert body["status"] == "open"
    assert body["amount_mode"] == "unknown"
    assert body["expected_close_precision"] == "unknown"
    assert body["version"] == 1
    opportunity_id = body["id"]

    patched = await client.patch(
        f"/api/opportunities/{opportunity_id}",
        json={
            "base_version": 1,
            "stage_code": "needs_confirmed",
            "amount_group": {
                "mode": "single",
                "value": "800000",
                "currency": "CNY",
                "is_estimate": True,
                "input_unit": "ten_thousand",
                "source_text": "约 80 万",
            },
            "expected_close_group": {
                "start": "2027-01-01",
                "end": "2027-06-30",
                "precision": "half_year",
                "source_text": "明年上半年",
                "anchor_date": "2026-12-04",
            },
        },
        headers=headers,
    )
    assert patched.status_code == 200
    result = patched.json()
    assert set(result["changed_groups"]) == {"stage", "amount", "expected_close"}
    assert result["opportunity"]["version"] == 2
    assert result["opportunity"]["stage_code"] == "needs_confirmed"
    assert result["opportunity"]["amount_mode"] == "single"
    assert result["opportunity"]["amount_value"] == "800000.00"
    assert result["opportunity"]["amount_currency"] == "CNY"
    assert result["opportunity"]["expected_close_start"] == "2027-01-01"

    events = await client.get(f"/api/opportunities/{opportunity_id}/stage-events")
    assert events.status_code == 200
    assert len(events.json()) == 1
    assert events.json()[0]["from_stage"] == "initial_contact"
    assert events.json()[0]["to_stage"] == "needs_confirmed"

    listed = await client.get("/api/opportunities?stage_code=needs_confirmed")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [opportunity_id]


async def test_opportunity_patch_accepts_range_amount(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "sales")
    sales = await create_user(
        db_session, email="sales@test.dev", role_code="sales", team_id=org["east"].id
    )
    headers = auth_headers(await login(client, sales.email))
    customer = await client.post(
        "/api/customers", json={"name": "客户"}, headers=headers
    )
    opportunity = await client.post(
        "/api/opportunities",
        json={"customer_id": customer.json()["id"], "name": "区间项目"},
        headers=headers,
    )

    patched = await client.patch(
        f"/api/opportunities/{opportunity.json()['id']}",
        json={
            "base_version": 1,
            "amount_group": {
                "mode": "range",
                "min": "800000",
                "max": "1000000",
                "currency": "CNY",
                "is_estimate": True,
            },
        },
        headers=headers,
    )

    assert patched.status_code == 200
    opportunity_body = patched.json()["opportunity"]
    assert opportunity_body["amount_value"] is None
    assert opportunity_body["amount_min_value"] == "800000.00"
    assert opportunity_body["amount_max_value"] == "1000000.00"


async def test_opportunity_patch_rejects_stale_version(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "sales")
    sales = await create_user(
        db_session, email="sales@test.dev", role_code="sales", team_id=org["east"].id
    )
    headers = auth_headers(await login(client, sales.email))
    customer = await client.post(
        "/api/customers", json={"name": "客户"}, headers=headers
    )
    opportunity = await client.post(
        "/api/opportunities",
        json={"customer_id": customer.json()["id"], "name": "商机"},
        headers=headers,
    )

    conflict = await client.patch(
        f"/api/opportunities/{opportunity.json()['id']}",
        json={"base_version": 99, "name": "冲突"},
        headers=headers,
    )

    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "conflict"


async def test_opportunity_patch_rejects_incomplete_amount(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "sales")
    sales = await create_user(
        db_session, email="sales@test.dev", role_code="sales", team_id=org["east"].id
    )
    headers = auth_headers(await login(client, sales.email))
    customer = await client.post(
        "/api/customers", json={"name": "客户"}, headers=headers
    )
    opportunity = await client.post(
        "/api/opportunities",
        json={"customer_id": customer.json()["id"], "name": "商机"},
        headers=headers,
    )

    response = await client.patch(
        f"/api/opportunities/{opportunity.json()['id']}",
        json={
            "base_version": 1,
            "amount_group": {
                "mode": "single",
                "value": "800000",
                "is_estimate": True,
            },
        },
        headers=headers,
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_failed"


async def test_opportunity_patch_hides_other_team(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "sales")
    sales = await create_user(
        db_session, email="sales@test.dev", role_code="sales", team_id=org["east"].id
    )
    other = await create_user(
        db_session, email="other@test.dev", role_code="sales", team_id=org["north"].id
    )

    sales_headers = auth_headers(await login(client, sales.email))
    customer = await client.post(
        "/api/customers", json={"name": "客户"}, headers=sales_headers
    )
    opportunity = await client.post(
        "/api/opportunities",
        json={"customer_id": customer.json()["id"], "name": "商机"},
        headers=sales_headers,
    )

    other_headers = auth_headers(await login(client, other.email))
    response = await client.patch(
        f"/api/opportunities/{opportunity.json()['id']}",
        json={"base_version": 1, "name": "越权修改"},
        headers=other_headers,
    )

    assert response.status_code == 404
