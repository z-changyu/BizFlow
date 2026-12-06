"""Single write path for opportunity field groups.

Every opportunity mutation goes through this service so that field-group
validation, optimistic locking, history, stage events, provenance and audit
stay in one transaction. The P4 Review service will reuse this path.
"""

import uuid
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.errors import (
    FieldGroupValidationError,
    OpportunityNotFoundError,
    VersionConflictError,
)
from app.domain.opportunity import OpportunityChanges
from app.models import (
    Opportunity,
    OpportunityFieldProvenance,
    OpportunityHistory,
    OpportunityStageEvent,
    Visit,
)
from app.security.principal import Principal
from app.security.scope import build_scope_filter
from app.services.audit import write_audit


@dataclass
class WriteResult:
    opportunity: Opportunity
    changed_groups: list[str] = field(default_factory=list)


@dataclass
class FieldEvidence:
    """Evidence linkage copied into provenance for an agent-approved field."""

    source_attachment_id: uuid.UUID | None = None
    evidence_id: uuid.UUID | None = None
    source_text: str | None = None
    input_unit: str | None = None
    anchor_date: date | None = None


def amount_snapshot(opportunity: Opportunity) -> dict[str, Any]:
    def decimal_str(value: Decimal | None) -> str | None:
        return str(value) if value is not None else None

    return {
        "mode": opportunity.amount_mode,
        "value": decimal_str(opportunity.amount_value),
        "min_value": decimal_str(opportunity.amount_min_value),
        "max_value": decimal_str(opportunity.amount_max_value),
        "currency": opportunity.amount_currency,
        "is_estimate": opportunity.amount_is_estimate,
    }


def close_snapshot(opportunity: Opportunity) -> dict[str, Any]:
    return {
        "start": (
            opportunity.expected_close_start.isoformat()
            if opportunity.expected_close_start
            else None
        ),
        "end": (
            opportunity.expected_close_end.isoformat()
            if opportunity.expected_close_end
            else None
        ),
        "precision": opportunity.expected_close_precision,
    }


class OpportunityWriteService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def apply(
        self,
        *,
        opportunity_id: uuid.UUID,
        base_version: int,
        changes: OpportunityChanges,
        principal: Principal,
        source_type: str = "manual",
        source_visit_id: uuid.UUID | None = None,
        agent_run_id: uuid.UUID | None = None,
        review_idempotency_id: uuid.UUID | None = None,
        change_reason: str | None = None,
        field_evidence: dict[str, FieldEvidence] | None = None,
    ) -> WriteResult:
        if source_type not in ("manual", "agent"):
            raise FieldGroupValidationError("source_type 必须是 manual 或 agent")
        if changes.is_empty():
            raise FieldGroupValidationError("没有需要更新的字段")

        opportunity = await self._load_scoped(opportunity_id, principal)
        if opportunity.version != base_version:
            raise VersionConflictError("商机版本已变化，请重新加载后再提交")

        if source_visit_id is not None:
            await self._check_source_visit(opportunity, source_visit_id)

        updates: dict[str, Any] = {}
        changed_groups: list[str] = []
        before: dict[str, Any] = {}
        after: dict[str, Any] = {}

        if changes.name is not None and changes.name != opportunity.name:
            updates["name"] = changes.name
            before["basic"] = {"name": opportunity.name}
            after["basic"] = {"name": changes.name}
            self._add_history(
                opportunity,
                "basic",
                before["basic"],
                after["basic"],
                principal,
                source_visit_id,
                agent_run_id,
                review_idempotency_id,
            )
            changed_groups.append("basic")

        if changes.status is not None and changes.status.value != opportunity.status:
            updates["status"] = changes.status.value
            before["status"] = {"status": opportunity.status}
            after["status"] = {"status": changes.status.value}
            self._add_history(
                opportunity,
                "status",
                before["status"],
                after["status"],
                principal,
                source_visit_id,
                agent_run_id,
                review_idempotency_id,
            )
            changed_groups.append("status")

        if (
            changes.stage_code is not None
            and changes.stage_code.value != opportunity.stage_code
        ):
            from_stage = opportunity.stage_code
            to_stage = changes.stage_code.value
            updates["stage_code"] = to_stage
            before["stage"] = {"stage_code": from_stage}
            after["stage"] = {"stage_code": to_stage}
            self._add_history(
                opportunity,
                "stage",
                before["stage"],
                after["stage"],
                principal,
                source_visit_id,
                agent_run_id,
                review_idempotency_id,
            )
            self.db.add(
                OpportunityStageEvent(
                    opportunity_id=opportunity.id,
                    from_stage=from_stage,
                    to_stage=to_stage,
                    changed_by=principal.user.id,
                    source_visit_id=source_visit_id,
                    change_reason=change_reason,
                )
            )
            self._add_provenance(
                opportunity,
                "stage",
                after["stage"],
                principal,
                source_type,
                source_visit_id,
                agent_run_id,
                evidence=(field_evidence or {}).get("stage"),
                source_text=None,
                input_unit=None,
                anchor_date=None,
            )
            changed_groups.append("stage")

        if changes.amount_group is not None:
            new_columns = changes.amount_group.to_columns()
            old_columns: dict[str, Any] = {
                "amount_mode": opportunity.amount_mode,
                "amount_value": opportunity.amount_value,
                "amount_min_value": opportunity.amount_min_value,
                "amount_max_value": opportunity.amount_max_value,
                "amount_currency": opportunity.amount_currency,
                "amount_is_estimate": opportunity.amount_is_estimate,
            }
            if new_columns != old_columns:
                updates.update(new_columns)
                before["amount"] = amount_snapshot(opportunity)
                after["amount"] = changes.amount_group.to_snapshot()
                self._add_history(
                    opportunity,
                    "amount",
                    before["amount"],
                    after["amount"],
                    principal,
                    source_visit_id,
                    agent_run_id,
                    review_idempotency_id,
                )
                self._add_provenance(
                    opportunity,
                    "amount",
                    after["amount"],
                    principal,
                    source_type,
                    source_visit_id,
                    agent_run_id,
                    evidence=(field_evidence or {}).get("amount"),
                    source_text=changes.amount_group.source_text,
                    input_unit=changes.amount_group.input_unit,
                    anchor_date=None,
                )
                changed_groups.append("amount")

        if changes.expected_close_group is not None:
            new_columns = changes.expected_close_group.to_columns()
            old_columns = {
                "expected_close_start": opportunity.expected_close_start,
                "expected_close_end": opportunity.expected_close_end,
                "expected_close_precision": opportunity.expected_close_precision,
            }
            if new_columns != old_columns:
                updates.update(new_columns)
                before["expected_close"] = close_snapshot(opportunity)
                after["expected_close"] = changes.expected_close_group.to_snapshot()
                self._add_history(
                    opportunity,
                    "expected_close",
                    before["expected_close"],
                    after["expected_close"],
                    principal,
                    source_visit_id,
                    agent_run_id,
                    review_idempotency_id,
                )
                self._add_provenance(
                    opportunity,
                    "expected_close",
                    after["expected_close"],
                    principal,
                    source_type,
                    source_visit_id,
                    agent_run_id,
                    evidence=(field_evidence or {}).get("expected_close"),
                    source_text=changes.expected_close_group.source_text,
                    input_unit=None,
                    anchor_date=changes.expected_close_group.anchor_date,
                )
                changed_groups.append("expected_close")

        if not updates:
            return WriteResult(opportunity=opportunity, changed_groups=[])

        stmt = (
            update(Opportunity)
            .where(
                Opportunity.id == opportunity.id,
                Opportunity.version == base_version,
            )
            .values(**updates, version=Opportunity.version + 1)
        )
        result = await self.db.execute(stmt)
        if getattr(result, "rowcount", 0) != 1:
            raise VersionConflictError("商机版本已变化，请重新加载后再提交")

        await self.db.refresh(opportunity)
        await write_audit(
            self.db,
            actor_user_id=principal.user.id,
            action="opportunity.update",
            entity_type="opportunity",
            entity_id=opportunity.id,
            before_snapshot=before or None,
            after_snapshot=after or None,
        )
        await self.db.flush()
        return WriteResult(opportunity=opportunity, changed_groups=changed_groups)

    async def _load_scoped(
        self, opportunity_id: uuid.UUID, principal: Principal
    ) -> Opportunity:
        stmt = select(Opportunity).where(
            Opportunity.id == opportunity_id,
            Opportunity.deleted_at.is_(None),
        )
        predicate = build_scope_filter(
            owner_column=Opportunity.owner_user_id,
            team_column=Opportunity.team_id,
            principal=principal,
        )
        if predicate is not None:
            stmt = stmt.where(predicate)
        opportunity = (await self.db.execute(stmt)).scalar_one_or_none()
        if opportunity is None:
            raise OpportunityNotFoundError("商机不存在或不在当前数据范围内")
        return opportunity

    async def _check_source_visit(
        self, opportunity: Opportunity, source_visit_id: uuid.UUID
    ) -> None:
        customer_id = await self.db.scalar(
            select(Visit.customer_id).where(Visit.id == source_visit_id)
        )
        if customer_id is None or customer_id != opportunity.customer_id:
            raise FieldGroupValidationError("来源拜访与商机不属于同一客户")

    def _add_history(
        self,
        opportunity: Opportunity,
        field_group: str,
        old_snapshot: dict[str, Any],
        new_snapshot: dict[str, Any],
        principal: Principal,
        source_visit_id: uuid.UUID | None,
        agent_run_id: uuid.UUID | None,
        review_idempotency_id: uuid.UUID | None,
    ) -> None:
        self.db.add(
            OpportunityHistory(
                opportunity_id=opportunity.id,
                field_group=field_group,
                old_snapshot=old_snapshot,
                new_snapshot=new_snapshot,
                changed_by=principal.user.id,
                source_visit_id=source_visit_id,
                agent_run_id=agent_run_id,
                review_idempotency_id=review_idempotency_id,
            )
        )

    def _add_provenance(
        self,
        opportunity: Opportunity,
        field_group: str,
        value_snapshot: dict[str, Any],
        principal: Principal,
        source_type: str,
        source_visit_id: uuid.UUID | None,
        agent_run_id: uuid.UUID | None,
        *,
        evidence: FieldEvidence | None,
        source_text: str | None,
        input_unit: str | None,
        anchor_date: date | None,
    ) -> None:
        if evidence is not None:
            if evidence.source_text is not None:
                source_text = evidence.source_text
            if evidence.input_unit is not None:
                input_unit = evidence.input_unit
            if evidence.anchor_date is not None:
                anchor_date = evidence.anchor_date
        self.db.add(
            OpportunityFieldProvenance(
                opportunity_id=opportunity.id,
                field_group=field_group,
                value_snapshot=value_snapshot,
                source_type=source_type,
                source_visit_id=source_visit_id,
                agent_run_id=agent_run_id,
                source_attachment_id=(
                    evidence.source_attachment_id if evidence is not None else None
                ),
                evidence_id=evidence.evidence_id if evidence is not None else None,
                source_text=source_text,
                input_unit=input_unit,
                anchor_date=anchor_date,
                confirmed_by=principal.user.id,
            )
        )
