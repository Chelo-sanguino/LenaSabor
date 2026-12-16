import uuid

from fastapi import Request, status
from fastapi.responses import JSONResponse


class AppError(Exception):
    """Excepción base de negocio con código y HTTP status."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
    ) -> None:
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class InvalidCredentialsError(AppError):
    def __init__(self, message: str = "Credenciales inválidas") -> None:
        super().__init__(
            code="INVALID_CREDENTIALS",
            message=message,
            status_code=status.HTTP_401_UNAUTHORIZED,
        )


class InvalidTokenError(AppError):
    def __init__(self, message: str = "Token inválido o expirado") -> None:
        super().__init__(
            code="INVALID_TOKEN",
            message=message,
            status_code=status.HTTP_401_UNAUTHORIZED,
        )


class ForbiddenError(AppError):
    def __init__(self, message: str = "No tienes permisos para esta acción") -> None:
        super().__init__(
            code="FORBIDDEN",
            message=message,
            status_code=status.HTTP_403_FORBIDDEN,
        )


class BranchAccessDeniedError(AppError):
    def __init__(self, message: str = "No tienes acceso a esta sucursal") -> None:
        super().__init__(
            code="BRANCH_ACCESS_DENIED",
            message=message,
            status_code=status.HTTP_403_FORBIDDEN,
        )


class InactiveUserError(AppError):
    def __init__(self, message: str = "Usuario inactivo") -> None:
        super().__init__(
            code="INACTIVE_USER",
            message=message,
            status_code=status.HTTP_403_FORBIDDEN,
        )


class NotFoundError(AppError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(
            code=code,
            message=message,
            status_code=status.HTTP_404_NOT_FOUND,
        )


class ConflictError(AppError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(
            code=code,
            message=message,
            status_code=status.HTTP_409_CONFLICT,
        )


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    """Devuelve errores de negocio en el formato estándar del proyecto."""
    request_id = getattr(request.state, "request_id", None) or str(uuid.uuid4())
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": exc.code,
                "message": exc.message,
                "request_id": request_id,
            }
        },
    )
