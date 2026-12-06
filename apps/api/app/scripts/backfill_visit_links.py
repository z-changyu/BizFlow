"""Backfill visit.opportunity_id only when a customer has exactly one opportunity."""

import argparse
import asyncio
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import SessionLocal
from app.models import Opportunity, Visit


@dataclass
class BackfillResult:
    scanned: int = 0
    linked: int = 0
    skipped: int = 0
    applied: bool = False


async def backfill_visit_links(
    db: AsyncSession, *, apply: bool = False
) -> BackfillResult:
    result = BackfillResult(applied=apply)
    visits = list(
        (
            await db.execute(
                select(Visit).where(
                    Visit.opportunity_id.is_(None),
                    Visit.deleted_at.is_(None),
                )
            )
        ).scalars()
    )
    result.scanned = len(visits)
    for visit in visits:
        opportunities = list(
            (
                await db.execute(
                    select(Opportunity).where(
                        Opportunity.customer_id == visit.customer_id,
                        Opportunity.deleted_at.is_(None),
                    )
                )
            ).scalars()
        )
        if len(opportunities) != 1:
            result.skipped += 1
            continue
        result.linked += 1
        if apply:
            visit.opportunity_id = opportunities[0].id
    if apply and result.linked:
        await db.commit()
    return result


async def _main(apply: bool) -> int:
    async with SessionLocal() as db:
        result = await backfill_visit_links(db, apply=apply)
        print(
            f"scanned={result.scanned} linked={result.linked} "
            f"skipped={result.skipped} applied={result.applied}"
        )
        if not apply:
            print("dry-run；确认后加 --apply 执行")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(_main(args.apply)))
