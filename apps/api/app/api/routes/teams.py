"""Team and role admin endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.db.session import get_session
from app.models import Role, Team, User
from app.schemas.team import RoleOut, TeamCreate, TeamOut, TeamUpdate
from app.security.principal import Principal
from app.security.rbac import PermissionKey
from app.services.audit import write_audit

router = APIRouter(tags=["admin"])
team_manage = require_permission(PermissionKey.TEAM_MANAGE, csrf=True)
team_read = require_permission(PermissionKey.TEAM_MANAGE)
user_manage = require_permission(PermissionKey.USER_MANAGE)


async def _team_out(db: AsyncSession, team: Team) -> TeamOut:
    member_count = await db.scalar(
        select(func.count())
        .select_from(User)
        .where(User.team_id == team.id, User.status == "active")
    )
    return TeamOut(
        id=team.id,
        name=team.name,
        parent_team_id=team.parent_team_id,
        manager_user_id=team.manager_user_id,
        member_count=int(member_count or 0),
    )


@router.get("/teams", response_model=list[TeamOut])
async def list_teams(
    principal: Principal = Depends(team_read),
    db: AsyncSession = Depends(get_session),
) -> list[TeamOut]:
    teams = (
        await db.execute(select(Team).order_by(Team.name, Team.id))
    ).scalars().all()
    return [await _team_out(db, team) for team in teams]


@router.post("/teams", response_model=TeamOut, status_code=201)
async def create_team(
    payload: TeamCreate,
    principal: Principal = Depends(team_manage),
    db: AsyncSession = Depends(get_session),
) -> TeamOut:
    if payload.parent_team_id is not None:
        parent = await db.get(Team, payload.parent_team_id)
        if parent is None:
            raise HTTPException(status_code=422, detail="上级团队不存在")
    if payload.manager_user_id is not None:
        manager = await db.get(User, payload.manager_user_id)
        if manager is None:
            raise HTTPException(status_code=422, detail="团队负责人不存在")
    team = Team(
        name=payload.name.strip(),
        parent_team_id=payload.parent_team_id,
        manager_user_id=payload.manager_user_id,
    )
    db.add(team)
    await db.flush()
    await write_audit(
        db,
        actor_user_id=principal.user.id,
        action="team.create",
        entity_type="team",
        entity_id=team.id,
        after_snapshot={
            "name": team.name,
            "parent_team_id": (
                str(team.parent_team_id) if team.parent_team_id else None
            ),
        },
    )
    await db.commit()
    return await _team_out(db, team)


@router.patch("/teams/{team_id}", response_model=TeamOut)
async def update_team(
    team_id: uuid.UUID,
    payload: TeamUpdate,
    principal: Principal = Depends(team_manage),
    db: AsyncSession = Depends(get_session),
) -> TeamOut:
    team = await db.get(Team, team_id)
    if team is None:
        raise HTTPException(status_code=404, detail="团队不存在")
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=422, detail="没有需要更新的字段")
    if "parent_team_id" in updates and updates["parent_team_id"] == team.id:
        raise HTTPException(status_code=422, detail="团队不能以自己为上级")
    if updates.get("parent_team_id") is not None:
        parent = await db.get(Team, updates["parent_team_id"])
        if parent is None:
            raise HTTPException(status_code=422, detail="上级团队不存在")
    if updates.get("manager_user_id") is not None:
        manager = await db.get(User, updates["manager_user_id"])
        if manager is None:
            raise HTTPException(status_code=422, detail="团队负责人不存在")
    before = {
        "name": team.name,
        "parent_team_id": (
            str(team.parent_team_id) if team.parent_team_id else None
        ),
        "manager_user_id": (
            str(team.manager_user_id) if team.manager_user_id else None
        ),
    }
    for key, value in updates.items():
        if key == "name" and value is not None:
            value = value.strip()
        setattr(team, key, value)
    await write_audit(
        db,
        actor_user_id=principal.user.id,
        action="team.update",
        entity_type="team",
        entity_id=team.id,
        before_snapshot=before,
        after_snapshot={
            "name": team.name,
            "parent_team_id": (
                str(team.parent_team_id) if team.parent_team_id else None
            ),
            "manager_user_id": (
                str(team.manager_user_id) if team.manager_user_id else None
            ),
        },
    )
    await db.commit()
    return await _team_out(db, team)


@router.delete("/teams/{team_id}", status_code=204)
async def delete_team(
    team_id: uuid.UUID,
    principal: Principal = Depends(team_manage),
    db: AsyncSession = Depends(get_session),
) -> Response:
    team = await db.get(Team, team_id)
    if team is None:
        raise HTTPException(status_code=404, detail="团队不存在")
    member_count = await db.scalar(
        select(func.count()).select_from(User).where(User.team_id == team.id)
    )
    child_count = await db.scalar(
        select(func.count()).select_from(Team).where(Team.parent_team_id == team.id)
    )
    if int(member_count or 0) > 0 or int(child_count or 0) > 0:
        raise HTTPException(
            status_code=409, detail="团队仍有成员或下级团队，不能删除"
        )
    await write_audit(
        db,
        actor_user_id=principal.user.id,
        action="team.delete",
        entity_type="team",
        entity_id=team.id,
        before_snapshot={"name": team.name},
    )
    await db.delete(team)
    await db.commit()
    return Response(status_code=204)


@router.get("/roles", response_model=list[RoleOut])
async def list_roles(
    principal: Principal = Depends(user_manage),
    db: AsyncSession = Depends(get_session),
) -> list[RoleOut]:
    roles = (
        await db.execute(select(Role).order_by(Role.role_code))
    ).scalars().all()
    return [
        RoleOut(id=role.id, role_code=role.role_code, name=role.name)
        for role in roles
    ]
