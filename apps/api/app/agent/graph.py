"""LangGraph workflow: extract, validate and persist a suggestion.

The graph ends after ``persist_suggestion``. It never writes opportunities,
history, provenance or tasks; P4 Review owns those writes.
"""

import uuid
from decimal import Decimal
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.context import load_context, load_principal
from app.agent.diff import build_diff
from app.agent.matching import normalize_entity_name
from app.agent.prompts import build_messages, build_tool_messages
from app.agent.schemas import DiffResult, ExtractionResult
from app.agent.tools import execute_tool, tool_specs
from app.agent.versions import PROMPT_VERSION, SCHEMA_VERSION, WORKFLOW_VERSION
from app.core.config import settings
from app.llm.base import LLMOutputError, LLMProvider, ToolTurn
from app.models import (
    AgentEvent,
    AgentRun,
    Customer,
    ExtractionEvidence,
    Opportunity,
)
from app.security.scope import build_scope_filter


class AgentState(TypedDict, total=False):
    run_id: str
    event_seq: int
    principal: Any
    context: dict[str, Any]
    extraction: dict[str, Any]
    customer_candidates: list[dict[str, Any]]
    opportunity_candidates: list[dict[str, Any]]
    target_opportunity_id: str | None
    diff: dict[str, Any]
    tool_results: list[dict[str, Any]]


async def _emit(
    db: AsyncSession,
    run: AgentRun,
    state: AgentState,
    event_type: str,
    payload: dict[str, Any],
) -> int:
    seq = int(state.get("event_seq", 0)) + 1
    db.add(
        AgentEvent(
            agent_run_id=run.id,
            event_seq=seq,
            event_type=event_type,
            payload=payload,
        )
    )
    await db.commit()
    return seq


def _opportunity_candidate(opportunity: Opportunity) -> dict[str, Any]:
    return {
        "id": str(opportunity.id),
        "name": opportunity.name,
        "stage_code": opportunity.stage_code,
        "status": opportunity.status,
        "version": opportunity.version,
    }


def _name_score(normalized_query: str, candidate_name: str) -> float:
    """Rank a candidate name against the normalised query.

    1.0 exact match, 0.8 containment, 0.0 no relation. An empty query never
    matches so a missing extraction cannot widen the candidate list.
    """
    candidate = normalize_entity_name(candidate_name)
    if not normalized_query or not candidate:
        return 0.0
    if candidate == normalized_query:
        return 1.0
    if normalized_query in candidate or candidate in normalized_query:
        return 0.8
    return 0.0


def build_graph(db: AsyncSession, provider: LLMProvider, run: AgentRun):
    tool_calling_enabled = bool(
        settings.llm_supports_tool_calling
        and getattr(provider, "supports_tool_calling", False)
    )

    async def plan_tool_calls_node(state: AgentState) -> dict[str, Any]:
        principal = state["principal"]
        context = state["context"]
        tool_results: list[dict[str, Any]] = []
        seq = int(state.get("event_seq", 0))
        specs = tool_specs()

        for _ in range(max(0, settings.agent_max_tool_rounds)):
            messages = build_tool_messages(context, tool_results)
            try:
                turn: ToolTurn = await provider.generate_with_tools(
                    messages, specs, model=run.model
                )
            except Exception as exc:  # noqa: BLE001 - 工具轮失败不阻断主流程
                seq = await _emit(
                    db,
                    run,
                    state,
                    "agent.tool.failed",
                    {"node": "plan_tool_calls", "error": str(exc)[:500]},
                )
                state["event_seq"] = seq
                break

            if not turn.tool_calls:
                break

            for call in turn.tool_calls[: settings.agent_max_tool_calls_per_round]:
                result = await execute_tool(
                    db, principal, call.name, call.arguments
                )
                tool_results.append(
                    {
                        "tool": call.name,
                        "arguments": call.arguments,
                        "result": result,
                    }
                )
                seq = await _emit(
                    db,
                    run,
                    state,
                    "agent.tool.called",
                    {
                        "node": "plan_tool_calls",
                        "tool": call.name,
                        "arguments": call.arguments,
                        "ok": "error" not in result,
                    },
                )
                state["event_seq"] = seq

        # Build a new snapshot instead of mutating the dict already bound to
        # run.input_snapshot, otherwise SQLAlchemy sees no net change.
        enriched = {**context, "tool_results": tool_results}
        run.input_snapshot = enriched
        seq = await _emit(
            db,
            run,
            state,
            "agent.node.completed",
            {"node": "plan_tool_calls", "tool_calls": len(tool_results)},
        )
        return {
            "context": enriched,
            "tool_results": tool_results,
            "event_seq": seq,
        }

    async def load_context_node(state: AgentState) -> dict[str, Any]:
        principal = await load_principal(db, run)
        context = await load_context(db, run, principal)
        run.input_snapshot = context
        seq = await _emit(
            db,
            run,
            state,
            "agent.node.completed",
            {"node": "load_visit_context", "message": "已加载拜访上下文"},
        )
        return {"principal": principal, "context": context, "event_seq": seq}

    async def extract_fields_node(state: AgentState) -> dict[str, Any]:
        context = state["context"]
        schema = ExtractionResult.model_json_schema()
        messages = build_messages(context, schema)
        raw = await provider.generate_structured(messages, schema, model=run.model)

        extraction: ExtractionResult | None = None
        for attempt in range(settings.llm_max_retries + 1):
            try:
                extraction = ExtractionResult.model_validate(raw)
                break
            except ValidationError as exc:
                if attempt >= settings.llm_max_retries:
                    raise LLMOutputError(f"模型输出校验失败：{exc}") from exc
                repair = messages + [
                    {
                        "role": "user",
                        "content": (
                            f"上次输出未通过校验：{str(exc)[:2000]}。"
                            "请修正后只返回 JSON 对象。"
                        ),
                    }
                ]
                raw = await provider.generate_structured(
                    repair, schema, model=run.model
                )

        if extraction is None:
            raise LLMOutputError("模型没有返回可用结果")

        run.output_snapshot = extraction.model_dump(mode="json")
        seq = await _emit(
            db,
            run,
            state,
            "agent.node.completed",
            {"node": "extract_visit_fields", "message": "已完成字段提取"},
        )
        return {"extraction": run.output_snapshot, "event_seq": seq}

    async def resolve_customer_node(state: AgentState) -> dict[str, Any]:
        principal = state["principal"]
        extraction = ExtractionResult.model_validate(state["extraction"])
        candidates: list[dict[str, Any]] = []
        if extraction.customer_name:
            normalized = normalize_entity_name(extraction.customer_name)
            # Fetch a wider pool by raw substring, then rank by normalised
            # similarity so suffixed or bracketed variants are not missed.
            stmt = (
                select(Customer)
                .where(
                    Customer.deleted_at.is_(None),
                )
                .order_by(Customer.name)
                .limit(200)
            )
            predicate = build_scope_filter(
                owner_column=Customer.owner_user_id,
                team_column=Customer.team_id,
                principal=principal,
            )
            if predicate is not None:
                stmt = stmt.where(predicate)
            rows = (await db.execute(stmt)).scalars().all()
            scored = [
                (item, _name_score(normalized, item.name))
                for item in rows
            ]
            matched = [
                (item, score)
                for item, score in scored
                if score > 0
            ]
            matched.sort(key=lambda pair: (-pair[1], pair[0].name))
            candidates = [
                {
                    "id": str(item.id),
                    "name": item.name,
                    "industry": item.industry,
                    "match_score": score,
                }
                for item, score in matched[:5]
            ]
        seq = await _emit(
            db,
            run,
            state,
            "agent.node.completed",
            {"node": "resolve_customer", "candidates": len(candidates)},
        )
        return {"customer_candidates": candidates, "event_seq": seq}

    async def resolve_opportunity_node(state: AgentState) -> dict[str, Any]:
        principal = state["principal"]
        context = state["context"]
        extraction = ExtractionResult.model_validate(state["extraction"])
        customer_id = uuid.UUID(context["customer"]["id"])
        stmt = (
            select(Opportunity)
            .where(
                Opportunity.customer_id == customer_id,
                Opportunity.deleted_at.is_(None),
            )
            .order_by(Opportunity.created_at.desc())
            .limit(20)
        )
        predicate = build_scope_filter(
            owner_column=Opportunity.owner_user_id,
            team_column=Opportunity.team_id,
            principal=principal,
        )
        if predicate is not None:
            stmt = stmt.where(predicate)
        rows = list((await db.execute(stmt)).scalars().all())

        target: Opportunity | None = None
        if extraction.opportunity_name:
            normalized_opp = normalize_entity_name(extraction.opportunity_name)
            scored = [
                (item, _name_score(normalized_opp, item.name)) for item in rows
            ]
            best = [item for item, score in scored if score >= 1.0]
            if len(best) == 1:
                target = best[0]
            elif not best:
                partial = [item for item, score in scored if score > 0]
                if len(partial) == 1:
                    target = partial[0]
        if target is None and len(rows) == 1:
            target = rows[0]
        if target is None:
            open_rows = [item for item in rows if item.status == "open"]
            if len(open_rows) == 1:
                target = open_rows[0]

        candidates = [_opportunity_candidate(item) for item in rows]
        seq = await _emit(
            db,
            run,
            state,
            "agent.node.completed",
            {
                "node": "resolve_opportunity",
                "candidates": len(candidates),
                "target": str(target.id) if target else None,
            },
        )
        return {
            "opportunity_candidates": candidates,
            "target_opportunity_id": str(target.id) if target else None,
            "event_seq": seq,
        }

    async def validate_fields_node(state: AgentState) -> dict[str, Any]:
        extraction = ExtractionResult.model_validate(state["extraction"])
        target = None
        target_id = state.get("target_opportunity_id")
        if target_id:
            target = (
                await db.execute(
                    select(Opportunity).where(
                        Opportunity.id == uuid.UUID(target_id),
                        Opportunity.deleted_at.is_(None),
                    )
                )
            ).scalar_one_or_none()
        diff = build_diff(
            extraction=extraction,
            context=state["context"],
            target_opportunity=target,
            customer_candidates=state.get("customer_candidates", []),
            opportunity_candidates=state.get("opportunity_candidates", []),
            confidence_policy_version=settings.confidence_policy_version,
        )
        run.diff_snapshot = diff.model_dump(mode="json")
        seq = await _emit(
            db,
            run,
            state,
            "agent.node.completed",
            {"node": "build_diff", "fields": len(diff.fields)},
        )
        return {"diff": run.diff_snapshot, "event_seq": seq}

    async def persist_suggestion_node(state: AgentState) -> dict[str, Any]:
        diff = DiffResult.model_validate(state["diff"])
        context = state["context"]

        attachment_ids = {item["id"] for item in context.get("attachments", [])}
        page_map = {
            (page["attachment_id"], page["page_no"]): page["id"]
            for page in context.get("pages", [])
        }
        paragraph_map = {
            (block["attachment_id"], block["paragraph_index"]): block["id"]
            for block in context.get("blocks", [])
            if block["block_type"] == "paragraph"
        }
        cell_map = {
            (
                block["attachment_id"],
                block["table_index"],
                block["row_index"],
                block["column_index"],
            ): block["id"]
            for block in context.get("blocks", [])
            if block["block_type"] == "table_cell"
        }

        def add_evidence(
            field_name: str,
            evidence,
            source_text: str | None,
            confidence: float,
        ) -> None:
            if (
                evidence is None
                or evidence.attachment_id is None
                or evidence.locator_type is None
            ):
                return
            attachment_id = str(evidence.attachment_id)
            if attachment_id not in attachment_ids:
                return
            locator = evidence.locator or {}
            page_id = None
            block_id = None
            if evidence.locator_type == "page":
                page_id = page_map.get((attachment_id, locator.get("page_no")))
            elif evidence.locator_type == "paragraph":
                block_id = paragraph_map.get(
                    (attachment_id, locator.get("paragraph_index"))
                )
            elif evidence.locator_type == "table_cell":
                block_id = cell_map.get(
                    (
                        attachment_id,
                        locator.get("table_index"),
                        locator.get("row_index"),
                        locator.get("column_index"),
                    )
                )
            elif evidence.locator_type == "char_range":
                page_id = page_map.get((attachment_id, 1))
            if page_id is None and block_id is None:
                return

            db.add(
                ExtractionEvidence(
                    agent_run_id=run.id,
                    field_name=field_name[:80],
                    source_attachment_id=evidence.attachment_id,
                    attachment_page_id=uuid.UUID(page_id) if page_id else None,
                    attachment_block_id=uuid.UUID(block_id) if block_id else None,
                    source_text=evidence.source_text or source_text,
                    locator_type=evidence.locator_type,
                    locator_json=locator,
                    confidence_score=Decimal(str(confidence)),
                )
            )

        for field in diff.fields:
            add_evidence(
                f"{field.field_group}.{field.field}",
                field.evidence,
                field.source_text,
                field.confidence,
            )
        for index, task in enumerate(diff.tasks):
            add_evidence(f"task.{index}", task.evidence, None, 0.8)

        run.status = "completed"
        run.review_status = "pending"
        run.prompt_version = PROMPT_VERSION
        run.schema_version = SCHEMA_VERSION
        run.workflow_version = WORKFLOW_VERSION
        run.confidence_policy_version = settings.confidence_policy_version
        seq = await _emit(
            db,
            run,
            state,
            "agent.run.completed",
            {"status": "completed", "fields": len(diff.fields)},
        )
        return {"event_seq": seq}

    graph = StateGraph(AgentState)
    graph.add_node("load_visit_context", load_context_node)
    if tool_calling_enabled:
        graph.add_node("plan_tool_calls", plan_tool_calls_node)
    graph.add_node("extract_visit_fields", extract_fields_node)
    graph.add_node("resolve_customer", resolve_customer_node)
    graph.add_node("resolve_opportunity", resolve_opportunity_node)
    graph.add_node("validate_fields", validate_fields_node)
    graph.add_node("persist_suggestion", persist_suggestion_node)

    graph.add_edge(START, "load_visit_context")
    if tool_calling_enabled:
        graph.add_edge("load_visit_context", "plan_tool_calls")
        graph.add_edge("plan_tool_calls", "extract_visit_fields")
    else:
        graph.add_edge("load_visit_context", "extract_visit_fields")
    graph.add_edge("extract_visit_fields", "resolve_customer")
    graph.add_edge("resolve_customer", "resolve_opportunity")
    graph.add_edge("resolve_opportunity", "validate_fields")
    graph.add_edge("validate_fields", "persist_suggestion")
    graph.add_edge("persist_suggestion", END)
    return graph.compile()
