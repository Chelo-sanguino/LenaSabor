import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from jwt import InvalidTokenError as PyJWTError

from app.core.config import settings
from app.core.exceptions import InvalidTokenError

_password_hasher = PasswordHasher()


@dataclass(frozen=True)
class TokenPayload:
    """Payload decodificado y validado de un JWT."""

    user_id: int
    branch_id: int
    role: str
    token_type: str


def hash_password(password: str) -> str:
    """Genera un hash Argon2 seguro para la contraseña."""
    return _password_hasher.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verifica una contraseña en texto plano contra un hash Argon2."""
    try:
        return _password_hasher.verify(hashed_password, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def create_access_token(
    user_id: int,
    branch_id: int,
    role: str,
    expires_delta: timedelta | None = None,
) -> str:
    """Crea un JWT de acceso con user_id, branch_id y role."""
    now = datetime.now(UTC)
    expire = now + (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.jwt_access_token_expire_minutes)
    )
    payload = {
        "sub": str(user_id),
        "branch_id": branch_id,
        "role": role,
        "type": "access",
        "iat": now,
        "exp": expire,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def create_refresh_token(
    user_id: int,
    branch_id: int,
    role: str,
    expires_delta: timedelta | None = None,
) -> str:
    """Crea un JWT de refresco con identificador único."""
    now = datetime.now(UTC)
    expire = now + (
        expires_delta
        if expires_delta is not None
        else timedelta(days=settings.jwt_refresh_token_expire_days)
    )
    payload = {
        "sub": str(user_id),
        "branch_id": branch_id,
        "role": role,
        "type": "refresh",
        "jti": str(uuid.uuid4()),
        "iat": now,
        "exp": expire,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_token(token: str, expected_type: str) -> TokenPayload:
    """Decodifica y valida firma, expiración y tipo de token."""
    try:
        raw = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except PyJWTError as exc:
        raise InvalidTokenError() from exc

    token_type = raw.get("type")
    sub = raw.get("sub")
    branch_id = raw.get("branch_id")
    role = raw.get("role")

    if (
        token_type != expected_type
        or not isinstance(sub, str)
        or not sub.isdigit()
        or not isinstance(branch_id, int)
        or not isinstance(role, str)
    ):
        raise InvalidTokenError()

    return TokenPayload(
        user_id=int(sub),
        branch_id=branch_id,
        role=role,
        token_type=token_type,
    )
