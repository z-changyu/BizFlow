"""Agent worker job wrapper tests."""

import worker.agent as worker_agent
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.runs import create_agent_run
from app.llm.base import LLMConfigError
from app.llm.fake import FakeProvider
from app.models import AgentRun, Team
from tests.test_agent_workflow import _base_extraction, _seed_agent_env


class _SessionScope:
    """Reuse the test transaction instead of opening SessionLocal."""

    def __init__(self, session: AsyncSession):
        self._session = session

    async def __aenter__(self) -> AsyncSession:
        return self._session

    async def __aexit__(self, exc_type, exc, tb) -> bool:
        return False


async def test_run_agent_job_completes(
    db_session: AsyncSession,
    org: dict[str, Team],
    monkeypatch,
) -> None:
    env = await _seed_agent_env(db_session, org)
    run = await create_agent_run(
        db_session, visit=env["visit"], principal=env["principal"]
    )
    monkeypatch.setattr(
        worker_agent, "SessionLocal", lambda: _SessionScope(db_session)
    )
    monkeypatch.setattr(
        worker_agent, "build_provider", lambda: FakeProvider([_base_extraction(env)])
    )

    result = await worker_agent.run_agent(None, str(run.id))

    assert result == {"run_id": str(run.id), "status": "completed"}
    refreshed = await db_session.get(AgentRun, run.id)
    assert refreshed is not None
    assert refreshed.status == "completed"


async def test_run_agent_marks_config_error_failed(
    db_session: AsyncSession,
    org: dict[str, Team],
    monkeypatch,
) -> None:
    env = await _seed_agent_env(db_session, org)
    run = await create_agent_run(
        db_session, visit=env["visit"], principal=env["principal"]
    )
    monkeypatch.setattr(
        worker_agent, "SessionLocal", lambda: _SessionScope(db_session)
    )

    def fail() -> None:
        raise LLMConfigError("LLM_API_KEY 未配置")

    monkeypatch.setattr(worker_agent, "build_provider", fail)

    result = await worker_agent.run_agent(None, str(run.id))

    assert result == {"run_id": str(run.id), "status": "failed"}
    refreshed = await db_session.get(AgentRun, run.id)
    assert refreshed is not None
    assert refreshed.status == "failed"
    assert refreshed.output_snapshot["error"]["code"] == "llm_config_error"
