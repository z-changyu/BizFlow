"""Fixture recording and replay tests; no external model calls."""

import json

from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.runner import execute_agent_run
from app.agent.runs import create_agent_run
from app.core.config import settings
from app.llm.base import LLMUsage
from app.llm.factory import build_provider
from app.llm.fake import FakeProvider
from app.llm.replay import ReplayProvider
from app.models import (
    FollowupTask,
    Opportunity,
    OpportunityHistory,
    OutboxEvent,
    Team,
)
from app.services.fixtures import record_agent_run_fixture, replay_fixture
from tests.helpers import (
    auth_headers,
    create_user,
    login,
    seed_role,
)
from tests.test_agent_workflow import _base_extraction, _seed_agent_env


async def _business_counts(db: AsyncSession) -> dict[str, int]:
    return {
        "opportunities": await db.scalar(
            select(func.count()).select_from(Opportunity)
        )
        or 0,
        "history": await db.scalar(
            select(func.count()).select_from(OpportunityHistory)
        )
        or 0,
        "tasks": await db.scalar(
            select(func.count()).select_from(FollowupTask)
        )
        or 0,
        "outbox": await db.scalar(
            select(func.count()).select_from(OutboxEvent)
        )
        or 0,
    }


async def test_record_and_replay_fixture(
    db_session: AsyncSession, org: dict[str, Team], tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "fixture_dir", str(tmp_path))
    env = await _seed_agent_env(db_session, org)
    provider = FakeProvider(
        [_base_extraction(env)],
        usages=[
            LLMUsage(
                prompt_tokens=100,
                completion_tokens=50,
                total_tokens=150,
            )
        ],
    )
    run = await create_agent_run(
        db_session, visit=env["visit"], principal=env["principal"]
    )
    completed = await execute_agent_run(db_session, run.id, provider)
    assert completed is not None
    original_diff = completed.diff_snapshot
    assert completed.llm_calls

    recorded = await record_agent_run_fixture(
        db_session, completed.id, "fixture_test_v1"
    )
    path = tmp_path / "fixture_test_v1.json"
    assert path.exists()
    assert recorded["event_count"] >= 1
    fixture = json.loads(path.read_text(encoding="utf-8"))
    assert fixture["fixture_id"] == "fixture_test_v1"
    assert fixture["input"] is not None
    assert fixture["output"] is not None
    assert fixture["diff"] == original_diff
    assert fixture["llm_calls"]
    assert fixture["events"]
    assert fixture["evidence"]

    baseline = await _business_counts(db_session)
    replay_one = await replay_fixture(
        db_session,
        visit_id=env["visit"].id,
        fixture_id="fixture_test_v1",
        principal=env["principal"],
    )
    replay_two = await replay_fixture(
        db_session,
        visit_id=env["visit"].id,
        fixture_id="fixture_test_v1",
        principal=env["principal"],
    )

    assert replay_one.status == "completed"
    assert replay_one.provider == "replay"
    assert replay_one.fixture_id == "fixture_test_v1"
    assert replay_one.diff_snapshot == original_diff
    assert replay_two.diff_snapshot == replay_one.diff_snapshot
    assert replay_one.llm_cost is None
    assert await _business_counts(db_session) == baseline


async def test_fixture_mode_runs_without_network(
    db_session: AsyncSession, org: dict[str, Team], monkeypatch
) -> None:
    monkeypatch.setattr(settings, "app_mode", "FIXTURE")
    monkeypatch.setattr(settings, "fixture_default_id", "visit_basic_v1")
    env = await _seed_agent_env(db_session, org)
    provider = build_provider()
    assert isinstance(provider, ReplayProvider)

    run = await create_agent_run(
        db_session, visit=env["visit"], principal=env["principal"]
    )
    completed = await execute_agent_run(db_session, run.id, provider)

    assert completed is not None
    assert completed.status == "completed"
    assert completed.output_snapshot is not None
    assert completed.llm_cost is None


async def test_fixture_api_record_and_replay(
    client: AsyncClient,
    db_session: AsyncSession,
    org: dict[str, Team],
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setattr(settings, "fixture_dir", str(tmp_path))
    env = await _seed_agent_env(db_session, org)
    await seed_role(db_session, "admin")
    admin = await create_user(
        db_session,
        email="fixture-admin@test.dev",
        role_code="admin",
        team_id=org["root"].id,
    )
    provider = FakeProvider([_base_extraction(env)])
    run = await create_agent_run(
        db_session, visit=env["visit"], principal=env["principal"]
    )
    completed = await execute_agent_run(db_session, run.id, provider)
    assert completed is not None

    headers = auth_headers(await login(client, admin.email))
    recorded = await client.post(
        f"/api/agent-runs/{completed.id}/fixture",
        json={"fixture_id": "api_fixture_v1"},
        headers=headers,
    )
    assert recorded.status_code == 200
    assert recorded.json()["fixture_id"] == "api_fixture_v1"
    assert recorded.json()["event_count"] >= 1

    replayed = await client.post(
        f"/api/visits/{env['visit'].id}/replay",
        json={"fixture_id": "api_fixture_v1"},
        headers=headers,
    )
    assert replayed.status_code == 200
    body = replayed.json()
    assert body["provider"] == "replay"
    assert body["status"] == "completed"
    assert body["diff"] == completed.diff_snapshot
