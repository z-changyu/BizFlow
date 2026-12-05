"""API contract tests for starting and reading AgentRuns."""

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import Team
from tests.helpers import auth_headers, create_user, login
from tests.test_agent_workflow import _seed_agent_env


async def test_analyze_visit_creates_and_reads_run(
    client: AsyncClient,
    db_session: AsyncSession,
    org: dict[str, Team],
    monkeypatch,
) -> None:
    env = await _seed_agent_env(db_session, org)

    async def fake_enqueue(run_id) -> bool:
        return True

    monkeypatch.setattr(
        "app.api.routes.agent_runs.enqueue_agent_run", fake_enqueue
    )
    headers = auth_headers(await login(client, env["user"].email))

    response = await client.post(
        f"/api/visits/{env['visit'].id}/analyze", headers=headers
    )
    assert response.status_code == 201
    body = response.json()
    assert body["visit_id"] == str(env["visit"].id)
    assert body["status"] == "queued"
    assert body["review_status"] == "pending"
    assert body["provider"] == settings.llm_provider
    assert body["prompt_version"] is not None
    assert body["diff"] is None
    assert body["usage"] is None
    assert body["cost"] is None

    run_id = body["id"]
    listed = await client.get(
        f"/api/visits/{env['visit'].id}/agent-runs", headers=headers
    )
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [run_id]

    fetched = await client.get(f"/api/agent-runs/{run_id}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["id"] == run_id


async def test_agent_run_is_hidden_from_other_team(
    client: AsyncClient,
    db_session: AsyncSession,
    org: dict[str, Team],
    monkeypatch,
) -> None:
    env = await _seed_agent_env(db_session, org)

    async def fake_enqueue(run_id) -> bool:
        return True

    monkeypatch.setattr(
        "app.api.routes.agent_runs.enqueue_agent_run", fake_enqueue
    )
    headers = auth_headers(await login(client, env["user"].email))
    created = await client.post(
        f"/api/visits/{env['visit'].id}/analyze", headers=headers
    )
    run_id = created.json()["id"]

    other = await create_user(
        db_session,
        email="other@test.dev",
        role_code="sales",
        team_id=org["north"].id,
    )
    other_headers = auth_headers(await login(client, other.email))

    assert (
        await client.get(f"/api/agent-runs/{run_id}", headers=other_headers)
    ).status_code == 404
    assert (
        await client.post(
            f"/api/visits/{env['visit'].id}/analyze", headers=other_headers
        )
    ).status_code == 404
