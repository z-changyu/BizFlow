"""Whitelist aggregate dashboard contracts."""

from pydantic import BaseModel


class DashboardOverview(BaseModel):
    customer_count: int
    visit_count: int
    opportunity_count: int
    open_task_count: int
    overdue_task_count: int
