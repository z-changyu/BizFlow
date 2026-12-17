"""Read-only agent tool tests: scope isolation, safety and the tool loop."""

import uuid

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.runner import execute_agent_run
from app.agent.runs import create_agent_run
from app.agent.tools import MAX_TOOL_ROWS, execute_tool, tool_specs
from app.core.config import settings
from app.llm.base import LLMConfigError, ToolCall, ToolTurn
from app.llm.fake import FakeProvider, tool_turn
from app.models import (
    AgentEvent,
    FollowupTask,
    Opportunity,
    OpportunityFieldProvenance,
    OpportunityHistory,
    Team,
)
from tests.helpers import create_customer, create_opportunity, create_user
from tests.test_agent_workflow import _base_extraction, _seed_agent_env

BUSINESS_MODELS = (
    Opportunity,
    OpportunityHistory,
    OpportunityFieldProvenance,
    FollowupTask,
)


async def _business_counts(db: AsyncSession) -> dict[str, int]:
    return {
        model.__tablename__: await db.scalar(
            select(func.count()).select_from(model)
        )
        for model in BUSINESS_MODELS
    }


def test_tool_specs_are_read_only_and_bounded() -> None:
    specs = tool_specs()
    names = {item["function"]["name"] for item in specs}
    assert names == {
        "search_customers",
        "list_customer_opportunities",
        "list_customer_contacts",
        "list_customer_visits",
    }
    for item in specs:
        parameters = item["function"]["parameters"]
        assert parameters["additionalProperties"] is False
        assert parameters["required"]
        assert "sql" not in item["function"]["description"].lower()


async def test_unknown_tool_returns_error_without_raising(
    db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_agent_env(db_session, org)

    result = await execute_tool(
        db_session, env["principal"], "drop_table", {"query": "x"}
    )

    assert "未注册的工具" in result["error"]


async def test_tool_arguments_are_validated(
    db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_agent_env(db_session, org)

    empty = await execute_tool(
        db_session, env["principal"], "search_customers", {"query": "  "}
    )
    bad_limit = await execute_tool(
        db_session, env["principal"], "search_customers", {"query": "星海", "limit": 0}
    )
    bad_uuid = await execute_tool(
        db_session,
        env["principal"],
        "list_customer_opportunities",
        {"customer_id": "not-a-uuid"},
    )

    assert "query" in empty["error"]
    assert "limit" in bad_limit["error"]
    assert "customer_id" in bad_uuid["error"]


async def test_search_customers_respects_data_scope(
    db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_agent_env(db_session, org)
    other = await create_user(
        db_session, email="tool-other@test.dev", role_code="sales", team_id=org["north"].id
    )
    await create_customer(db_session, "星海科技（外部）", other, org["north"])

    mine = await execute_tool(
        db_session, env["principal"], "search_customers", {"query": "星海"}
    )

    assert [item["name"] for item in mine["customers"]] == ["星海科技"]


async def test_list_opportunities_limit_is_capped(
    db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_agent_env(db_session, org)
    for index in range(MAX_TOOL_ROWS + 3):
        await create_opportunity(
            db_session,
            env["customer"],
            env["user"],
            env["team"],
            name=f"商机-{index}",
        )

    result = await execute_tool(
        db_session,
        env["principal"],
        "list_customer_opportunities",
        {"customer_id": str(env["customer"].id), "limit": 999},
    )

    assert len(result["opportunities"]) == MAX_TOOL_ROWS


async def test_tools_never_write_business_tables(
    db_session: AsyncSession, org: dict[str, Team]
) -> None:
    env = await _seed_agent_env(db_session, org)
    baseline = await _business_counts(db_session)

    await execute_tool(
        db_session, env["principal"], "search_customers", {"query": "星海"}
    )
    await execute_tool(
        db_session,
        env["principal"],
        "list_customer_opportunities",
        {"customer_id": str(env["customer"].id)},
    )
    await execute_tool(
        db_session,
        env["principal"],
        "list_customer_contacts",
        {"customer_id": str(env["customer"].id)},
    )
    await execute_tool(
        db_session,
        env["principal"],
        "list_customer_visits",
        {"customer_id": str(env["customer"].id)},
    )

    assert await _business_counts(db_session) == baseline


async def test_tool_loop_runs_and_feeds_extraction(
    db_session: AsyncSession, org: dict[str, Team], monkeypatch
) -> None:
    monkeypatch.setattr(settings, "llm_supports_tool_calling", True)
    env = await _seed_agent_env(db_session, org)
    baseline = await _business_counts(db_session)
    provider = FakeProvider(
        [_base_extraction(env)],
        tool_turns=[
            tool_turn(
                [
                    (
                        "search_customers",
                        {"query": "星海"},
                    )
                ]
            ),
            tool_turn([]),
        ],
    )
    run = await create_agent_run(
        db_session, visit=env["visit"], principal=env["principal"]
    )

    result = await execute_agent_run(db_session, run.id, provider)

    assert result is not None
    assert result.status == "completed"
    assert len(provider.tool_calls) == 2
    assert result.input_snapshot["tool_results"][0]["tool"] == "search_customers"
    assert result.input_snapshot["tool_results"][0]["result"]["customers"]
    assert provider.calls[0]["messages"][-1]["content"].count("只读工具查询结果") == 1
    assert await _business_counts(db_session) == baseline

    events = (
        await db_session.execute(
            select(AgentEvent)
            .where(AgentEvent.agent_run_id == run.id)
            .order_by(AgentEvent.event_seq)
        )
    ).scalars().all()
    types = [item.event_type for item in events]
    assert types.count("agent.tool.called") == 1
    assert "agent.node.completed" in types
    assert events[-1].event_type == "agent.run.completed"
    assert [item.event_seq for item in events] == list(range(1, len(events) + 1))


async def test_tool_loop_stops_at_max_rounds(
    db_session: AsyncSession, org: dict[str, Team], monkeypatch
) -> None:
    monkeypatch.setattr(settings, "llm_supports_tool_calling", True)
    monkeypatch.setattr(settings, "agent_max_tool_rounds", 2)
    env = await _seed_agent_env(db_session, org)
    endless = tool_turn([("search_customers", {"query": "星海"})])
    provider = FakeProvider(
        [_base_extraction(env)], tool_turns=[endless, endless, endless]
    )
    run = await create_agent_run(
        db_session, visit=env["visit"], principal=env["principal"]
    )

    result = await execute_agent_run(db_session, run.id, provider)

    assert result is not None
    assert result.status == "completed"
    assert len(provider.tool_calls) == 2


async def test_tool_loop_caps_calls_per_round(
    db_session: AsyncSession, org: dict[str, Team], monkeypatch
) -> None:
    monkeypatch.setattr(settings, "llm_supports_tool_calling", True)
    monkeypatch.setattr(settings, "agent_max_tool_rounds", 1)
    monkeypatch.setattr(settings, "agent_max_tool_calls_per_round", 1)
    env = await _seed_agent_env(db_session, org)
    provider = FakeProvider(
        [_base_extraction(env)],
        tool_turns=[
            tool_turn(
                [
                    ("search_customers", {"query": "星海"}),
                    ("search_customers", {"query": "星海"}),
                ]
            )
        ],
    )
    run = await create_agent_run(
        db_session, visit=env["visit"], principal=env["principal"]
    )

    result = await execute_agent_run(db_session, run.id, provider)

    assert result is not None
    assert result.status == "completed"
    assert len(result.input_snapshot["tool_results"]) == 1


async def test_tool_failure_does_not_break_run(
    db_session: AsyncSession, org: dict[str, Team], monkeypatch
) -> None:
    monkeypatch.setattr(settings, "llm_supports_tool_calling", True)
    env = await _seed_agent_env(db_session, org)
    provider = FakeProvider(
        [_base_extraction(env)],
        tool_turns=[LLMConfigError("上游不支持 tools")],
    )
    run = await create_agent_run(
        db_session, visit=env["visit"], principal=env["principal"]
    )

    result = await execute_agent_run(db_session, run.id, provider)

    assert result is not None
    assert result.status == "completed"
    assert result.input_snapshot["tool_results"] == []
    events = (
        await db_session.execute(
            select(AgentEvent)
            .where(AgentEvent.agent_run_id == run.id)
            .order_by(AgentEvent.event_seq)
        )
    ).scalars().all()
    assert [item.event_type for item in events].count("agent.tool.failed") == 1


async def test_graph_is_unchanged_when_tool_calling_disabled(
    db_session: AsyncSession, org: dict[str, Team], monkeypatch
) -> None:
    monkeypatch.setattr(settings, "llm_supports_tool_calling", False)
    env = await _seed_agent_env(db_session, org)
    provider = FakeProvider([_base_extraction(env)])
    run = await create_agent_run(
        db_session, visit=env["visit"], principal=env["principal"]
    )

    result = await execute_agent_run(db_session, run.id, provider)

    assert result is not None
    assert result.status == "completed"
    assert "tool_results" not in result.input_snapshot
    events = (
        await db_session.execute(
            select(AgentEvent)
            .where(AgentEvent.agent_run_id == run.id)
            .order_by(AgentEvent.event_seq)
        )
    ).scalars().all()
    assert [item.payload.get("node") for item in events[:5]] == [
        "load_visit_context",
        "extract_visit_fields",
        "resolve_customer",
        "resolve_opportunity",
        "build_diff",
    ]


async def test_tool_turn_helper_builds_calls() -> None:
    turn = tool_turn([("search_customers", {"query": "星海"})], content="ok")

    assert isinstance(turn, ToolTurn)
    assert isinstance(turn.tool_calls[0], ToolCall)
    assert turn.tool_calls[0].name == "search_customers"
    assert turn.to_dict()["tool_calls"][0]["arguments"] == {"query": "星海"}


def test_replay_provider_separates_tool_calls() -> None:
    from app.llm.replay import ReplayProvider

    provider = ReplayProvider(
        [
            {"raw_output": {"stage_code": "needs_confirmed"}},
            {"tool_calls": [{"name": "search_customers", "arguments": {"query": "x"}}]},
        ]
    )

    assert provider.supports_tool_calling is True
    assert len(provider._calls) == 1
    assert len(provider._tool_calls) == 1


@pytest.mark.parametrize(
    ("name", "required"),
    [
        ("search_customers", ["query"]),
        ("list_customer_opportunities", ["customer_id"]),
        ("list_customer_contacts", ["customer_id"]),
        ("list_customer_visits", ["customer_id"]),
    ],
)
def test_tool_specs_expose_required_arguments(
    name: str, required: list[str]
) -> None:
    spec = next(item for item in tool_specs() if item["function"]["name"] == name)
    assert spec["function"]["parameters"]["required"] == required


def test_uuid_helper_rejects_non_string() -> None:
    from app.agent.tools import ToolArgumentError, _uuid

    with pytest.raises(ToolArgumentError):
        _uuid(123, "customer_id")
    assert _uuid(str(uuid.uuid4()), "customer_id")


def test_tool_results_are_json_serialisable() -> None:
    import json

    turn = tool_turn([("search_customers", {"query": "星海"})])
    assert json.dumps(turn.to_dict(), ensure_ascii=False)
