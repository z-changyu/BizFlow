"""Permission catalog and the role-to-scope policy."""

from enum import StrEnum


class PermissionKey(StrEnum):
    CUSTOMER_READ = "customer:read"
    CUSTOMER_WRITE = "customer:write"
    CONTACT_READ = "contact:read"
    CONTACT_WRITE = "contact:write"
    VISIT_READ = "visit:read"
    VISIT_WRITE = "visit:write"
    OPPORTUNITY_READ = "opportunity:read"
    OPPORTUNITY_WRITE = "opportunity:write"
    TASK_READ = "task:read"
    TASK_WRITE = "task:write"
    TASK_ASSIGN = "task:assign"
    DASHBOARD_READ = "dashboard:read"
    METRIC_TARGET_WRITE = "metric_target:write"
    USER_MANAGE = "user:manage"
    TEAM_MANAGE = "team:manage"
    AUDIT_READ = "audit:read"


class ScopeType(StrEnum):
    OWN = "own"
    TEAM = "team"
    TEAM_AND_CHILDREN = "team_and_children"
    ALL = "all"


PERMISSION_DESCRIPTIONS: dict[PermissionKey, str] = {
    PermissionKey.CUSTOMER_READ: "查看客户",
    PermissionKey.CUSTOMER_WRITE: "维护客户",
    PermissionKey.CONTACT_READ: "查看联系人",
    PermissionKey.CONTACT_WRITE: "维护联系人",
    PermissionKey.VISIT_READ: "查看拜访",
    PermissionKey.VISIT_WRITE: "维护拜访",
    PermissionKey.OPPORTUNITY_READ: "查看商机",
    PermissionKey.OPPORTUNITY_WRITE: "维护商机",
    PermissionKey.TASK_READ: "查看任务",
    PermissionKey.TASK_WRITE: "更新任务",
    PermissionKey.TASK_ASSIGN: "分配任务",
    PermissionKey.DASHBOARD_READ: "查看看板",
    PermissionKey.METRIC_TARGET_WRITE: "维护指标目标",
    PermissionKey.USER_MANAGE: "管理用户",
    PermissionKey.TEAM_MANAGE: "管理团队",
    PermissionKey.AUDIT_READ: "查看审计日志",
}

BUSINESS_KEYS = (
    PermissionKey.CUSTOMER_READ,
    PermissionKey.CUSTOMER_WRITE,
    PermissionKey.CONTACT_READ,
    PermissionKey.CONTACT_WRITE,
    PermissionKey.VISIT_READ,
    PermissionKey.VISIT_WRITE,
    PermissionKey.OPPORTUNITY_READ,
    PermissionKey.OPPORTUNITY_WRITE,
    PermissionKey.TASK_READ,
    PermissionKey.TASK_WRITE,
)

ROLE_PERMISSIONS: dict[str, dict[PermissionKey, ScopeType]] = {
    "sales": {key: ScopeType.OWN for key in BUSINESS_KEYS},
    "sales_manager": {
        **{key: ScopeType.TEAM_AND_CHILDREN for key in BUSINESS_KEYS},
        PermissionKey.TASK_ASSIGN: ScopeType.TEAM_AND_CHILDREN,
        PermissionKey.METRIC_TARGET_WRITE: ScopeType.TEAM_AND_CHILDREN,
    },
    "hr_ops": {PermissionKey.DASHBOARD_READ: ScopeType.ALL},
    "admin": {key: ScopeType.ALL for key in PermissionKey},
}
