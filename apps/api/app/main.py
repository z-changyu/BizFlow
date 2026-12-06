import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import (
    agent_runs,
    attachments,
    audit,
    auth,
    contacts,
    customers,
    dashboard,
    health,
    notifications,
    opportunities,
    outbox,
    tasks,
    teams,
    users,
    visits,
)
from app.core.config import settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware, SecurityHeadersMiddleware
from app.db.session import engine

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging(settings.log_level)
    logger.info("application starting", extra={"status_code": None})
    yield
    await engine.dispose()
    logger.info("application stopped")


def create_app() -> FastAPI:
    configure_logging(settings.log_level)
    app = FastAPI(title="BizFlow AI API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestContextMiddleware)
    app.include_router(agent_runs.router, prefix="/api")
    app.include_router(attachments.router, prefix="/api")
    app.include_router(audit.router, prefix="/api")
    app.include_router(auth.router, prefix="/api")
    app.include_router(contacts.router, prefix="/api")
    app.include_router(customers.router, prefix="/api")
    app.include_router(dashboard.router, prefix="/api")
    app.include_router(health.router, prefix="/api")
    app.include_router(notifications.router, prefix="/api")
    app.include_router(opportunities.router, prefix="/api")
    app.include_router(outbox.router, prefix="/api")
    app.include_router(tasks.router, prefix="/api")
    app.include_router(teams.router, prefix="/api")
    app.include_router(users.router, prefix="/api")
    app.include_router(visits.router, prefix="/api")
    register_exception_handlers(app)
    return app


app = create_app()
