"""End-to-end AgentRun workflow tests driven by FakeProvider."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.diff import normalize_amount
from app.agent.runner import execute_agent_run
from app.agent.runs import create_agent_run
from app.agent.schemas import RawAmount
from app.core.config import settings
from app.llm.base import LLMRequestError, LLMUsage
from app.llm.fake import FakeProvider
from app.models import (
    AgentEvent,
    AgentRun,
    Attachment,
    AttachmentBlock,
    AttachmentPage,
    Contact,
    ExtractionEvidence,
    FollowupTask,
    Opportunity,
    OpportunityFieldProvenance,
    OpportunityHistory,
    Team,
    Visit,
)
from tests.helpers import (
    create_customer,
    create_opportunity,
    create_user,
    make_principal,
    seed_role,
)

BUSINESS_MODELS = (
    Opportunity,
    OpportunityHistory,
    OpportunityFieldProvenance,
    FollowupTask,
)


def test_unknown_amount_with_value_is_blocked() -> None:
    snapshot, errors = normalize_amount(
        RawAmount(
            mode="unknown",
            value="800000",
            is_estimate=True,
            input_unit="万",
            source_text="预算约 80 万",
        )
    )
    assert snapshot is None
    assert errors == ["金额缺少币种或模式不明确，请人工确认"]


async def _seed_agent_env(db: AsyncSession, org: dict[str, Team]) -> dict[str, Any]:
    role = await seed_role(db, "sales")
    user = await create_user(
        db, email="agent@test.dev", role_code="sales", team_id=org["east"].id
    )
    customer = await create_customer(db, "星海科技", user, org["east"])
    contact = Contact(customer_id=customer.id, name="李总", title="采购总监")
    db.add(contact)
    await db.flush()

    visit = Visit(
        customer_id=customer.id,
        primary_contact_id=contact.id,
        owner_user_id=user.id,
        team_id=org["east"].id,
        visit_at=datetime(2026, 12, 5, 10, 0, tzinfo=UTC),
        raw_notes="客户计划明年上半年采购，预算约 80 万。",
        status="completed",
    )
    db.add(visit)
    await db.flush()

    opportunity = await create_opportunity(
        db, customer, user, org["east"], name="星海科技-数据平台"
    )

    attachment = Attachment(
        visit_id=visit.id,
        object_key=f"visits/{visit.id}/notes.txt",
        filename="纪要.txt",
        mime_type="text/plain",
        file_size=128,
        content_hash="a" * 64,
        parse_status="succeeded",
        parser_type="txt",
    )
    db.add(attachment)
    await db.flush()

    page = AttachmentPage(
        attachment_id=attachment.id,
        page_no=1,
        text="客户计划明年上半年采购，预算约 80 万。",
        char_count=24,
        ocr_used=False,
        parse_status="succeeded",
    )
    paragraph = AttachmentBlock(
        attachment_id=attachment.id,
        block_no=1,
        block_type="paragraph",
        paragraph_index=0,
        text="客户计划明年上半年采购，预算约 80 万。",
    )
    cell = AttachmentBlock(
        attachment_id=attachment.id,
        block_no=2,
        block_type="table_cell",
        table_index=0,
        row_index=0,
        column_index=0,
        text="预算 80 万",
    )
    db.add_all([page, paragraph, cell])
    await db.flush()

    return {
        "role": role,
        "user": user,
        "team": org["east"],
        "customer": customer,
        "contact": contact,
        "visit": visit,
        "opportunity": opportunity,
        "attachment": attachment,
        "page": page,
        "paragraph": paragraph,
        "cell": cell,
        "principal": make_principal(user, role, "own"),
    }


def _evidence(
    env: dict[str, Any], locator_type: str, locator: dict[str, Any], text: str
) -> dict[str, Any]:
    return {
        "attachment_id": str(env["attachment"].id),
        "locator_type": locator_type,
        "locator": locator,
        "source_text": text,
    }


def _base_extraction(env: dict[str, Any]) -> dict[str, Any]:
    return {
        "customer_name": "星海科技",
        "customer_evidence": _evidence(
            env, "page", {"page_no": 1}, "客户：星海科技"
        ),
        "opportunity_name": "星海科技-数据平台",
        "opportunity_evidence": _evidence(
            env, "page", {"page_no": 1}, "星海科技-数据平台"
        ),
        "contact_name": "李总",
        "contact_title": "采购总监",
        "contact_evidence": _evidence(
            env, "paragraph", {"paragraph_index": 0}, "李总，采购总监"
        ),
        "stage_code": "needs_confirmed",
        "stage_evidence": _evidence(
            env, "page", {"page_no": 1}, "需求已确认"
        ),
        "amount": {
            "mode": "single",
            "value": "800000",
            "currency": "CNY",
            "is_estimate": True,
            "input_unit": "ten_thousand",
            "source_text": "约 80 万",
        },
        "amount_evidence": _evidence(
            env, "page", {"page_no": 1}, "预算约 80 万"
        ),
        "expected_close": {
            "start": "2027-01-01",
            "end": "2027-06-30",
            "precision": "half_year",
            "source_text": "明年上半年",
            "anchor_date": "2026-12-05",
        },
        "close_evidence": _evidence(
            env, "page", {"page_no": 1}, "明年上半年"
        ),
        "tasks": [
            {
                "title": "安排产品演示",
                "due_at": "2026-12-12T10:00:00+00:00",
                "priority": "high",
                "evidence": _evidence(
                    env, "paragraph", {"paragraph_index": 0}, "安排产品演示"
                ),
            }
        ],
        "summary": "客户已确认需求，预计明年上半年采购。",
    }


def _sample_full(env: dict[str, Any]) -> dict[str, Any]:
    return _base_extraction(env)


def _sample_amount_missing_currency(env: dict[str, Any]) -> dict[str, Any]:
    data = _base_extraction(env)
    data["amount"] = {
        "mode": "single",
        "value": "800000",
        "currency": None,
        "is_estimate": True,
        "input_unit": "ten_thousand",
        "source_text": "约 80 万",
    }
    return data


def _sample_amount_range(env: dict[str, Any]) -> dict[str, Any]:
    data = _base_extraction(env)
    data["amount"] = {
        "mode": "range",
        "min_value": "800000",
        "max_value": "1000000",
        "currency": "CNY",
        "is_estimate": True,
        "input_unit": "ten_thousand",
        "source_text": "80-100 万",
    }
    return data


def _sample_no_amount(env: dict[str, Any]) -> dict[str, Any]:
    data = _base_extraction(env)
    data["amount"] = None
    data["amount_evidence"] = None
    return data


def _sample_close_missing_anchor(env: dict[str, Any]) -> dict[str, Any]:
    data = _base_extraction(env)
    data["expected_close"] = {
        "start": "2027-01-01",
        "end": "2027-06-30",
        "precision": "half_year",
        "source_text": "明年上半年",
        "anchor_date": None,
    }
    return data


def _sample_close_absolute(env: dict[str, Any]) -> dict[str, Any]:
    data = _base_extraction(env)
    data["expected_close"] = {
        "start": "2027-03-15",
        "end": "2027-03-15",
        "precision": "exact_day",
        "source_text": "2027年3月15日签约",
        "anchor_date": None,
    }
    return data


def _sample_customer_ambiguous(env: dict[str, Any]) -> dict[str, Any]:
    return _base_extraction(env)


def _sample_bad_attachment(env: dict[str, Any]) -> dict[str, Any]:
    data = _base_extraction(env)
    data["amount_evidence"] = {
        "attachment_id": str(uuid.uuid4()),
        "locator_type": "page",
        "locator": {"page_no": 1},
        "source_text": "预算约 80 万",
    }
    return data


def _sample_bad_page(env: dict[str, Any]) -> dict[str, Any]:
    data = _base_extraction(env)
    data["stage_evidence"] = _evidence(
        env, "page", {"page_no": 9}, "需求已确认"
    )
    return data


def _sample_task_only(env: dict[str, Any]) -> dict[str, Any]:
    return {
        "tasks": [
            {
                "title": "发送报价单",
                "priority": "normal",
                "evidence": _evidence(
                    env, "char_range", {"start": 0, "end": 8}, "发送报价单"
                ),
            }
        ],
        "summary": "仅提取到待办任务。",
    }


SAMPLES = [
    pytest.param(
        {
            "build": _sample_full,
            "fields": 5,
            "tasks": 1,
            "evidences": 6,
        },
        id="full",
    ),
    pytest.param(
        {
            "build": _sample_amount_missing_currency,
            "fields": 5,
            "tasks": 1,
            "evidences": 6,
            "error": ("amount.amount_group", "金额缺少币种"),
            "null_value": True,
        },
        id="amount-missing-currency",
    ),
    pytest.param(
        {
            "build": _sample_amount_range,
            "fields": 5,
            "tasks": 1,
            "evidences": 6,
        },
        id="amount-range",
    ),
    pytest.param(
        {
            "build": _sample_no_amount,
            "fields": 4,
            "tasks": 1,
            "evidences": 5,
        },
        id="no-amount",
    ),
    pytest.param(
        {
            "build": _sample_close_missing_anchor,
            "fields": 5,
            "tasks": 1,
            "evidences": 6,
            "error": ("expected_close.expected_close_group", "缺少锚点日期"),
            "null_value": True,
        },
        id="close-missing-anchor",
    ),
    pytest.param(
        {
            "build": _sample_close_absolute,
            "fields": 5,
            "tasks": 1,
            "evidences": 6,
        },
        id="close-absolute",
    ),
    pytest.param(
        {
            "build": _sample_customer_ambiguous,
            "fields": 5,
            "tasks": 1,
            "evidences": 6,
            "extra_customers": ["星海科技（北京）"],
            "ambiguous": True,
        },
        id="customer-ambiguous",
    ),
    pytest.param(
        {
            "build": _sample_bad_attachment,
            "fields": 5,
            "tasks": 1,
            "evidences": 5,
            "error": ("amount.amount_group", "证据附件不属于本次拜访"),
        },
        id="bad-attachment",
    ),
    pytest.param(
        {
            "build": _sample_bad_page,
            "fields": 5,
            "tasks": 1,
            "evidences": 5,
            "error": ("stage.stage_code", "证据页不存在"),
        },
        id="bad-page",
    ),
    pytest.param(
        {
            "build": _sample_task_only,
            "fields": 0,
            "tasks": 1,
            "evidences": 1,
        },
        id="task-only",
    ),
]


async def _business_counts(db: AsyncSession) -> dict[str, int]:
    return {
        model.__tablename__: await db.scalar(
            select(func.count()).select_from(model)
        )
        for model in BUSINESS_MODELS
    }


async def _run(
    db: AsyncSession, env: dict[str, Any], extraction: dict[str, Any]
) -> tuple[AgentRun, FakeProvider]:
    provider = FakeProvider([extraction])
    run = await create_agent_run(
        db, visit=env["visit"], principal=env["principal"]
    )
    result = await execute_agent_run(db, run.id, provider)
    assert result is not None
    return result, provider


def _field(diff: dict[str, Any], name: str) -> dict[str, Any]:
    return next(
        item
        for item in diff["fields"]
        if f"{item['field_group']}.{item['field']}" == name
    )


@pytest.mark.parametrize("sample", SAMPLES)
async def test_agent_workflow_samples(
    sample: dict[str, Any],
    db_session: AsyncSession,
    org: dict[str, Team],
) -> None:
    env = await _seed_agent_env(db_session, org)
    for name in sample.get("extra_customers", []):
        await create_customer(db_session, name, env["user"], env["team"])

    baseline = await _business_counts(db_session)
    run, _ = await _run(db_session, env, sample["build"](env))

    assert run.status == "completed"
    assert run.review_status == "pending"
    diff = run.diff_snapshot
    assert diff is not None
    assert len(diff["fields"]) == sample["fields"]
    assert len(diff["tasks"]) == sample["tasks"]
    assert diff["target_opportunity_id"] == str(env["opportunity"].id)

    evidences = (
        await db_session.execute(
            select(ExtractionEvidence)
            .where(ExtractionEvidence.agent_run_id == run.id)
            .order_by(ExtractionEvidence.field_name)
        )
    ).scalars().all()
    assert len(evidences) == sample["evidences"]
    for evidence in evidences:
        assert evidence.source_attachment_id == env["attachment"].id

    if "error" in sample:
        field_name, message = sample["error"]
        field = _field(diff, field_name)
        assert any(message in item for item in field["validation_errors"])
        if sample.get("null_value"):
            assert field["new_value"] is None
    elif not sample.get("ambiguous"):
        assert all(not item["validation_errors"] for item in diff["fields"])

    if sample.get("ambiguous"):
        customer_field = _field(diff, "customer.customer_name")
        assert any(
            "多个候选" in item for item in customer_field["validation_errors"]
        )
        assert len(diff["customer_candidates"]) == 2
        assert customer_field["confidence"] < 0.9

    assert await _business_counts(db_session) == baseline


async def test_full_run_persists_evidence_and_events(
    db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_agent_env(db_session, org)
    run, provider = await _run(db_session, env, _base_extraction(env))

    assert run.status == "completed"
    assert run.prompt_version is not None
    assert run.schema_version is not None
    assert run.workflow_version is not None
    assert run.confidence_policy_version == "v1"
    assert run.input_snapshot["context_text"]
    assert run.input_snapshot["context_truncated"] is False
    assert len(provider.calls) == 1

    diff = run.diff_snapshot
    assert [item["field"] for item in diff["fields"]] == [
        "customer_name",
        "contact_name",
        "stage_code",
        "amount_group",
        "expected_close_group",
    ]
    assert _field(diff, "customer.customer_name")["confidence"] == 0.9
    assert _field(diff, "contact.contact_name")["confidence"] == 0.8
    assert _field(diff, "stage.stage_code")["confidence"] == 0.85
    assert _field(diff, "amount.amount_group")["confidence"] == 0.9
    assert _field(diff, "expected_close.expected_close_group")[
        "confidence"
    ] == 0.85
    amount = _field(diff, "amount.amount_group")["new_value"]
    assert amount["mode"] == "single"
    assert amount["value"] == "800000.00"
    assert amount["currency"] == "CNY"

    evidences = {
        item.field_name: item
        for item in (
            await db_session.execute(
                select(ExtractionEvidence).where(
                    ExtractionEvidence.agent_run_id == run.id
                )
            )
        ).scalars().all()
    }
    assert set(evidences) == {
        "customer.customer_name",
        "contact.contact_name",
        "stage.stage_code",
        "amount.amount_group",
        "expected_close.expected_close_group",
        "task.0",
    }
    assert evidences["customer.customer_name"].attachment_page_id == env["page"].id
    assert evidences["customer.customer_name"].attachment_block_id is None
    assert (
        evidences["contact.contact_name"].attachment_block_id
        == env["paragraph"].id
    )
    assert evidences["contact.contact_name"].attachment_page_id is None
    assert evidences["task.0"].attachment_block_id == env["paragraph"].id

    events = (
        await db_session.execute(
            select(AgentEvent)
            .where(AgentEvent.agent_run_id == run.id)
            .order_by(AgentEvent.event_seq)
        )
    ).scalars().all()
    assert [item.event_seq for item in events] == [1, 2, 3, 4, 5, 6]
    assert [item.event_type for item in events] == [
        "agent.node.completed",
        "agent.node.completed",
        "agent.node.completed",
        "agent.node.completed",
        "agent.node.completed",
        "agent.run.completed",
    ]
    assert [item.payload["node"] for item in events[:5]] == [
        "load_visit_context",
        "extract_visit_fields",
        "resolve_customer",
        "resolve_opportunity",
        "build_diff",
    ]


async def test_agent_run_records_token_usage_and_cost(
    db_session: AsyncSession, org: dict[str, Team], monkeypatch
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

    result = await execute_agent_run(db_session, run.id, provider)

    assert result is not None
    assert result.status == "completed"
    assert result.llm_usage == {
        "prompt_tokens": 1000,
        "completion_tokens": 500,
        "total_tokens": 1500,
        "cached_tokens": 0,
        "calls": 1,
    }
    assert result.llm_cost == Decimal("0.0060")
    assert result.llm_cost_currency == "CNY"


async def test_agent_run_aggregates_usage_across_retries(
    db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_agent_env(db_session, org)
    invalid = _base_extraction(env)
    invalid["stage_code"] = "bad_stage"
    provider = FakeProvider(
        [invalid, _base_extraction(env)],
        usages=[
            LLMUsage(prompt_tokens=100, completion_tokens=40, total_tokens=140),
            LLMUsage(prompt_tokens=200, completion_tokens=60, total_tokens=260),
        ],
    )
    run = await create_agent_run(
        db_session, visit=env["visit"], principal=env["principal"]
    )

    result = await execute_agent_run(db_session, run.id, provider)

    assert result is not None
    assert result.status == "completed"
    assert result.llm_usage == {
        "prompt_tokens": 300,
        "completion_tokens": 100,
        "total_tokens": 400,
        "cached_tokens": 0,
        "calls": 2,
    }


async def test_agent_run_retries_invalid_output(
    db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_agent_env(db_session, org)
    invalid = _base_extraction(env)
    invalid["stage_code"] = "bad_stage"
    valid = _base_extraction(env)
    provider = FakeProvider([invalid, valid])
    run = await create_agent_run(
        db_session, visit=env["visit"], principal=env["principal"]
    )

    result = await execute_agent_run(db_session, run.id, provider)

    assert result is not None
    assert result.status == "completed"
    assert len(provider.calls) == 2
    assert provider.calls[1]["messages"][-1]["content"].startswith(
        "上次输出未通过校验"
    )
    assert _field(result.diff_snapshot, "stage.stage_code")["new_value"] == (
        "needs_confirmed"
    )


async def test_agent_run_fails_after_retries_exhausted(
    db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_agent_env(db_session, org)
    invalid = _base_extraction(env)
    invalid["stage_code"] = "bad_stage"
    provider = FakeProvider(
        [invalid, invalid, invalid],
        usages=[
            LLMUsage(prompt_tokens=10, completion_tokens=5, total_tokens=15)
            for _ in range(3)
        ],
    )
    run = await create_agent_run(
        db_session, visit=env["visit"], principal=env["principal"]
    )
    baseline = await _business_counts(db_session)

    result = await execute_agent_run(db_session, run.id, provider)

    assert result is not None
    assert result.status == "failed"
    assert result.output_snapshot["error"]["code"] == "llm_output_error"
    assert len(provider.calls) == 3
    assert result.llm_usage["calls"] == 3
    assert result.llm_usage["prompt_tokens"] == 30
    assert await _business_counts(db_session) == baseline

    events = (
        await db_session.execute(
            select(AgentEvent)
            .where(AgentEvent.agent_run_id == run.id)
            .order_by(AgentEvent.event_seq)
        )
    ).scalars().all()
    # Events emitted by the failed attempt are dropped; only the failure
    # marker survives, so a retry starts from a clean sequence.
    assert [item.event_type for item in events] == ["agent.run.failed"]


async def test_agent_run_can_retry_after_failure(
    db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_agent_env(db_session, org)
    invalid = _base_extraction(env)
    invalid["stage_code"] = "bad_stage"
    run = await create_agent_run(
        db_session, visit=env["visit"], principal=env["principal"]
    )

    first = await execute_agent_run(
        db_session, run.id, FakeProvider([invalid, invalid, invalid])
    )
    assert first is not None
    assert first.status == "failed"

    second = await execute_agent_run(
        db_session, run.id, FakeProvider([_base_extraction(env)])
    )
    assert second is not None
    assert second.status == "completed"

    events = (
        await db_session.execute(
            select(AgentEvent)
            .where(AgentEvent.agent_run_id == run.id)
            .order_by(AgentEvent.event_seq)
        )
    ).scalars().all()
    assert [item.event_seq for item in events] == list(range(1, 8))
    assert events[0].event_type == "agent.run.failed"
    assert events[-1].event_type == "agent.run.completed"


async def test_agent_run_marks_provider_error_failed(
    db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_agent_env(db_session, org)
    provider = FakeProvider([LLMRequestError("上游超时", status_code=504)])
    run = await create_agent_run(
        db_session, visit=env["visit"], principal=env["principal"]
    )

    result = await execute_agent_run(db_session, run.id, provider)

    assert result is not None
    assert result.status == "failed"
    assert result.output_snapshot["error"]["code"] == "llm_request_error"
