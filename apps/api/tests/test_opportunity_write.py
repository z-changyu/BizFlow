from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.amount import AmountGroup
from app.domain.close_date import ExpectedCloseGroup
from app.domain.errors import (
    FieldGroupValidationError,
    OpportunityNotFoundError,
    VersionConflictError,
)
from app.domain.opportunity import OpportunityChanges
from app.models import (
    AuditLog,
    OpportunityFieldProvenance,
    OpportunityHistory,
    OpportunityStageEvent,
    Visit,
)
from app.security.rbac import ScopeType
from app.services.opportunity_write import OpportunityWriteService
from tests.helpers import (
    create_customer,
    create_opportunity,
    create_role,
    create_team,
    create_user,
    make_principal,
)


async def setup_opportunity(db: AsyncSession):
    root = await create_team(db, "销售部")
    east = await create_team(db, "华东组", root)
    role = await create_role(db, "sales")
    user = await create_user(
        db, email="sales@test.dev", role_code="sales", team_id=east.id
    )
    customer = await create_customer(db, "测试客户", user, east)
    opportunity = await create_opportunity(db, customer, user, east)
    return user, opportunity, make_principal(user, role, ScopeType.OWN)


async def test_amount_update_writes_history_provenance_and_audit(
    db_session: AsyncSession,
) -> None:
    user, opportunity, principal = await setup_opportunity(db_session)
    service = OpportunityWriteService(db_session)

    result = await service.apply(
        opportunity_id=opportunity.id,
        base_version=1,
        changes=OpportunityChanges(
            amount_group=AmountGroup(
                mode="single",
                value="800000",
                currency="CNY",
                is_estimate=True,
                input_unit="ten_thousand",
                source_text="约 80 万",
            )
        ),
        principal=principal,
    )

    assert result.changed_groups == ["amount"]
    assert result.opportunity.version == 2
    assert result.opportunity.amount_value == Decimal("800000.00")
    assert result.opportunity.amount_currency == "CNY"

    history = (
        await db_session.execute(
            select(OpportunityHistory).where(
                OpportunityHistory.opportunity_id == opportunity.id,
                OpportunityHistory.field_group == "amount",
            )
        )
    ).scalar_one()
    assert history.old_snapshot["mode"] == "unknown"
    assert history.new_snapshot["value"] == "800000.00"
    assert history.changed_by == user.id

    provenance = (
        await db_session.execute(
            select(OpportunityFieldProvenance).where(
                OpportunityFieldProvenance.opportunity_id == opportunity.id,
                OpportunityFieldProvenance.field_group == "amount",
            )
        )
    ).scalar_one()
    assert provenance.source_type == "manual"
    assert provenance.source_text == "约 80 万"
    assert provenance.input_unit == "ten_thousand"
    assert provenance.confirmed_by == user.id

    audit = (
        await db_session.execute(
            select(AuditLog).where(
                AuditLog.entity_type == "opportunity",
                AuditLog.entity_id == opportunity.id,
            )
        )
    ).scalar_one()
    assert audit.action == "opportunity.update"
    assert audit.after_snapshot["amount"]["value"] == "800000.00"


async def test_stage_change_writes_stage_event_and_provenance(
    db_session: AsyncSession,
) -> None:
    user, opportunity, principal = await setup_opportunity(db_session)
    service = OpportunityWriteService(db_session)

    result = await service.apply(
        opportunity_id=opportunity.id,
        base_version=1,
        changes=OpportunityChanges(stage_code="needs_confirmed"),
        principal=principal,
        change_reason="客户确认需求",
    )

    assert result.changed_groups == ["stage"]
    assert result.opportunity.stage_code == "needs_confirmed"

    event = (
        await db_session.execute(
            select(OpportunityStageEvent).where(
                OpportunityStageEvent.opportunity_id == opportunity.id
            )
        )
    ).scalar_one()
    assert event.from_stage == "initial_contact"
    assert event.to_stage == "needs_confirmed"
    assert event.change_reason == "客户确认需求"
    assert event.changed_by == user.id

    history = (
        await db_session.execute(
            select(OpportunityHistory).where(
                OpportunityHistory.opportunity_id == opportunity.id,
                OpportunityHistory.field_group == "stage",
            )
        )
    ).scalar_one()
    assert history.new_snapshot == {"stage_code": "needs_confirmed"}

    provenance = (
        await db_session.execute(
            select(OpportunityFieldProvenance).where(
                OpportunityFieldProvenance.opportunity_id == opportunity.id,
                OpportunityFieldProvenance.field_group == "stage",
            )
        )
    ).scalar_one()
    assert provenance.source_type == "manual"


async def test_close_date_update_keeps_anchor(db_session: AsyncSession) -> None:
    _user, opportunity, principal = await setup_opportunity(db_session)
    service = OpportunityWriteService(db_session)

    result = await service.apply(
        opportunity_id=opportunity.id,
        base_version=1,
        changes=OpportunityChanges(
            expected_close_group=ExpectedCloseGroup(
                start="2027-01-01",
                end="2027-06-30",
                precision="half_year",
                source_text="明年上半年",
                anchor_date="2026-12-04",
            )
        ),
        principal=principal,
    )

    assert result.changed_groups == ["expected_close"]
    assert result.opportunity.expected_close_start == date(2027, 1, 1)
    assert result.opportunity.expected_close_end == date(2027, 6, 30)
    assert result.opportunity.expected_close_precision == "half_year"

    provenance = (
        await db_session.execute(
            select(OpportunityFieldProvenance).where(
                OpportunityFieldProvenance.opportunity_id == opportunity.id,
                OpportunityFieldProvenance.field_group == "expected_close",
            )
        )
    ).scalar_one()
    assert provenance.anchor_date == date(2026, 12, 4)
    assert provenance.source_text == "明年上半年"


async def test_basic_fields_write_history(db_session: AsyncSession) -> None:
    _user, opportunity, principal = await setup_opportunity(db_session)
    service = OpportunityWriteService(db_session)

    result = await service.apply(
        opportunity_id=opportunity.id,
        base_version=1,
        changes=OpportunityChanges(name="新商机", status="won"),
        principal=principal,
    )

    assert set(result.changed_groups) == {"basic", "status"}
    assert result.opportunity.name == "新商机"
    assert result.opportunity.status == "won"

    count = await db_session.scalar(
        select(func.count())
        .select_from(OpportunityHistory)
        .where(OpportunityHistory.opportunity_id == opportunity.id)
    )
    assert count == 2


async def test_version_conflict_is_rejected_before_writes(
    db_session: AsyncSession,
) -> None:
    _user, opportunity, principal = await setup_opportunity(db_session)
    service = OpportunityWriteService(db_session)

    with pytest.raises(VersionConflictError):
        await service.apply(
            opportunity_id=opportunity.id,
            base_version=99,
            changes=OpportunityChanges(name="新商机"),
            principal=principal,
        )

    assert opportunity.version == 1
    count = await db_session.scalar(
        select(func.count())
        .select_from(OpportunityHistory)
        .where(OpportunityHistory.opportunity_id == opportunity.id)
    )
    assert count == 0


async def test_out_of_scope_opportunity_is_hidden(
    db_session: AsyncSession,
) -> None:
    _user, _opportunity, principal = await setup_opportunity(db_session)
    other_team = await create_team(db_session, "华南组")
    other_user = await create_user(
        db_session, email="other@test.dev", role_code="sales", team_id=other_team.id
    )
    other_customer = await create_customer(
        db_session, "别人客户", other_user, other_team
    )
    other_opportunity = await create_opportunity(
        db_session, other_customer, other_user, other_team
    )
    service = OpportunityWriteService(db_session)

    with pytest.raises(OpportunityNotFoundError):
        await service.apply(
            opportunity_id=other_opportunity.id,
            base_version=1,
            changes=OpportunityChanges(name="越权修改"),
            principal=principal,
        )


async def test_same_amount_is_a_noop(db_session: AsyncSession) -> None:
    _user, opportunity, principal = await setup_opportunity(db_session)
    service = OpportunityWriteService(db_session)
    changes = OpportunityChanges(
        amount_group=AmountGroup(
            mode="single",
            value="800000",
            currency="CNY",
            is_estimate=True,
        )
    )

    first = await service.apply(
        opportunity_id=opportunity.id,
        base_version=1,
        changes=changes,
        principal=principal,
    )
    second = await service.apply(
        opportunity_id=opportunity.id,
        base_version=2,
        changes=changes,
        principal=principal,
    )

    assert first.changed_groups == ["amount"]
    assert second.changed_groups == []
    assert second.opportunity.version == 2

    count = await db_session.scalar(
        select(func.count())
        .select_from(OpportunityHistory)
        .where(OpportunityHistory.opportunity_id == opportunity.id)
    )
    assert count == 1


async def test_empty_changes_are_rejected(db_session: AsyncSession) -> None:
    _user, opportunity, principal = await setup_opportunity(db_session)
    service = OpportunityWriteService(db_session)

    with pytest.raises(FieldGroupValidationError):
        await service.apply(
            opportunity_id=opportunity.id,
            base_version=1,
            changes=OpportunityChanges(),
            principal=principal,
        )


async def test_source_visit_must_match_customer(
    db_session: AsyncSession,
) -> None:
    _user, opportunity, principal = await setup_opportunity(db_session)
    other_team = await create_team(db_session, "华南组")
    other_user = await create_user(
        db_session, email="other@test.dev", role_code="sales", team_id=other_team.id
    )
    other_customer = await create_customer(
        db_session, "别人客户", other_user, other_team
    )
    visit = Visit(
        customer_id=other_customer.id,
        owner_user_id=other_user.id,
        team_id=other_team.id,
        visit_at=datetime.now(UTC),
        status="completed",
    )
    db_session.add(visit)
    await db_session.flush()
    service = OpportunityWriteService(db_session)

    with pytest.raises(FieldGroupValidationError):
        await service.apply(
            opportunity_id=opportunity.id,
            base_version=1,
            changes=OpportunityChanges(name="新商机"),
            principal=principal,
            source_visit_id=visit.id,
        )
