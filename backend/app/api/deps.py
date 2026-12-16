from collections.abc import AsyncGenerator, Callable, Coroutine
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.exceptions import ForbiddenError, InactiveUserError, InvalidTokenError
from app.core.security import decode_token
from app.models.auth import Branch, User, UserBranch, UserRole

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthContext:
    """Contexto autenticado extraído del JWT y validado en DB."""

    user: User
    branch: Branch
    branch_id: int
    role: UserRole


async def get_current_auth(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AuthContext:
    """Valida el JWT de acceso y carga usuario, sucursal y rol."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise InvalidTokenError()

    payload = decode_token(credentials.credentials, expected_type="access")

    stmt = (
        select(User, UserBranch, Branch)
        .join(UserBranch, UserBranch.user_id == User.id)
        .join(Branch, Branch.id == UserBranch.branch_id)
        .where(
            User.id == payload.user_id,
            UserBranch.branch_id == payload.branch_id,
        )
    )
    row = (await db.execute(stmt)).first()
    if row is None:
        raise InvalidTokenError()

    user, user_branch, branch = row
    if not user.active or not user_branch.active or not branch.active:
        raise InactiveUserError()

    return AuthContext(
        user=user,
        branch=branch,
        branch_id=branch.id,
        role=UserRole(user_branch.role),
    )


async def get_tenant_db(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AsyncGenerator[AsyncSession, None]:
    """Sesión de DB con rol pos_app y variables RLS aplicadas para la sucursal del JWT."""
    await db.execute(text("SET LOCAL ROLE pos_app"))
    await db.execute(
        text("SELECT set_config('app.current_branch_id', :branch_id, true)"),
        {"branch_id": str(auth.branch_id)},
    )
    await db.execute(
        text("SELECT set_config('app.current_role', :role, true)"),
        {"role": auth.role.value},
    )
    yield db


def require_roles(
    *allowed_roles: UserRole,
) -> Callable[[AuthContext], Coroutine[Any, Any, AuthContext]]:
    """Dependencia que restringe el endpoint a los roles indicados."""

    async def _check_role(auth: Annotated[AuthContext, Depends(get_current_auth)]) -> AuthContext:
        if auth.role not in allowed_roles:
            raise ForbiddenError()
        return auth

    return _check_role
