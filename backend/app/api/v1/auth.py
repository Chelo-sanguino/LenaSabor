import logging
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_current_auth
from app.core.db import get_db
from app.core.exceptions import InactiveUserError, InvalidCredentialsError, InvalidTokenError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    verify_password,
)
from app.models.auth import Branch, User, UserBranch
from app.schemas.auth import LoginRequest, RefreshRequest, TokenResponse, UserMeResponse

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger(__name__)


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TokenResponse:
    """Autentica al usuario y emite JWT de acceso y refresco con branch_id y role."""
    user = (await db.execute(select(User).where(User.email == payload.email))).scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise InvalidCredentialsError()

    if not user.active:
        raise InactiveUserError()

    ub_query = (
        select(UserBranch, Branch)
        .join(Branch, Branch.id == UserBranch.branch_id)
        .where(
            UserBranch.user_id == user.id,
            UserBranch.active.is_(True),
            Branch.active.is_(True),
        )
        .order_by(UserBranch.id.asc())
    )
    if payload.branch_id is not None:
        ub_query = ub_query.where(UserBranch.branch_id == payload.branch_id)

    row = (await db.execute(ub_query)).first()
    if row is None:
        raise InvalidCredentialsError("Usuario sin sucursal activa asignada")

    user_branch, branch = row
    logger.info(
        "Login exitoso",
        extra={"user_id": user.id, "branch_id": branch.id},
    )
    return TokenResponse(
        access_token=create_access_token(user.id, branch.id, user_branch.role),
        refresh_token=create_refresh_token(user.id, branch.id, user_branch.role),
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    payload: RefreshRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TokenResponse:
    """Renueva el par de tokens usando un refresh token válido."""
    token_data = decode_token(payload.refresh_token, expected_type="refresh")

    stmt = (
        select(User, UserBranch, Branch)
        .join(UserBranch, UserBranch.user_id == User.id)
        .join(Branch, Branch.id == UserBranch.branch_id)
        .where(
            User.id == token_data.user_id,
            UserBranch.branch_id == token_data.branch_id,
        )
    )
    row = (await db.execute(stmt)).first()
    if row is None:
        raise InvalidTokenError()

    user, user_branch, branch = row
    if not user.active or not user_branch.active or not branch.active:
        raise InactiveUserError()

    return TokenResponse(
        access_token=create_access_token(user.id, branch.id, user_branch.role),
        refresh_token=create_refresh_token(user.id, branch.id, user_branch.role),
    )


@router.get("/me", response_model=UserMeResponse)
async def me(auth: Annotated[AuthContext, Depends(get_current_auth)]) -> UserMeResponse:
    """Devuelve el perfil del usuario autenticado y su sucursal activa."""
    return UserMeResponse(
        id=auth.user.id,
        email=auth.user.email,
        full_name=auth.user.full_name,
        branch_id=auth.branch_id,
        branch_name=auth.branch.name,
        role=auth.role,
    )
