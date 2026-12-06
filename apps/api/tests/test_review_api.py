"""P4 Review API: idempotency, atomic writes, outbox and notifications."""

from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.errors import PermissionDeniedError
from app.models import (
    AuditLog,
    FollowupTask,
    IdempotencyRecord,
    Opportunity,
    OpportunityFieldProvenance,
    OpportunityHistory,
    OpportunityStageEvent,
    OutboxEvent,
    RolePermission,
    Team,
)
from app.schemas.review import ReviewRequest
from app.security.rbac import PermissionKey
from app.services.review import ReviewService
from tests.helpers import auth_headers, create_user, login
from tests.test_agent_workflow import (
    _base_extraction,
    _run,
    _sample_amount_missing_currency,
    _seed_agent_env,
)


def _review_headers(login_response) -> dict[str, str]:
    return auth_headers(login_response)


@pytest.fixture(autouse=True)
def _no_notify_enqueue(monkeypatch):
    async def noop() -> bool:
        return True

    monkeypatch.setattr(
        "app.api.routes.agent_runs.enqueue_notify_delivery", noop
    )


async def _count(db: AsyncSession, model) -> int:
    return await db.scalar(select(func.count()).select_from(model)) or 0


async def _remove_permission(
    db: AsyncSession, role_id, key: PermissionKey
) -> None:
    row = await db.get(RolePermission, (role_id, key.value))
    assert row is not None
    await db.delete(row)
    await db.flush()


async def test_approve_is_idempotent_and_writes_everything(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_agent_env(db_session, org)
    run, _ = await _run(db_session, env, _base_extraction(env))
    headers = _review_headers(await login(client, env["user"].email))
    headers["Idempotency-Key"] = "review-key-1"
    payload = {"decision": "approve", "base_opportunity_version": 1}

    response = await client.post(
        f"/api/agent-runs/{run.id}/review", json=payload, headers=headers
    )
    assert response.status_code == 200
    body = response.json()
    assert body["review_status"] == "approved"
    assert body["replayed"] is False
    assert body["opportunity"]["stage_code"] == "needs_confirmed"
    assert body["opportunity"]["version"] == 2
    assert set(body["changed_groups"]) == {"stage", "amount", "expected_close"}
    assert len(body["task_ids"]) == 1

    opportunity = await db_session.get(Opportunity, env["opportunity"].id)
    await db_session.refresh(opportunity)
    assert opportunity.stage_code == "needs_confirmed"
    assert opportunity.amount_mode == "single"
    assert opportunity.amount_value == Decimal("800000.00")
    assert opportunity.amount_currency == "CNY"
    assert opportunity.expected_close_precision == "half_year"

    history = (
        await db_session.execute(
            select(OpportunityHistory).where(
                OpportunityHistory.opportunity_id == opportunity.id
            )
        )
    ).scalars().all()
    assert {item.field_group for item in history} == {
        "stage",
        "amount",
        "expected_close",
    }
    assert all(str(item.agent_run_id) == str(run.id) for item in history)
    assert all(item.review_idempotency_id is not None for item in history)

    stage_events = (
        await db_session.execute(
            select(OpportunityStageEvent).where(
                OpportunityStageEvent.opportunity_id == opportunity.id
            )
        )
    ).scalars().all()
    assert len(stage_events) == 1
    assert stage_events[0].to_stage == "needs_confirmed"

    provenance = (
        await db_session.execute(
            select(OpportunityFieldProvenance).where(
                OpportunityFieldProvenance.opportunity_id == opportunity.id
            )
        )
    ).scalars().all()
    assert {item.field_group for item in provenance} == {
        "stage",
        "amount",
        "expected_close",
    }
    assert all(item.source_type == "agent" for item in provenance)
    assert all(
        item.source_attachment_id == env["attachment"].id for item in provenance
    )
    assert all(item.evidence_id is not None for item in provenance)

    tasks = (
        await db_session.execute(
            select(FollowupTask).where(FollowupTask.opportunity_id == opportunity.id)
        )
    ).scalars().all()
    assert len(tasks) == 1
    assert tasks[0].title == "安排产品演示"
    assert tasks[0].visit_id == env["visit"].id
    assert tasks[0].idempotency_key is not None

    outbox = (
        await db_session.execute(
            select(OutboxEvent).where(OutboxEvent.aggregate_id == run.id)
        )
    ).scalars().all()
    assert len(outbox) == 1
    assert outbox[0].status == "pending"
    assert outbox[0].payload["recipient_user_id"] == str(env["user"].id)

    record = (
        await db_session.execute(
            select(IdempotencyRecord).where(
                IdempotencyRecord.scope == f"agent_review:{run.id}"
            )
        )
    ).scalar_one()
    assert record.status == "completed"
    assert record.response_snapshot["review_status"] == "approved"

    await db_session.refresh(run)
    assert run.review_status == "approved"

    audit_actions = (
        await db_session.execute(
            select(AuditLog.action).where(AuditLog.entity_id == run.id)
        )
    ).scalars().all()
    assert "agent_review.approve" in audit_actions
    audit = await db_session.scalar(
        select(AuditLog).where(
            AuditLog.entity_id == run.id,
            AuditLog.action == "agent_review.approve",
        )
    )
    assert audit is not None
    assert "submitted_changes" in audit.after_snapshot

    counts_before = {
        "history": await _count(db_session, OpportunityHistory),
        "provenance": await _count(db_session, OpportunityFieldProvenance),
        "tasks": await _count(db_session, FollowupTask),
        "outbox": await _count(db_session, OutboxEvent),
        "records": await _count(db_session, IdempotencyRecord),
    }

    replay = await client.post(
        f"/api/agent-runs/{run.id}/review", json=payload, headers=headers
    )
    assert replay.status_code == 200
    assert replay.json()["replayed"] is True
    assert {
        "history": await _count(db_session, OpportunityHistory),
        "provenance": await _count(db_session, OpportunityFieldProvenance),
        "tasks": await _count(db_session, FollowupTask),
        "outbox": await _count(db_session, OutboxEvent),
        "records": await _count(db_session, IdempotencyRecord),
    } == counts_before

    conflict = await client.post(
        f"/api/agent-runs/{run.id}/review",
        json={"decision": "reject"},
        headers=headers,
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "idempotency_conflict"


async def test_version_conflict_rolls_back_and_allows_retry(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_agent_env(db_session, org)
    run, _ = await _run(db_session, env, _base_extraction(env))
    run_id = run.id
    headers = _review_headers(await login(client, env["user"].email))
    headers["Idempotency-Key"] = "review-version-key"

    conflict = await client.post(
        f"/api/agent-runs/{run_id}/review",
        json={"decision": "approve", "base_opportunity_version": 99},
        headers=headers,
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "conflict"
    assert await _count(db_session, IdempotencyRecord) == 0
    assert await _count(db_session, OpportunityHistory) == 0
    assert await _count(db_session, OutboxEvent) == 0

    retry = await client.post(
        f"/api/agent-runs/{run_id}/review",
        json={"decision": "approve", "base_opportunity_version": 1},
        headers=headers,
    )
    assert retry.status_code == 200
    assert retry.json()["review_status"] == "approved"


async def test_approve_blocks_fields_with_validation_errors(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_agent_env(db_session, org)
    run, _ = await _run(
        db_session, env, _sample_amount_missing_currency(env)
    )
    headers = _review_headers(await login(client, env["user"].email))
    headers["Idempotency-Key"] = "review-invalid-key"

    response = await client.post(
        f"/api/agent-runs/{run.id}/review",
        json={"decision": "approve", "base_opportunity_version": 1},
        headers=headers,
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_failed"
    assert await _count(db_session, IdempotencyRecord) == 0
    assert await _count(db_session, OpportunityHistory) == 0


async def test_approve_with_edits_uses_edited_groups_and_tasks(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_agent_env(db_session, org)
    run, _ = await _run(db_session, env, _base_extraction(env))
    headers = _review_headers(await login(client, env["user"].email))
    headers["Idempotency-Key"] = "review-edits-key"

    response = await client.post(
        f"/api/agent-runs/{run.id}/review",
        json={
            "decision": "approve_with_edits",
            "base_opportunity_version": 1,
            "changes": {
                "stage_code": "solution_demo",
                "amount_group": {
                    "mode": "range",
                    "min": "500000",
                    "max": "600000",
                    "currency": "CNY",
                    "is_estimate": True,
                    "input_unit": "yuan",
                    "source_text": "50-60 万",
                },
            },
            "tasks": [
                {
                    "title": "补充方案",
                    "due_at": "2026-12-20T10:00:00+08:00",
                    "priority": "high",
                }
            ],
        },
        headers=headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["review_status"] == "approved_with_edits"
    assert set(body["changed_groups"]) == {"stage", "amount"}

    opportunity = await db_session.get(Opportunity, env["opportunity"].id)
    await db_session.refresh(opportunity)
    assert opportunity.stage_code == "solution_demo"
    assert opportunity.amount_mode == "range"
    assert opportunity.amount_min_value == Decimal("500000.00")
    assert opportunity.amount_max_value == Decimal("600000.00")

    task = (
        await db_session.execute(
            select(FollowupTask).where(FollowupTask.opportunity_id == opportunity.id)
        )
    ).scalar_one()
    assert task.title == "补充方案"
    assert task.priority == "high"


async def test_approve_with_edits_rejects_invalid_groups(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_agent_env(db_session, org)
    run, _ = await _run(db_session, env, _base_extraction(env))
    headers = _review_headers(await login(client, env["user"].email))
    headers["Idempotency-Key"] = "review-invalid-amount"

    amount = await client.post(
        f"/api/agent-runs/{run.id}/review",
        json={
            "decision": "approve_with_edits",
            "base_opportunity_version": 1,
            "changes": {
                "amount_group": {
                    "mode": "single",
                    "value": "800000",
                    "currency": None,
                    "is_estimate": True,
                }
            },
        },
        headers=headers,
    )
    assert amount.status_code == 422
    assert amount.json()["error"]["code"] == "validation_failed"

    headers["Idempotency-Key"] = "review-invalid-close"
    close = await client.post(
        f"/api/agent-runs/{run.id}/review",
        json={
            "decision": "approve_with_edits",
            "base_opportunity_version": 1,
            "changes": {
                "expected_close_group": {
                    "precision": "month",
                    "start": "2027-01-01",
                }
            },
        },
        headers=headers,
    )
    assert close.status_code == 422
    assert close.json()["error"]["code"] == "validation_failed"

    assert await _count(db_session, IdempotencyRecord) == 0
    assert await _count(db_session, OpportunityHistory) == 0
    assert await _count(db_session, OutboxEvent) == 0


async def test_reject_and_defer_do_not_touch_business_tables(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_agent_env(db_session, org)
    run, _ = await _run(db_session, env, _base_extraction(env))
    headers = _review_headers(await login(client, env["user"].email))
    headers["Idempotency-Key"] = "review-reject-key"

    rejected = await client.post(
        f"/api/agent-runs/{run.id}/review",
        json={"decision": "reject", "comment": "信息不准确"},
        headers=headers,
    )
    assert rejected.status_code == 200
    assert rejected.json()["review_status"] == "rejected"
    assert await _count(db_session, OpportunityHistory) == 0
    assert await _count(db_session, FollowupTask) == 0
    assert await _count(db_session, OutboxEvent) == 1

    await db_session.refresh(run)
    assert run.review_status == "rejected"

    second = await _run(db_session, env, _base_extraction(env))
    second_run = second[0]
    headers["Idempotency-Key"] = "review-defer-key"
    deferred = await client.post(
        f"/api/agent-runs/{second_run.id}/review",
        json={"decision": "defer"},
        headers=headers,
    )
    assert deferred.status_code == 200
    assert deferred.json()["review_status"] == "deferred"
    assert await _count(db_session, OpportunityHistory) == 0


async def test_review_requires_idempotency_key_and_scope(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_agent_env(db_session, org)
    run, _ = await _run(db_session, env, _base_extraction(env))
    headers = _review_headers(await login(client, env["user"].email))

    missing = await client.post(
        f"/api/agent-runs/{run.id}/review",
        json={"decision": "approve", "base_opportunity_version": 1},
        headers=headers,
    )
    assert missing.status_code == 400
    assert missing.json()["error"]["code"] == "bad_request"

    other = await create_user(
        db_session,
        email="review-other@test.dev",
        role_code="sales",
        team_id=org["north"].id,
    )
    other_headers = _review_headers(await login(client, other.email))
    other_headers["Idempotency-Key"] = "review-other-key"
    forbidden = await client.post(
        f"/api/agent-runs/{run.id}/review",
        json={"decision": "approve", "base_opportunity_version": 1},
        headers=other_headers,
    )
    assert forbidden.status_code == 404


async def test_approve_creates_opportunity_when_diff_has_no_target(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_agent_env(db_session, org)
    await db_session.delete(env["opportunity"])
    await db_session.flush()
    run, _ = await _run(db_session, env, _base_extraction(env))
    assert run.diff_snapshot["target_opportunity_id"] is None
    headers = _review_headers(await login(client, env["user"].email))
    headers["Idempotency-Key"] = "review-create-key"

    response = await client.post(
        f"/api/agent-runs/{run.id}/review",
        json={"decision": "approve"},
        headers=headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["opportunity_created"] is True
    assert body["opportunity"]["name"] == "星海科技-数据平台"
    assert body["opportunity"]["stage_code"] == "needs_confirmed"
    assert body["opportunity"]["version"] == 2
    assert await _count(db_session, Opportunity) == 1


async def test_review_rejects_task_assignment_without_permission(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_agent_env(db_session, org)
    other = await create_user(
        db_session,
        email="assignee@test.dev",
        role_code="sales",
        team_id=org["east"].id,
    )
    run, _ = await _run(db_session, env, _base_extraction(env))
    headers = _review_headers(await login(client, env["user"].email))
    headers["Idempotency-Key"] = "review-assign-key"

    response = await client.post(
        f"/api/agent-runs/{run.id}/review",
        json={
            "decision": "approve_with_edits",
            "base_opportunity_version": 1,
            "tasks": [
                {
                    "title": "分配给他人的任务",
                    "assignee_id": str(other.id),
                    "priority": "normal",
                }
            ],
        },
        headers=headers,
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"
    assert await _count(db_session, FollowupTask) == 0
    assert await _count(db_session, OpportunityHistory) == 0
    assert await _count(db_session, OutboxEvent) == 0
    assert await _count(db_session, IdempotencyRecord) == 0


async def test_review_rechecks_visit_read_permission(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_agent_env(db_session, org)
    run, _ = await _run(db_session, env, _base_extraction(env))
    await _remove_permission(
        db_session, env["user"].role_id, PermissionKey.VISIT_READ
    )
    headers = _review_headers(await login(client, env["user"].email))
    headers["Idempotency-Key"] = "review-no-visit-read"

    response = await client.post(
        f"/api/agent-runs/{run.id}/review",
        json={"decision": "approve", "base_opportunity_version": 1},
        headers=headers,
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"
    assert await _count(db_session, IdempotencyRecord) == 0
    assert await _count(db_session, OpportunityHistory) == 0
    assert await _count(db_session, OutboxEvent) == 0


async def test_review_rechecks_task_write_permission_and_rolls_back(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_agent_env(db_session, org)
    run, _ = await _run(db_session, env, _base_extraction(env))
    opportunity_id = env["opportunity"].id
    await _remove_permission(
        db_session, env["user"].role_id, PermissionKey.TASK_WRITE
    )
    headers = _review_headers(await login(client, env["user"].email))
    headers["Idempotency-Key"] = "review-no-task-write"

    response = await client.post(
        f"/api/agent-runs/{run.id}/review",
        json={"decision": "approve", "base_opportunity_version": 1},
        headers=headers,
    )
    assert response.status_code == 403
    assert await _count(db_session, IdempotencyRecord) == 0
    assert await _count(db_session, OpportunityHistory) == 0
    assert await _count(db_session, OpportunityStageEvent) == 0
    assert await _count(db_session, OpportunityFieldProvenance) == 0
    assert await _count(db_session, FollowupTask) == 0
    assert await _count(db_session, OutboxEvent) == 0

    opportunity = await db_session.get(Opportunity, opportunity_id)
    await db_session.refresh(opportunity)
    assert opportunity.version == 1


async def test_review_service_rechecks_opportunity_write(
    db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_agent_env(db_session, org)
    run, _ = await _run(db_session, env, _base_extraction(env))
    await _remove_permission(
        db_session, env["user"].role_id, PermissionKey.OPPORTUNITY_WRITE
    )
    payload = ReviewRequest(
        decision="approve", base_opportunity_version=1
    )

    with pytest.raises(PermissionDeniedError):
        await ReviewService(db_session).review(
            run_id=run.id,
            principal=env["principal"],
            idempotency_key="review-service-no-opp-write",
            request_hash="test-hash",
            payload=payload,
        )

    assert await _count(db_session, IdempotencyRecord) == 0
    assert await _count(db_session, OpportunityHistory) == 0


async def test_notifications_can_be_read_and_marked(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_agent_env(db_session, org)
    from app.models import Notification

    notification = Notification(
        user_id=env["user"].id,
        type="agent_run.reviewed",
        title="AI 建议已确认",
        body="商机已更新",
        link=f"/agent-runs/{env['visit'].id}",
        dedupe_key="notification-test-1",
    )
    db_session.add(notification)
    await db_session.commit()

    headers = _review_headers(await login(client, env["user"].email))
    listed = await client.get("/api/notifications", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["title"] == "AI 建议已确认"

    unread = await client.get("/api/notifications/unread-count", headers=headers)
    assert unread.json() == {"count": 1}

    read = await client.post(
        f"/api/notifications/{notification.id}/read", headers=headers
    )
    assert read.status_code == 200
    assert read.json()["read_at"] is not None

    unread = await client.get("/api/notifications/unread-count", headers=headers)
    assert unread.json() == {"count": 0}
