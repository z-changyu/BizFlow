"""P0 acceptance helper: enqueue one job per queue and drain it with a burst worker.

Usage (inside WSL, after editable install)::

    python -m worker.smoke
"""
import asyncio
import json
import sys

from arq import create_pool
from arq.worker import Worker

from worker.settings import AgentWorkerSettings, NotifyWorkerSettings, ParseWorkerSettings

QUEUES = [
    ("parse", ParseWorkerSettings, "parse_ping"),
    ("agent", AgentWorkerSettings, "agent_ping"),
    ("notify", NotifyWorkerSettings, "notify_ping"),
]


async def run_queue(name: str, settings_cls, job_name: str) -> dict:
    pool = await create_pool(settings_cls.redis_settings)
    try:
        job = await pool.enqueue_job(
            job_name, {"source": "smoke"}, _queue_name=settings_cls.queue_name
        )
        if job is None:
            raise RuntimeError(f"enqueue failed on queue {name}")

        worker = Worker(
            functions=settings_cls.functions,
            redis_settings=settings_cls.redis_settings,
            queue_name=settings_cls.queue_name,
            burst=True,
            poll_delay=0.1,
            max_jobs=1,
        )
        await worker.async_run()

        result = await job.result(timeout=10)
        if result is None:
            raise RuntimeError(f"job produced no result on queue {name}")
        return result
    finally:
        await pool.aclose()


async def main() -> int:
    failures = 0
    for name, settings_cls, job_name in QUEUES:
        try:
            result = await run_queue(name, settings_cls, job_name)
            print(f"[OK]   queue={name} result={json.dumps(result, ensure_ascii=False)}")
        except Exception as exc:  # noqa: BLE001
            failures += 1
            print(f"[FAIL] queue={name} error={exc}")

    print(f"\n{'ALL QUEUES OK' if failures == 0 else f'{failures} QUEUE(S) FAILED'}")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
