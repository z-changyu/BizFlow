"""SQLAlchemy scope predicates for owner/team data isolation."""

import uuid

from sqlalchemy import or_, select
from sqlalchemy.sql.elements import ColumnElement

from app.models import Team
from app.security.principal import Principal
from app.security.rbac import ScopeType


def team_subtree_ids(team_id: uuid.UUID):
    base = select(Team.id).where(Team.id == team_id).cte("team_subtree", recursive=True)
    children = select(Team.id).join(base, Team.parent_team_id == base.c.id)
    subtree = base.union_all(children)
    return select(subtree.c.id)


def build_scope_filter(
    *, owner_column, team_column, principal: Principal
) -> ColumnElement[bool] | None:
    scope = ScopeType(principal.scope_type)
    user_id = principal.user.id
    team_id = principal.user.team_id

    if scope is ScopeType.ALL:
        return None

    own = owner_column == user_id
    if scope is ScopeType.OWN:
        return own
    if team_id is None:
        return own
    if scope is ScopeType.TEAM:
        return or_(team_column == team_id, own)
    return or_(team_column.in_(team_subtree_ids(team_id)), own)
