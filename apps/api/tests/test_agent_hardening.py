"""Hardening tests: truncation safety, retry hygiene, permissions, matching,
cost accounting and review reopening."""

from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.context import load_context, load_principal
from app.agent.errors import AgentPermissionError
from app.agent.matching import names_match, normalize_entity_name
from app.agent.runner import execute_agent_run
from app.agent.runs import create_agent_run
from app.core.config import settings
from app.llm.fake import FakeProvider
from app.llm.pricing import estimate_cost
from app.models import AgentEvent, AgentRun, Attachment, AttachmentPage, Team
from tests.helpers import auth_headers, create_user, login
from tests.test_agent_workflow import _base_extraction, _seed_agent_env


def test_normalize_entity_name_strips_noise() -> None:
    assert normalize_entity_name("星海科技（华东）") == "星海科技"
    assert normalize_entity_name("星海科技有限责任公司") == "星海科技"
    assert normalize_entity_name("星海科技-北京") == "星海科技"
    assert normalize_entity_name("  星海 科技  ") == "星海科技"
    assert normalize_entity_name("ＡＢＣ公司") == "abc"
    assert normalize_entity_name(None) == ""


def test_names_match_handles_variants() -> None:
    assert names_match("星海科技（华东）", "星海科技")
    assert names_match("星海科技", "星海科技有限责任公司")
    assert not names_match("星海科技", "云海科技")
    assert not names_match("", "星海科技")


async def test_truncated_context_excludes_uncited_locators(
    db_session: AsyncSession, org: dict[str, Team], monkeypatch
) -> None:
    """A locator the model cannot see must not remain citable as evidence."""
    # Small enough that only the notes and the first page fit.
    monkeypatch.setattr(settings, "agent_max_context_chars", 120)
    env = await _seed_agent_env(db_session, org)
    attachment = Attachment(
        visit_id=env["visit"].id,
        object_key="visits/x/long.txt",
        filename="长纪要.txt",
        mime_type="text/plain",
        file_size=1000,
        content_hash="b" * 64,
        parse_status="succeeded",
        parser_type="txt",
    )
    db_session.add(attachment)
    await db_session.flush()
    for page_no in range(2, 8):
        db_session.add(
            AttachmentPage(
                attachment_id=attachment.id,
                page_no=page_no,
                text="很长的附件内容。" * 40,
                char_count=280,
                ocr_used=False,
                parse_status="succeeded",
            )
        )
    await db_session.flush()

    run = await _make_run(db_session, env)
    principal = await load_principal(db_session, run)
    context = await load_context(db_session, run, principal)

    assert context["context_truncated"] is True
    assert context["excluded_locators"]
    kept_pages = {
        (page["attachment_id"], page["page_no"]) for page in context["pages"]
    }
    excluded_pages = {
        (item["attachment_id"], item["locator"].get("page_no"))
        for item in context["excluded_locators"]
        if item["locator_type"] == "page"
    }
    assert excluded_pages
    # Nothing excluded may still be present in the citable page list.
    assert not (excluded_pages & kept_pages)
    # Every cited page text must actually appear in the visible context.
    for page in context["pages"]:
        assert page["text"][:20] in context["context_text"]


async def _make_run(db_session: AsyncSession, env: dict) -> AgentRun:
    return await create_agent_run(
        db_session, visit=env["visit"], principal=env["principal"]
    )


async def test_agent_requires_opportunity_read_permission(
    db_session: AsyncSession, org: dict[str, Team]
) -> None:
    from app.models import RolePermission

    env = await _seed_agent_env(db_session, org)
    run = await _make_run(db_session, env)
    row = (
        await db_session.execute(
            select(RolePermission).where(
                RolePermission.role_id == env["role"].id,
                RolePermission.permission_key == "opportunity:read",
            )
        )
    ).scalar_one()
    await db_session.delete(row)
    await db_session.flush()

    with pytest.raises(AgentPermissionError):
        await load_principal(db_session, run)


async def test_failed_attempt_leaves_only_failure_event(
    db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_agent_env(db_session, org)
    invalid = _base_extraction(env)
    invalid["stage_code"] = "bad_stage"
    run = await _make_run(db_session, env)

    result = await execute_agent_run(
        db_session, run.id, FakeProvider([invalid, invalid, invalid])
    )

    assert result is not None
    assert result.status == "failed"
    events = (
        await db_session.execute(
            select(AgentEvent)
            .where(AgentEvent.agent_run_id == run.id)
            .order_by(AgentEvent.event_seq)
        )
    ).scalars().all()
    assert [item.event_type for item in events] == ["agent.run.failed"]


async def test_analyze_returns_503_when_enqueue_fails(
    client: AsyncClient,
    db_session: AsyncSession,
    org: dict[str, Team],
    monkeypatch,
) -> None:
    env = await _seed_agent_env(db_session, org)

    async def fail_enqueue(run_id) -> bool:
        return False

    monkeypatch.setattr(
        "app.api.routes.agent_runs.enqueue_agent_run", fail_enqueue
    )
    headers = auth_headers(await login(client, env["user"].email))

    response = await client.post(
        f"/api/visits/{env['visit'].id}/analyze", headers=headers
    )

    assert response.status_code == 503
    runs = (
        await db_session.execute(
            select(AgentRun).where(AgentRun.visit_id == env["visit"].id)
        )
    ).scalars().all()
    assert len(runs) == 1
    assert runs[0].status == "failed"
    assert runs[0].output_snapshot["error"]["code"] == "enqueue_failed"


async def test_reopen_rejected_run(
    client: AsyncClient,
    db_session: AsyncSession,
    org: dict[str, Team],
    monkeypatch,
) -> None:
    env = await _seed_agent_env(db_session, org)
    run = await _make_run(db_session, env)
    await execute_agent_run(db_session, run.id, FakeProvider([_base_extraction(env)]))
    run.review_status = "rejected"
    await db_session.commit()
    headers = auth_headers(await login(client, env["user"].email))

    response = await client.post(f"/api/agent-runs/{run.id}/reopen", headers=headers)

    assert response.status_code == 200
    assert response.json()["review_status"] == "pending"


async def test_reopen_rejects_approved_run(
    client: AsyncClient,
    db_session: AsyncSession,
    org: dict[str, Team],
) -> None:
    env = await _seed_agent_env(db_session, org)
    run = await _make_run(db_session, env)
    await execute_agent_run(db_session, run.id, FakeProvider([_base_extraction(env)]))
    run.review_status = "approved"
    await db_session.commit()
    headers = auth_headers(await login(client, env["user"].email))

    response = await client.post(f"/api/agent-runs/{run.id}/reopen", headers=headers)

    assert response.status_code == 409


async def test_reopen_requires_permission(
    client: AsyncClient,
    db_session: AsyncSession,
    org: dict[str, Team],
) -> None:
    env = await _seed_agent_env(db_session, org)
    run = await _make_run(db_session, env)
    await execute_agent_run(db_session, run.id, FakeProvider([_base_extraction(env)]))
    run.review_status = "rejected"
    await db_session.commit()
    other = await create_user(
        db_session, email="reopen-other@test.dev", role_code="sales",
        team_id=org["north"].id,
    )
    headers = auth_headers(await login(client, other.email))

    response = await client.post(f"/api/agent-runs/{run.id}/reopen", headers=headers)

    assert response.status_code == 404


async def test_usage_aggregates_visible_runs(
    client: AsyncClient,
    db_session: AsyncSession,
    org: dict[str, Team],
    monkeypatch,
) -> None:
    monkeypatch.setattr(settings, "llm_input_price_per_million", Decimal("2"))
    monkeypatch.setattr(settings, "llm_output_price_per_million", Decimal("8"))
    env = await _seed_agent_env(db_session, org)
    run = await _make_run(db_session, env)
    await execute_agent_run(db_session, run.id, FakeProvider([_base_extraction(env)]))
    headers = auth_headers(await login(client, env["user"].email))

    response = await client.get("/api/agent-runs/usage", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["run_count"] == 1
    assert body["total_tokens"] >= 0
    assert "cached_tokens" in body


async def test_usage_hides_other_team_runs(
    client: AsyncClient,
    db_session: AsyncSession,
    org: dict[str, Team],
) -> None:
    env = await _seed_agent_env(db_session, org)
    run = await _make_run(db_session, env)
    await execute_agent_run(db_session, run.id, FakeProvider([_base_extraction(env)]))
    other = await create_user(
        db_session, email="usage-other@test.dev", role_code="sales",
        team_id=org["north"].id,
    )
    headers = auth_headers(await login(client, other.email))

    response = await client.get("/api/agent-runs/usage", headers=headers)

    assert response.status_code == 200
    assert response.json()["run_count"] == 0


def test_cached_tokens_use_separate_price(monkeypatch) -> None:
    monkeypatch.setattr(settings, "llm_input_price_per_million", Decimal("2"))
    monkeypatch.setattr(settings, "llm_output_price_per_million", Decimal("8"))
    monkeypatch.setattr(settings, "llm_cached_input_price_per_million", Decimal("0.5"))

    cost, _ = estimate_cost(
        {
            "prompt_tokens": 1000,
            "cached_tokens": 1000,
            "completion_tokens": 0,
            "total_tokens": 1000,
        }
    )

    assert cost == Decimal("0.0005")


def test_cached_tokens_default_to_input_price(monkeypatch) -> None:
    monkeypatch.setattr(settings, "llm_input_price_per_million", Decimal("2"))
    monkeypatch.setattr(settings, "llm_output_price_per_million", Decimal("8"))
    monkeypatch.setattr(settings, "llm_cached_input_price_per_million", None)

    cost, _ = estimate_cost(
        {
            "prompt_tokens": 1000,
            "cached_tokens": 1000,
            "completion_tokens": 0,
            "total_tokens": 1000,
        }
    )

    assert cost == Decimal("0.0020")


def test_cost_is_none_without_prices(monkeypatch) -> None:
    monkeypatch.setattr(settings, "llm_input_price_per_million", None)
    monkeypatch.setattr(settings, "llm_output_price_per_million", None)

    cost, currency = estimate_cost({"prompt_tokens": 10, "completion_tokens": 5})

    assert cost is None
    assert currency


async def test_confidence_drops_for_partial_parse(
    db_session: AsyncSession, org: dict[str, Team], monkeypatch
) -> None:
    env = await _seed_agent_env(db_session, org)
    attachment = (
        await db_session.execute(
            select(Attachment).where(Attachment.visit_id == env["visit"].id)
        )
    ).scalar_one()
    attachment.parse_status = "partial"
    await db_session.flush()

    run = await _make_run(db_session, env)
    result = await execute_agent_run(
        db_session, run.id, FakeProvider([_base_extraction(env)])
    )

    assert result is not None
    assert result.status == "completed"
    fields = {
        f"{item['field_group']}.{item['field']}": item
        for item in result.diff_snapshot["fields"]
    }
    assert fields["customer.customer_name"]["confidence"] < 0.9


async def test_seed_role_is_used_for_permission_check(
    db_session: AsyncSession, org: dict[str, Team]
) -> None:
    """Sanity: a fully seeded sales role passes the tightened check."""
    env = await _seed_agent_env(db_session, org)
    run = await _make_run(db_session, env)

    principal = await load_principal(db_session, run)

    assert principal.user.id == env["user"].id
