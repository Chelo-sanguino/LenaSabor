from pydantic import BaseModel, ConfigDict, EmailStr

from app.models.auth import UserRole


class LoginRequest(BaseModel):
    """Credenciales para iniciar sesión."""

    email: EmailStr
    password: str
    branch_id: int | None = None


class RefreshRequest(BaseModel):
    """Token de refresco para renovar sesión."""

    refresh_token: str


class TokenResponse(BaseModel):
    """Par de tokens JWT devueltos tras autenticar."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class BranchSummary(BaseModel):
    """Resumen de sucursal."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    timezone: str
    active: bool


class BranchCreateRequest(BaseModel):
    """Payload para crear una nueva sucursal."""

    name: str
    code: str
    timezone: str = "America/La_Paz"


class UserBranchSummary(BaseModel):
    """Asignación de usuario en una sucursal."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    branch_id: int
    role: str
    active: bool


class UserMeResponse(BaseModel):
    """Perfil del usuario autenticado y su sucursal activa."""

    id: int
    email: str
    full_name: str
    branch_id: int
    branch_name: str
    role: UserRole
