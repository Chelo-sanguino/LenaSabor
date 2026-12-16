from fastapi import APIRouter

api_router = APIRouter()


@api_router.get("/ping", tags=["sistema"])
async def ping() -> dict[str, str]:
    """Endpoint de prueba para verificar el prefijo /api/v1."""
    return {"message": "pong"}
