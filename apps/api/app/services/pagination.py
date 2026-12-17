"""Shared list pagination: total count header plus limit/offset slicing."""

from fastapi import Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Select

TOTAL_COUNT_HEADER = "X-Total-Count"


async def paginate(
    db: AsyncSession,
    stmt: Select,
    *,
    limit: int,
    offset: int,
    response: Response,
) -> list:
    """Run ``stmt`` with limit/offset and expose the unfiltered total.

    The total is counted from the same statement (ordering dropped) so filters
    can never drift between the page and the count. The response body stays a
    plain list; the total travels in ``X-Total-Count``.
    """
    total = await db.scalar(
        select(func.count()).select_from(stmt.order_by(None).subquery())
    )
    response.headers[TOTAL_COUNT_HEADER] = str(int(total or 0))
    return list((await db.execute(stmt.limit(limit).offset(offset))).scalars().all())
