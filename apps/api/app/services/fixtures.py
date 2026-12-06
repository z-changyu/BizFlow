"""Record AgentRuns as replayable fixtures and replay them without a model."""

import json
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.runner import execute_agent_run
from app.agent.runs import _scope_snapshot
from app.core.config import REPO_ROOT, settings
from app.domain.errors import EntityNotFoundError, ReviewStateError
from app.llm.replay import ReplayProvider
from app.models import AgentEvent, AgentRun, ExtractionEvidence
from app.security.principal import Principal
from app.services.access import get_scoped_visit

FIXTURE_VERSION = 1
_FIXTURE_ID = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")


def fixture_path(fixture_id: str) -> Path:
    if not _FIXTURE_ID.match(fixture_id):
        raise ReviewStateError("fixture_id 只能包含字母、数字、下划线、点和短横线")
    root = Path(settings.fixture_dir)
    if not root.is_absolute():
        root = REPO_ROOT / root
    return root / f"{fixture_id}.json"


def _iso(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    return value


async def record_agent_run_fixture(
    db: AsyncSession,
    run_id: uuid.UUID,
    fixture_id: str | None = None,
) -> dict[str, Any]:
    run = await db.get(AgentRun, run_id)
    if run is None:
        raise EntityNotFoundError("AgentRun 不存在")
    if run.status != "completed":
        raise ReviewStateError("只有 completed 的 AgentRun 可以录制")
    events = (
        await db.execute(
            select(AgentEvent)
            .where(AgentEvent.agent_run_id == run.id)
            .order_by(AgentEvent.event_seq)
        )
    ).scalars().all()
    evidence = (
        await db.execute(
            select(ExtractionEvidence)
            .where(ExtractionEvidence.agent_run_id == run.id)
            .order_by(ExtractionEvidence.field_name, ExtractionEvidence.created_at)
        )
    ).scalars().all()
    fixture_id = fixture_id or run.fixture_id or f"agent_run_{run.id}"
    calls = run.llm_calls or [
        {
            "messages": [],
            "json_schema": {},
            "model": run.model,
            "raw_output": run.output_snapshot or {},
            "usage": run.llm_usage,
        }
    ]
    fixture = {
        "fixture_id": fixture_id,
        "fixture_version": FIXTURE_VERSION,
        "created_at": datetime.now(UTC).isoformat(),
        "source": {
            "agent_run_id": str(run.id),
            "visit_id": str(run.visit_id),
            "provider": run.provider,
            "model": run.model,
        },
        "input": run.input_snapshot,
        "llm_calls": calls,
        "output": run.output_snapshot,
        "diff": run.diff_snapshot,
        "events": [
            {
                "event_seq": event.event_seq,
                "event_type": event.event_type,
                "payload": event.payload,
                "created_at": _iso(event.created_at),
            }
            for event in events
        ],
        "evidence": [
            {
                "field_name": row.field_name,
                "source_attachment_id": (
                    str(row.source_attachment_id)
                    if row.source_attachment_id
                    else None
                ),
                "attachment_page_id": (
                    str(row.attachment_page_id)
                    if row.attachment_page_id
                    else None
                ),
                "attachment_block_id": (
                    str(row.attachment_block_id)
                    if row.attachment_block_id
                    else None
                ),
                "source_text": row.source_text,
                "locator_type": row.locator_type,
                "locator": row.locator_json,
                "confidence": (
                    float(row.confidence_score)
                    if row.confidence_score is not None
                    else None
                ),
            }
            for row in evidence
        ],
        "metadata": {
            "prompt_version": run.prompt_version,
            "schema_version": run.schema_version,
            "workflow_version": run.workflow_version,
            "confidence_policy_version": run.confidence_policy_version,
            "llm_usage": run.llm_usage,
            "llm_cost": str(run.llm_cost) if run.llm_cost is not None else None,
            "llm_cost_currency": run.llm_cost_currency,
        },
    }
    path = fixture_path(fixture_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(fixture, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    run.fixture_id = fixture_id
    await db.commit()
    return {
        "fixture_id": fixture_id,
        "path": str(path),
        "event_count": len(events),
        "evidence_count": len(evidence),
    }


def load_fixture(fixture_id: str) -> dict[str, Any]:
    path = fixture_path(fixture_id)
    if not path.exists():
        raise EntityNotFoundError(f"fixture 不存在：{fixture_id}")
    return json.loads(path.read_text(encoding="utf-8"))


async def replay_fixture(
    db: AsyncSession,
    *,
    visit_id: uuid.UUID,
    fixture_id: str,
    principal: Principal,
) -> AgentRun:
    fixture = load_fixture(fixture_id)
    visit = await get_scoped_visit(db, visit_id, principal)
    metadata = fixture.get("metadata") or {}
    source = fixture.get("source") or {}
    run = AgentRun(
        visit_id=visit.id,
        created_by_user_id=principal.user.id,
        scope_snapshot=_scope_snapshot(principal),
        scope_policy_version="v1",
        status="queued",
        review_status="pending",
        provider="replay",
        model=source.get("model"),
        prompt_version=metadata.get("prompt_version"),
        schema_version=metadata.get("schema_version"),
        workflow_version=metadata.get("workflow_version"),
        confidence_policy_version=metadata.get("confidence_policy_version"),
        fixture_id=fixture_id,
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)

    calls = fixture.get("llm_calls") or [
        {
            "messages": [],
            "json_schema": {},
            "model": source.get("model"),
            "raw_output": fixture.get("output") or {},
            "usage": None,
        }
    ]
    result = await execute_agent_run(db, run.id, ReplayProvider(calls))
    if result is None:
        raise EntityNotFoundError("Replay AgentRun 创建失败")
    return result
