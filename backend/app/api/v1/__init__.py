from fastapi import APIRouter

from app.api.v1 import auth, branches, catalog, orders

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(branches.router)
api_router.include_router(catalog.router)
api_router.include_router(orders.router)


@api_router.get("/ping", tags=["sistema"])
async def ping() -> dict[str, str]:
    """Endpoint de prueba para verificar el prefijo /api/v1."""
    return {"message": "pong"}
