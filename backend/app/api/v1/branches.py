from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_current_auth, get_tenant_db, require_roles
from app.core.exceptions import BranchAccessDeniedError
from app.models.auth import Branch, UserBranch, UserRole
from app.schemas.auth import BranchCreateRequest, BranchSummary, UserBranchSummary

router = APIRouter(prefix="/branches", tags=["branches"])


@router.get("", response_model=list[BranchSummary])
async def list_branches(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
    branch_id: int | None = Query(default=None),
) -> list[Branch]:
    """Lista sucursales: owner ve todas; manager/cashier solo la suya."""
    if auth.role != UserRole.OWNER and branch_id is not None and branch_id != auth.branch_id:
        raise BranchAccessDeniedError()

    stmt = select(Branch).where(Branch.active.is_(True)).order_by(Branch.id.asc())
    if auth.role != UserRole.OWNER:
        stmt = stmt.where(Branch.id == auth.branch_id)
    elif branch_id is not None:
        stmt = stmt.where(Branch.id == branch_id)

    return list((await db.execute(stmt)).scalars().all())


@router.post("", response_model=BranchSummary, status_code=status.HTTP_201_CREATED)
async def create_branch(
    payload: BranchCreateRequest,
    _: Annotated[AuthContext, Depends(require_roles(UserRole.OWNER))],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> Branch:
    """Crea una nueva sucursal (solo owner)."""
    branch = Branch(
        name=payload.name,
        code=payload.code,
        timezone=payload.timezone,
    )
    db.add(branch)
    await db.commit()
    await db.refresh(branch)
    return branch


@router.get("/staff", response_model=list[UserBranchSummary])
async def list_branch_staff(
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> list[UserBranch]:
    """Lista asignaciones de usuarios filtradas automáticamente por RLS."""
    stmt = select(UserBranch).order_by(UserBranch.id.asc())
    return list((await db.execute(stmt)).scalars().all())
