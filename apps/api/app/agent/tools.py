"""Server-registered read-only tools the model may call during an AgentRun.

Design rules (implementation guide V1.3 §7.4 / §7.5):

* Only tools registered here can be called; the model never supplies SQL,
  connection strings or table names.
* Every tool is read-only (``select`` only) and filtered by the run
  principal's owner/team scope, so a tool call can never widen access.
* Arguments are validated; unknown tools and invalid arguments return an
  error payload instead of raising, so the workflow can keep going.
* Results are plain JSON-serialisable dicts with a bounded row count.
"""

import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.errors import DomainError
from app.models import Contact, Customer, Opportunity, Visit
from app.security.principal import Principal
from app.security.scope import build_scope_filter

MAX_TOOL_ROWS = 20
MAX_QUERY_LENGTH = 120


class ToolArgumentError(Exception):
    """Raised when tool arguments are missing or malformed."""


def _limit(raw: Any, default: int = 5) -> int:
    if raw is None:
        return default
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise ToolArgumentError("limit 必须是整数")
    if raw < 1:
        raise ToolArgumentError("limit 必须大于 0")
    return min(raw, MAX_TOOL_ROWS)


def _query(raw: Any) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise ToolArgumentError("query 必须是非空字符串")
    value = raw.strip()
    if len(value) > MAX_QUERY_LENGTH:
        raise ToolArgumentError(f"query 长度不能超过 {MAX_QUERY_LENGTH}")
    return value


def _uuid(raw: Any, field: str) -> uuid.UUID:
    if not isinstance(raw, str):
        raise ToolArgumentError(f"{field} 必须是 UUID 字符串")
    try:
        return uuid.UUID(raw)
    except ValueError as exc:
        raise ToolArgumentError(f"{field} 不是合法 UUID") from exc


def _scoped(stmt, *, owner_column, team_column, principal: Principal):
    predicate = build_scope_filter(
        owner_column=owner_column, team_column=team_column, principal=principal
    )
    return stmt.where(predicate) if predicate is not None else stmt


async def _search_customers(
    db: AsyncSession, principal: Principal, args: dict[str, Any]
) -> dict[str, Any]:
    query = _query(args.get("query"))
    limit = _limit(args.get("limit"))
    stmt = (
        select(Customer)
        .where(
            Customer.name.ilike(f"%{query}%"),
            Customer.deleted_at.is_(None),
        )
        .order_by(Customer.name)
        .limit(limit)
    )
    stmt = _scoped(
        stmt,
        owner_column=Customer.owner_user_id,
        team_column=Customer.team_id,
        principal=principal,
    )
    rows = (await db.execute(stmt)).scalars().all()
    return {
        "customers": [
            {
                "id": str(item.id),
                "name": item.name,
                "industry": item.industry,
                "region": item.region,
            }
            for item in rows
        ]
    }


async def _list_customer_opportunities(
    db: AsyncSession, principal: Principal, args: dict[str, Any]
) -> dict[str, Any]:
    customer_id = _uuid(args.get("customer_id"), "customer_id")
    limit = _limit(args.get("limit"), default=MAX_TOOL_ROWS)
    stmt = (
        select(Opportunity)
        .where(
            Opportunity.customer_id == customer_id,
            Opportunity.deleted_at.is_(None),
        )
        .order_by(Opportunity.created_at.desc())
        .limit(limit)
    )
    stmt = _scoped(
        stmt,
        owner_column=Opportunity.owner_user_id,
        team_column=Opportunity.team_id,
        principal=principal,
    )
    rows = (await db.execute(stmt)).scalars().all()
    return {
        "opportunities": [
            {
                "id": str(item.id),
                "name": item.name,
                "stage_code": item.stage_code,
                "status": item.status,
                "amount_mode": item.amount_mode,
                "amount_currency": item.amount_currency,
                "expected_close_precision": item.expected_close_precision,
                "version": item.version,
            }
            for item in rows
        ]
    }


async def _list_customer_contacts(
    db: AsyncSession, principal: Principal, args: dict[str, Any]
) -> dict[str, Any]:
    customer_id = _uuid(args.get("customer_id"), "customer_id")
    limit = _limit(args.get("limit"), default=MAX_TOOL_ROWS)
    stmt = (
        select(Contact)
        .join(Customer, Customer.id == Contact.customer_id)
        .where(
            Contact.customer_id == customer_id,
            Contact.deleted_at.is_(None),
            Customer.deleted_at.is_(None),
        )
        .order_by(Contact.created_at)
        .limit(limit)
    )
    stmt = _scoped(
        stmt,
        owner_column=Customer.owner_user_id,
        team_column=Customer.team_id,
        principal=principal,
    )
    rows = (await db.execute(stmt)).scalars().all()
    return {
        "contacts": [
            {
                "id": str(item.id),
                "name": item.name,
                "title": item.title,
                "decision_role": item.decision_role,
            }
            for item in rows
        ]
    }


async def _list_customer_visits(
    db: AsyncSession, principal: Principal, args: dict[str, Any]
) -> dict[str, Any]:
    customer_id = _uuid(args.get("customer_id"), "customer_id")
    limit = _limit(args.get("limit"), default=5)
    stmt = (
        select(Visit)
        .where(
            Visit.customer_id == customer_id,
            Visit.deleted_at.is_(None),
        )
        .order_by(Visit.visit_at.desc())
        .limit(limit)
    )
    stmt = _scoped(
        stmt,
        owner_column=Visit.owner_user_id,
        team_column=Visit.team_id,
        principal=principal,
    )
    rows = (await db.execute(stmt)).scalars().all()
    return {
        "visits": [
            {
                "id": str(item.id),
                "visit_at": item.visit_at.isoformat(),
                "status": item.status,
                "purpose": item.purpose,
                "method": item.method,
            }
            for item in rows
        ]
    }


ToolHandler = Callable[[AsyncSession, Principal, dict[str, Any]], Awaitable[dict]]

TOOL_REGISTRY: dict[str, dict[str, Any]] = {
    "search_customers": {
        "description": "按名称模糊查询当前用户可见的客户，用于消解客户名称歧义。",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "客户名称关键词"},
                "limit": {"type": "integer", "description": "返回条数，1-20"},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
        "handler": _search_customers,
    },
    "list_customer_opportunities": {
        "description": "查询指定客户下当前用户可见的商机列表。",
        "parameters": {
            "type": "object",
            "properties": {
                "customer_id": {"type": "string", "description": "客户 UUID"},
                "limit": {"type": "integer", "description": "返回条数，1-20"},
            },
            "required": ["customer_id"],
            "additionalProperties": False,
        },
        "handler": _list_customer_opportunities,
    },
    "list_customer_contacts": {
        "description": "查询指定客户下当前用户可见的联系人列表。",
        "parameters": {
            "type": "object",
            "properties": {
                "customer_id": {"type": "string", "description": "客户 UUID"},
                "limit": {"type": "integer", "description": "返回条数，1-20"},
            },
            "required": ["customer_id"],
            "additionalProperties": False,
        },
        "handler": _list_customer_contacts,
    },
    "list_customer_visits": {
        "description": "查询指定客户最近的拜访记录，用于判断本次拜访与历史的关系。",
        "parameters": {
            "type": "object",
            "properties": {
                "customer_id": {"type": "string", "description": "客户 UUID"},
                "limit": {"type": "integer", "description": "返回条数，1-20"},
            },
            "required": ["customer_id"],
            "additionalProperties": False,
        },
        "handler": _list_customer_visits,
    },
}


def tool_specs() -> list[dict[str, Any]]:
    """Return OpenAI-style function specs for the registered tools."""
    return [
        {
            "type": "function",
            "function": {
                "name": name,
                "description": spec["description"],
                "parameters": spec["parameters"],
            },
        }
        for name, spec in TOOL_REGISTRY.items()
    ]


async def execute_tool(
    db: AsyncSession, principal: Principal, name: str, arguments: dict[str, Any]
) -> dict[str, Any]:
    """Run one registered read-only tool; never raises for bad input."""
    spec = TOOL_REGISTRY.get(name)
    if spec is None:
        return {"error": f"未注册的工具：{name}"}
    if not isinstance(arguments, dict):
        return {"error": "工具参数必须是 JSON 对象"}
    try:
        return await spec["handler"](db, principal, arguments)
    except ToolArgumentError as exc:
        return {"error": str(exc)}
    except DomainError as exc:
        return {"error": str(exc)}
