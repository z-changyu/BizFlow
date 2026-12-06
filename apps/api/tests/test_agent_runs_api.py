"""API contract tests for starting and reading AgentRuns."""

from decimal import Decimal

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.runner import execute_agent_run
from app.agent.runs import create_agent_run
from app.core.config import settings
from app.llm.base import LLMUsage
from app.llm.fake import FakeProvider
from app.models import Team
from tests.helpers import auth_headers, create_user, login
from tests.test_agent_workflow import _base_extraction, _seed_agent_env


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


async def test_events_stream_resumes_from_last_event_id(
    client: AsyncClient,
    db_session: AsyncSession,
    org: dict[str, Team],
    monkeypatch,
) -> None:
    from contextlib import asynccontextmanager

    from app.api.routes import agent_runs as agent_runs_route

    @asynccontextmanager
    async def same_session():
        yield db_session

    monkeypatch.setattr(agent_runs_route, "SessionLocal", same_session)
    env = await _seed_agent_env(db_session, org)
    run = await create_agent_run(
        db_session, visit=env["visit"], principal=env["principal"]
    )
    completed = await execute_agent_run(
        db_session, run.id, FakeProvider([_base_extraction(env)])
    )
    assert completed is not None
    headers = auth_headers(await login(client, env["user"].email))

    async with client.stream(
        "GET",
        f"/api/agent-runs/{run.id}/events",
        headers={**headers, "Last-Event-ID": "2"},
    ) as response:
        body = await response.aread()

    text = body.decode()
    assert response.status_code == 200
    assert "id: 1\n" not in text
    assert "id: 2\n" not in text
    assert "id: 3\n" in text


async def test_agent_run_api_returns_usage_and_cost(
    client: AsyncClient,
    db_session: AsyncSession,
    org: dict[str, Team],
    monkeypatch,
) -> None:
    env = await _seed_agent_env(db_session, org)
    monkeypatch.setattr(
        settings, "llm_input_price_per_million", Decimal("2")
    )
    monkeypatch.setattr(
        settings, "llm_output_price_per_million", Decimal("8")
    )
    monkeypatch.setattr(settings, "llm_cost_currency", "CNY")
    provider = FakeProvider(
        [_base_extraction(env)],
        usages=[
            LLMUsage(
                prompt_tokens=1000,
                completion_tokens=500,
                total_tokens=1500,
            )
        ],
    )
    run = await create_agent_run(
        db_session, visit=env["visit"], principal=env["principal"]
    )
    await execute_agent_run(db_session, run.id, provider)

    headers = auth_headers(await login(client, env["user"].email))
    response = await client.get(f"/api/agent-runs/{run.id}", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["usage"] == {
        "prompt_tokens": 1000,
        "completion_tokens": 500,
        "total_tokens": 1500,
        "cached_tokens": 0,
        "calls": 1,
    }
    assert body["cost"] == "0.0060"
    assert body["cost_currency"] == "CNY"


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
