"""Export human review feedback as JSONL for evaluation or prompt iteration."""

import argparse
import asyncio
import json
from pathlib import Path

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import AgentRun, AuditLog

FEEDBACK_ACTIONS = (
    "agent_review.approve_with_edits",
    "agent_review.reject",
    "agent_review.defer",
)


async def export_feedback(output: Path | None = None) -> int:
    async with SessionLocal() as db:
        rows = (
            await db.execute(
                select(AuditLog, AgentRun)
                .join(AgentRun, AgentRun.id == AuditLog.entity_id)
                .where(AuditLog.action.in_(FEEDBACK_ACTIONS))
                .order_by(AuditLog.created_at.asc())
            )
        ).all()
        lines = []
        for audit, run in rows:
            lines.append(
                {
                    "run_id": str(run.id),
                    "visit_id": str(run.visit_id),
                    "action": audit.action,
                    "review_status": run.review_status,
                    "provider": run.provider,
                    "model": run.model,
                    "prompt_version": run.prompt_version,
                    "schema_version": run.schema_version,
                    "workflow_version": run.workflow_version,
                    "submitted_changes": (
                        audit.after_snapshot or {}
                    ).get("submitted_changes"),
                    "comment": (audit.after_snapshot or {}).get("comment"),
                    "created_at": audit.created_at.isoformat(),
                }
            )
    text = "\n".join(json.dumps(item, ensure_ascii=False) for item in lines)
    if output is not None:
        output.write_text(text + ("\n" if text else ""), encoding="utf-8")
        print(f"wrote {len(lines)} feedback rows to {output}")
    else:
        print(text)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    return asyncio.run(export_feedback(args.output))


if __name__ == "__main__":
    raise SystemExit(main())
