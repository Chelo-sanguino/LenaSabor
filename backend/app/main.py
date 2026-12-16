import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from redis.asyncio import Redis

from app.api.v1 import api_router
from app.core.config import settings
from app.core.db import check_db_connection
from app.core.exceptions import AppError, app_error_handler
from app.core.logging import configure_logging

configure_logging(settings.log_level)
logger = logging.getLogger(__name__)


async def check_redis_connection() -> bool:
    """Verifica conectividad básica con Redis."""
    client = Redis.from_url(settings.redis_url)
    try:
        result = await client.ping()
        return bool(result)
    finally:
        await client.aclose()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Ciclo de vida de la aplicación FastAPI."""
    logger.info("Iniciando %s en entorno %s", settings.app_name, settings.app_env)
    yield
    logger.info("Deteniendo %s", settings.app_name)


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    lifespan=lifespan,
)

app.add_exception_handler(AppError, app_error_handler)  # type: ignore[arg-type]


@app.middleware("http")
async def request_id_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Asigna un request_id único a cada petición."""
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api/v1")


@app.get("/", tags=["sistema"])
async def root() -> dict[str, str]:
    """Endpoint raíz de bienvenida."""
    return {"service": settings.app_name, "status": "ok"}


@app.get("/health", tags=["sistema"])
async def health() -> dict[str, str]:
    """Liveness probe: confirma que el proceso FastAPI está activo."""
    return {"status": "healthy"}


@app.get("/ready", tags=["sistema"])
async def ready() -> JSONResponse:
    """Readiness probe: confirma conectividad con PostgreSQL y Redis."""
    checks: dict[str, str] = {"database": "error", "redis": "error"}
    is_ready = True

    try:
        if await check_db_connection():
            checks["database"] = "ok"
    except Exception as exc:  # noqa: BLE001
        logger.warning("Fallo en healthcheck de DB: %s", exc)
        is_ready = False

    try:
        if await check_redis_connection():
            checks["redis"] = "ok"
    except Exception as exc:  # noqa: BLE001
        logger.warning("Fallo en healthcheck de Redis: %s", exc)
        is_ready = False

    code = status.HTTP_200_OK if is_ready else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(
        status_code=code,
        content={"status": "ready" if is_ready else "not_ready", "checks": checks},
    )
