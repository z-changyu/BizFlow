"""True concurrent Review idempotency test on independent connections."""

import asyncio
import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.models import (
    AgentRun,
    AuditLog,
    Customer,
    IdempotencyRecord,
    Opportunity,
    OpportunityFieldProvenance,
    OpportunityHistory,
    OpportunityStageEvent,
    OutboxEvent,
    Role,
    RolePermission,
    Team,
    User,
    Visit,
)
from app.schemas.review import ReviewRequest
from app.security.rbac import PermissionKey
from app.services.review import ReviewService
from tests.helpers import (
    create_customer,
    create_opportunity,
    create_role,
    create_team,
    create_user,
    grant_permission,
    make_principal,
)


async def _seed(engine: AsyncEngine) -> dict:
    suffix = uuid.uuid4().hex[:8]
    async with AsyncSession(engine, expire_on_commit=False) as db:
        role = await create_role(db, f"concurrent_{suffix}")
        for key in (
            PermissionKey.VISIT_READ,
            PermissionKey.OPPORTUNITY_WRITE,
            PermissionKey.TASK_WRITE,
        ):
            await grant_permission(db, role, key, "own")
        team = await create_team(db, f"并发组-{suffix}")
        user = await create_user(
            db,
            email=f"concurrent-{suffix}@test.dev",
            role_code=f"concurrent_{suffix}",
            team_id=team.id,
        )
        customer = await create_customer(
            db, f"并发客户-{suffix}", user, team
        )
        visit = Visit(
            customer_id=customer.id,
            owner_user_id=user.id,
            team_id=team.id,
            visit_at=datetime.now(UTC),
            raw_notes="并发幂等测试",
            status="completed",
        )
        db.add(visit)
        await db.flush()
        opportunity = await create_opportunity(
            db, customer, user, team, name=f"并发商机-{suffix}"
        )
        run = AgentRun(
            visit_id=visit.id,
            created_by_user_id=user.id,
            scope_snapshot={
                "user_id": str(user.id),
                "role_code": role.role_code,
                "team_id": str(team.id),
                "scope_type": "own",
                "captured_at": datetime.now(UTC).isoformat(),
            },
            scope_policy_version="v1",
            status="completed",
            review_status="pending",
            provider="fake",
            model="fake",
            prompt_version="p3-v1",
            schema_version="p3-v1",
            workflow_version="p3-v1",
            confidence_policy_version="v1",
            diff_snapshot={
                "fields": [
                    {
                        "field_group": "stage",
                        "field": "stage_code",
                        "old_value": "initial_contact",
                        "new_value": "needs_confirmed",
                        "source_text": "需求已确认",
                        "evidence": None,
                        "confidence": 0.85,
                        "requires_confirmation": True,
                        "validation_errors": [],
                    }
                ],
                "customer_candidates": [],
                "opportunity_candidates": [],
                "target_opportunity_id": str(opportunity.id),
                "tasks": [],
                "summary": "并发测试",
                "warnings": [],
                "confidence_policy_version": "v1",
            },
        )
        db.add(run)
        await db.commit()
        await db.refresh(run)
        return {
            "suffix": suffix,
            "role_id": role.id,
            "team_id": team.id,
            "user_id": user.id,
            "customer_id": customer.id,
            "visit_id": visit.id,
            "opportunity_id": opportunity.id,
            "run_id": run.id,
        }


async def _review_once(engine: AsyncEngine, env: dict, key: str, request_hash: str):
    async with AsyncSession(engine, expire_on_commit=False) as db:
        user = await db.get(User, env["user_id"])
        role = await db.get(Role, env["role_id"])
        principal = make_principal(user, role, "own")
        result = await ReviewService(db).review(
            run_id=env["run_id"],
            principal=principal,
            idempotency_key=key,
            request_hash=request_hash,
            payload=ReviewRequest(
                decision="approve", base_opportunity_version=1
            ),
        )
        await db.commit()
        return result


async def _cleanup(engine: AsyncEngine, env: dict) -> None:
    async with AsyncSession(engine) as db:
        await db.execute(
            delete(OutboxEvent).where(OutboxEvent.aggregate_id == env["run_id"])
        )
        await db.execute(
            delete(IdempotencyRecord).where(
                IdempotencyRecord.scope == f"agent_review:{env['run_id']}"
            )
        )
        await db.execute(
            delete(AuditLog).where(
                AuditLog.entity_id.in_(
                    [env["run_id"], env["opportunity_id"]]
                )
            )
        )
        await db.execute(
            delete(OpportunityHistory).where(
                OpportunityHistory.opportunity_id == env["opportunity_id"]
            )
        )
        await db.execute(
            delete(OpportunityStageEvent).where(
                OpportunityStageEvent.opportunity_id == env["opportunity_id"]
            )
        )
        await db.execute(
            delete(OpportunityFieldProvenance).where(
                OpportunityFieldProvenance.opportunity_id
                == env["opportunity_id"]
            )
        )
        await db.execute(
            delete(AgentRun).where(AgentRun.id == env["run_id"])
        )
        await db.execute(
            delete(Opportunity).where(
                Opportunity.id == env["opportunity_id"]
            )
        )
        await db.execute(delete(Visit).where(Visit.id == env["visit_id"]))
        await db.execute(
            delete(Customer).where(Customer.id == env["customer_id"])
        )
        await db.execute(delete(User).where(User.id == env["user_id"]))
        await db.execute(
            delete(RolePermission).where(
                RolePermission.role_id == env["role_id"]
            )
        )
        await db.execute(delete(Role).where(Role.id == env["role_id"]))
        await db.execute(delete(Team).where(Team.id == env["team_id"]))
        await db.commit()


async def test_concurrent_same_key_only_writes_once(
    db_engine: AsyncEngine,
) -> None:
    env = await _seed(db_engine)
    try:
        results = await asyncio.gather(
            _review_once(db_engine, env, "concurrent-key", "same-hash"),
            _review_once(db_engine, env, "concurrent-key", "same-hash"),
        )
        assert sorted(result.replayed for result in results) == [False, True]

        async with AsyncSession(db_engine) as db:
            records = await db.scalar(
                select(func.count())
                .select_from(IdempotencyRecord)
                .where(
                    IdempotencyRecord.scope
                    == f"agent_review:{env['run_id']}"
                )
            )
            history = await db.scalar(
                select(func.count())
                .select_from(OpportunityHistory)
                .where(
                    OpportunityHistory.opportunity_id
                    == env["opportunity_id"]
                )
            )
            outbox = await db.scalar(
                select(func.count())
                .select_from(OutboxEvent)
                .where(OutboxEvent.aggregate_id == env["run_id"])
            )
            opportunity = await db.get(
                Opportunity, env["opportunity_id"]
            )
            run = await db.get(AgentRun, env["run_id"])
            assert records == 1
            assert history == 1
            assert outbox == 1
            assert opportunity.version == 2
            assert opportunity.stage_code == "needs_confirmed"
            assert run.review_status == "approved"
    finally:
        await _cleanup(db_engine, env)
