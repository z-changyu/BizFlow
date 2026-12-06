"""Review service: idempotency, atomic business writes, outbox and audit."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.runs import get_scoped_agent_run
from app.core.config import settings
from app.domain.amount import AmountGroup
from app.domain.close_date import ExpectedCloseGroup
from app.domain.enums import TaskPriority
from app.domain.errors import (
    FieldGroupValidationError,
    IdempotencyConflictError,
    PermissionDeniedError,
    ReviewStateError,
    VersionConflictError,
)
from app.domain.opportunity import OpportunityChanges, OpportunityStatus, StageCode
from app.models import (
    AgentRun,
    ExtractionEvidence,
    FollowupTask,
    IdempotencyRecord,
    Opportunity,
    OutboxEvent,
    RolePermission,
)
from app.schemas.opportunity import OpportunityOut
from app.schemas.review import (
    ReviewDecision,
    ReviewRequest,
    ReviewResult,
    ReviewTaskInput,
)
from app.security.principal import CurrentUser, Principal
from app.security.rbac import PermissionKey
from app.services.access import (
    get_scoped_customer,
    get_scoped_opportunity,
    get_scoped_user,
    get_scoped_visit,
)
from app.services.audit import write_audit
from app.services.opportunity_write import (
    FieldEvidence,
    OpportunityWriteService,
    WriteResult,
)

REVIEW_SCOPE_PREFIX = "agent_review"
REVIEW_FIELD_NAMES = {
    "stage": "stage.stage_code",
    "amount": "amount.amount_group",
    "expected_close": "expected_close.expected_close_group",
}


@dataclass
class ReviewPermissions:
    """Fresh permission scopes read inside the Review transaction."""

    visit: Principal
    opportunity: Principal


class ReviewService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def review(
        self,
        *,
        run_id: uuid.UUID,
        principal: Principal,
        idempotency_key: str,
        request_hash: str,
        payload: ReviewRequest,
    ) -> ReviewResult:
        scope = f"{REVIEW_SCOPE_PREFIX}:{run_id}"
        existing = await self._load_record(scope, idempotency_key)
        if existing is not None:
            await self._recheck_permissions(principal)
            return self._replay(existing, request_hash)

        permissions = await self._recheck_permissions(principal)
        run = await get_scoped_agent_run(self.db, run_id, permissions.visit)
        self._check_run(run, payload)

        record = IdempotencyRecord(
            scope=scope,
            idempotency_key=idempotency_key,
            request_hash=request_hash,
            status="processing",
            created_by_user_id=principal.user.id,
            expires_at=datetime.now(UTC)
            + timedelta(seconds=settings.review_idempotency_ttl_seconds),
        )
        self.db.add(record)
        try:
            await self.db.flush()
        except IntegrityError:
            await self.db.rollback()
            existing = await self._load_record(scope, idempotency_key)
            if existing is None:
                raise
            return self._replay(existing, request_hash)

        result = await self._apply(run, principal, permissions, payload, record)
        record.status = "completed"
        record.response_status_code = 200
        record.response_snapshot = result.model_dump(mode="json")
        await self.db.flush()
        return result

    async def _principal_for(
        self, user: CurrentUser, key: PermissionKey
    ) -> Principal:
        row = await self.db.get(RolePermission, (user.role_id, key.value))
        if row is None:
            raise PermissionDeniedError(f"缺少 {key.value} 权限")
        return Principal(user=user, scope_type=row.scope_type)

    async def _recheck_permissions(
        self, principal: Principal
    ) -> ReviewPermissions:
        visit = await self._principal_for(
            principal.user, PermissionKey.VISIT_READ
        )
        opportunity = await self._principal_for(
            principal.user, PermissionKey.OPPORTUNITY_WRITE
        )
        return ReviewPermissions(visit=visit, opportunity=opportunity)

    async def _load_record(
        self, scope: str, idempotency_key: str
    ) -> IdempotencyRecord | None:
        stmt = (
            select(IdempotencyRecord)
            .where(
                IdempotencyRecord.scope == scope,
                IdempotencyRecord.idempotency_key == idempotency_key,
            )
            .with_for_update()
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    def _replay(
        self, record: IdempotencyRecord, request_hash: str
    ) -> ReviewResult:
        if record.request_hash != request_hash:
            raise IdempotencyConflictError(
                "同一 Idempotency-Key 的请求内容不一致"
            )
        if record.status != "completed" or record.response_snapshot is None:
            raise IdempotencyConflictError(
                "同一 Idempotency-Key 的请求正在处理中，请稍后重试"
            )
        data = dict(record.response_snapshot)
        data["replayed"] = True
        return ReviewResult(**data)

    def _check_run(self, run: AgentRun, payload: ReviewRequest) -> None:
        if run.status != "completed":
            raise ReviewStateError("AgentRun 尚未完成，不能确认")
        if run.review_status != "pending":
            raise ReviewStateError("AgentRun 已处理，不能重复确认")
        if not isinstance(run.diff_snapshot, dict):
            raise ReviewStateError("AgentRun 缺少 Diff 快照")
        if payload.decision is ReviewDecision.APPROVE:
            invalid = [
                f"{item['field_group']}.{item['field']}"
                for item in run.diff_snapshot.get("fields", [])
                if item.get("validation_errors")
            ]
            if invalid:
                raise FieldGroupValidationError(
                    "存在未通过校验的字段，请修改后再确认",
                    details=[{"field": name} for name in invalid],
                )

    async def _apply(
        self,
        run: AgentRun,
        principal: Principal,
        permissions: ReviewPermissions,
        payload: ReviewRequest,
        record: IdempotencyRecord,
    ) -> ReviewResult:
        if payload.decision in (ReviewDecision.REJECT, ReviewDecision.DEFER):
            run.review_status = (
                "rejected"
                if payload.decision is ReviewDecision.REJECT
                else "deferred"
            )
            await self._write_review_audit(run, principal, payload, None, [], [])
            self._emit_outbox(run, principal, payload, record, None, [], [])
            await self.db.flush()
            return ReviewResult(
                agent_run_id=run.id,
                decision=payload.decision,
                review_status=run.review_status,
                opportunity=None,
                changed_groups=[],
                task_ids=[],
            )

        changes, field_evidence, tasks = await self._build_changes(
            run, payload
        )
        if changes.is_empty() and not tasks:
            raise FieldGroupValidationError("没有需要确认的字段或任务")

        opportunity, base_version, created = await self._resolve_opportunity(
            run, principal, permissions, payload, changes
        )
        if changes.is_empty():
            if opportunity.version != base_version:
                raise VersionConflictError("商机版本已变化，请重新加载后再提交")
            write_result = WriteResult(opportunity=opportunity)
        else:
            write_result = await OpportunityWriteService(self.db).apply(
                opportunity_id=opportunity.id,
                base_version=base_version,
                changes=changes,
                principal=permissions.opportunity,
                source_type="agent",
                source_visit_id=run.visit_id,
                agent_run_id=run.id,
                review_idempotency_id=record.id,
                change_reason="AI 建议人工确认",
                field_evidence=field_evidence,
            )
        task_ids = await self._create_tasks(
            run, principal, record, opportunity, tasks
        )

        run.review_status = (
            "approved"
            if payload.decision is ReviewDecision.APPROVE
            else "approved_with_edits"
        )
        await self._write_review_audit(
            run, principal, payload, opportunity, write_result.changed_groups, task_ids
        )
        self._emit_outbox(
            run,
            principal,
            payload,
            record,
            opportunity,
            write_result.changed_groups,
            task_ids,
        )
        await self.db.flush()
        return ReviewResult(
            agent_run_id=run.id,
            decision=payload.decision,
            review_status=run.review_status,
            opportunity=OpportunityOut.model_validate(write_result.opportunity),
            opportunity_created=created,
            changed_groups=write_result.changed_groups,
            task_ids=task_ids,
        )

    async def _build_changes(
        self, run: AgentRun, payload: ReviewRequest
    ) -> tuple[OpportunityChanges, dict[str, FieldEvidence], list[ReviewTaskInput]]:
        if payload.decision is ReviewDecision.APPROVE:
            changes = self._changes_from_diff(run)
            field_evidence = await self._evidence_for_changes(run, changes)
            tasks = self._tasks_from_diff(run)
            return changes, field_evidence, tasks

        if payload.changes is None:
            changes = OpportunityChanges()
        else:
            changes = OpportunityChanges(
                name=payload.changes.name,
                status=payload.changes.status,
                stage_code=payload.changes.stage_code,
                amount_group=payload.changes.amount_group,
                expected_close_group=payload.changes.expected_close_group,
            )
        field_evidence = await self._evidence_for_changes(run, changes)
        return changes, field_evidence, list(payload.tasks)

    def _changes_from_diff(self, run: AgentRun) -> OpportunityChanges:
        diff = run.diff_snapshot or {}
        changes = OpportunityChanges()
        for item in diff.get("fields", []):
            new_value = item.get("new_value")
            if new_value is None:
                continue
            group = item["field_group"]
            if group == "stage":
                changes.stage_code = StageCode(new_value)
            elif group == "amount":
                changes.amount_group = AmountGroup(**new_value)
            elif group == "expected_close":
                changes.expected_close_group = ExpectedCloseGroup(**new_value)
            elif group == "basic" and item["field"] == "name":
                changes.name = new_value
        return changes

    def _tasks_from_diff(self, run: AgentRun) -> list[ReviewTaskInput]:
        tasks = []
        for item in (run.diff_snapshot or {}).get("tasks", []):
            title = (item.get("title") or "").strip()
            if not title:
                continue
            tasks.append(
                ReviewTaskInput(
                    title=title,
                    due_at=item.get("due_at"),
                    priority=TaskPriority(
                        item.get("priority") or "normal"
                    ),
                )
            )
        return tasks

    async def _evidence_for_changes(
        self, run: AgentRun, changes: OpportunityChanges
    ) -> dict[str, FieldEvidence]:
        rows = (
            await self.db.execute(
                select(ExtractionEvidence).where(
                    ExtractionEvidence.agent_run_id == run.id
                )
            )
        ).scalars().all()
        by_name = {row.field_name: row for row in rows}
        result: dict[str, FieldEvidence] = {}
        for group, field_name in REVIEW_FIELD_NAMES.items():
            row = by_name.get(field_name)
            if row is None:
                continue
            input_unit = None
            anchor_date = None
            if group == "amount" and changes.amount_group is not None:
                input_unit = changes.amount_group.input_unit
            if group == "expected_close" and changes.expected_close_group is not None:
                anchor_date = changes.expected_close_group.anchor_date
            result[group] = FieldEvidence(
                source_attachment_id=row.source_attachment_id,
                evidence_id=row.id,
                source_text=row.source_text,
                input_unit=input_unit,
                anchor_date=anchor_date,
            )
        return result

    async def _resolve_opportunity(
        self,
        run: AgentRun,
        principal: Principal,
        permissions: ReviewPermissions,
        payload: ReviewRequest,
        changes: OpportunityChanges,
    ) -> tuple[Opportunity, int, bool]:
        visit = await get_scoped_visit(
            self.db, run.visit_id, permissions.visit
        )
        target_id = (run.diff_snapshot or {}).get("target_opportunity_id")
        if target_id:
            if payload.opportunity_id is not None and str(payload.opportunity_id) != str(
                target_id
            ):
                raise ReviewStateError("不能更换 Agent 建议指向的商机")
            opportunity = await get_scoped_opportunity(
                self.db, uuid.UUID(str(target_id)), permissions.opportunity
            )
            self._check_customer(opportunity, visit.customer_id)
            if payload.base_opportunity_version is None:
                raise FieldGroupValidationError("缺少 base_opportunity_version")
            return opportunity, payload.base_opportunity_version, False

        if payload.opportunity_id is not None:
            opportunity = await get_scoped_opportunity(
                self.db, payload.opportunity_id, permissions.opportunity
            )
            self._check_customer(opportunity, visit.customer_id)
            if payload.base_opportunity_version is None:
                raise FieldGroupValidationError("缺少 base_opportunity_version")
            return opportunity, payload.base_opportunity_version, False

        customer = await get_scoped_customer(
            self.db, visit.customer_id, permissions.visit
        )
        name = (
            changes.name
            or (run.output_snapshot or {}).get("opportunity_name")
            or f"{customer.name} 商机"
        )
        opportunity = Opportunity(
            customer_id=customer.id,
            name=name[:200],
            owner_user_id=run.created_by_user_id or principal.user.id,
            team_id=visit.team_id,
            stage_code=StageCode.INITIAL_CONTACT.value,
            status=OpportunityStatus.OPEN.value,
            amount_mode="unknown",
            expected_close_precision="unknown",
            version=1,
        )
        self.db.add(opportunity)
        await self.db.flush()
        await write_audit(
            self.db,
            actor_user_id=principal.user.id,
            action="opportunity.create",
            entity_type="opportunity",
            entity_id=opportunity.id,
            after_snapshot={
                "customer_id": str(customer.id),
                "name": opportunity.name,
                "stage_code": opportunity.stage_code,
            },
        )
        return opportunity, 1, True

    def _check_customer(
        self, opportunity: Opportunity, customer_id: uuid.UUID
    ) -> None:
        if opportunity.customer_id != customer_id:
            raise FieldGroupValidationError("商机与拜访不属于同一客户")

    async def _create_tasks(
        self,
        run: AgentRun,
        principal: Principal,
        record: IdempotencyRecord,
        opportunity: Opportunity,
        tasks: list[ReviewTaskInput],
    ) -> list[uuid.UUID]:
        if tasks:
            await self._principal_for(
                principal.user, PermissionKey.TASK_WRITE
            )
        task_ids: list[uuid.UUID] = []
        for index, task in enumerate(tasks):
            assignee_id = task.assignee_id or principal.user.id
            if assignee_id != principal.user.id:
                assignment = await self.db.get(
                    RolePermission,
                    (principal.user.role_id, PermissionKey.TASK_ASSIGN.value),
                )
                if assignment is None:
                    raise PermissionDeniedError("没有分配任务的权限")
                assign_principal = Principal(
                    user=principal.user, scope_type=assignment.scope_type
                )
                await get_scoped_user(self.db, assignee_id, assign_principal)
            row = FollowupTask(
                opportunity_id=opportunity.id,
                visit_id=run.visit_id,
                assignee_id=assignee_id,
                created_by=principal.user.id,
                due_at=task.due_at,
                title=task.title,
                status="open",
                priority=task.priority.value,
                idempotency_key=f"review:{record.id}:{index}",
            )
            self.db.add(row)
            await self.db.flush()
            task_ids.append(row.id)
        return task_ids

    async def _write_review_audit(
        self,
        run: AgentRun,
        principal: Principal,
        payload: ReviewRequest,
        opportunity: Opportunity | None,
        changed_groups: list[str],
        task_ids: list[uuid.UUID],
    ) -> None:
        await write_audit(
            self.db,
            actor_user_id=principal.user.id,
            action=f"agent_review.{payload.decision.value}",
            entity_type="agent_run",
            entity_id=run.id,
            before_snapshot={"review_status": "pending"},
            after_snapshot={
                "review_status": run.review_status,
                "decision": payload.decision.value,
                "opportunity_id": str(opportunity.id) if opportunity else None,
                "changed_groups": changed_groups,
                "task_ids": [str(item) for item in task_ids],
                "comment": payload.comment,
                "submitted_changes": payload.model_dump(
                    mode="json", exclude_none=True
                ),
            },
        )

    def _emit_outbox(
        self,
        run: AgentRun,
        principal: Principal,
        payload: ReviewRequest,
        record: IdempotencyRecord,
        opportunity: Opportunity | None,
        changed_groups: list[str],
        task_ids: list[uuid.UUID],
    ) -> None:
        recipient = run.created_by_user_id or principal.user.id
        if payload.decision is ReviewDecision.REJECT:
            title = "AI 建议已拒绝"
            body = f"拜访分析结果被拒绝。{payload.comment or ''}".strip()
        elif payload.decision is ReviewDecision.DEFER:
            title = "AI 建议已暂缓"
            body = f"拜访分析结果已暂缓处理。{payload.comment or ''}".strip()
        elif opportunity is not None:
            title = "AI 建议已确认"
            groups = "、".join(changed_groups) if changed_groups else "无字段变化"
            body = f"商机「{opportunity.name}」已更新：{groups}"
        else:
            title = "AI 建议已确认"
            body = "拜访分析结果已确认"
        self.db.add(
            OutboxEvent(
                event_type="agent_run.reviewed",
                aggregate_type="agent_run",
                aggregate_id=run.id,
                payload={
                    "run_id": str(run.id),
                    "decision": payload.decision.value,
                    "review_status": run.review_status,
                    "opportunity_id": str(opportunity.id) if opportunity else None,
                    "changed_groups": changed_groups,
                    "task_ids": [str(item) for item in task_ids],
                    "recipient_user_id": str(recipient),
                    "actor_user_id": str(principal.user.id),
                    "title": title,
                    "body": body,
                    "link": f"/agent-runs/{run.id}",
                },
                dedupe_key=f"review:{record.id}",
                status="pending",
                attempts=0,
                next_attempt_at=datetime.now(UTC),
            )
        )
