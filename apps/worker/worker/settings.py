"""WorkerSettings for the three isolated ARQ queues.

Run one process per queue::

    arq worker.settings.ParseWorkerSettings
    arq worker.settings.AgentWorkerSettings
    arq worker.settings.NotifyWorkerSettings

Queue separation is deliberate: OCR is CPU heavy and must never block
notification delivery (see guide 4.4).
"""
from arq import cron
from arq.connections import RedisSettings

from app.core.config import settings
from worker.agent import run_agent
from worker.jobs import agent_ping, notify_ping, parse_ping
from worker.notify import cleanup_idempotency, deliver_outbox
from worker.parse import parse_attachment

REDIS = RedisSettings.from_dsn(settings.redis_url)

COMMON = {
    "redis_settings": REDIS,
    "job_timeout": 300,
    "keep_result": 3600,
    "max_tries": 3,
    "health_check_interval": 30,
}


class ParseWorkerSettings:
    functions = [parse_ping, parse_attachment]
    queue_name = settings.arq_parse_queue
    max_jobs = settings.parse_max_jobs
    redis_settings = REDIS
    job_timeout = 900
    keep_result = 3600
    max_tries = 2
    health_check_interval = 30


class AgentWorkerSettings:
    functions = [agent_ping, run_agent]
    queue_name = settings.arq_agent_queue
    max_jobs = settings.agent_max_jobs
    redis_settings = REDIS
    job_timeout = 600
    keep_result = 3600
    max_tries = 3
    health_check_interval = 30


class NotifyWorkerSettings:
    functions = [notify_ping, deliver_outbox, cleanup_idempotency]
    cron_jobs = [
        cron(deliver_outbox, minute=set(range(60)), run_at_startup=True),
        cron(cleanup_idempotency, hour=3, minute=0),
    ]
    queue_name = settings.arq_notify_queue
    max_jobs = settings.notify_max_jobs
    redis_settings = REDIS
    job_timeout = 120
    keep_result = 600
    max_tries = 5
    health_check_interval = 30
