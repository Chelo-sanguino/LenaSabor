import uuid
from collections.abc import AsyncGenerator
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.core.db import AsyncSessionLocal
from app.core.security import hash_password
from app.main import app
from app.models.auth import Branch, User, UserBranch, UserRole
from app.models.catalog import Category, Product, ProductModifier


@pytest.fixture
async def catalog_env() -> AsyncGenerator[dict[str, object], None]:
    suffix = uuid.uuid4().hex[:8]
    async with AsyncSessionLocal() as session:
        branch_a = Branch(name=f"Cat A {suffix}", code=f"CA_{suffix}")
        branch_b = Branch(name=f"Cat B {suffix}", code=f"CB_{suffix}")
        session.add_all([branch_a, branch_b])
        await session.flush()

        manager = User(
            email=f"mgr_{suffix}@lenasabor.com",
            full_name="Manager Cat",
            hashed_password=hash_password("Pass123!"),
        )
        cashier = User(
            email=f"cash_{suffix}@lenasabor.com",
            full_name="Cashier Cat",
            hashed_password=hash_password("Pass123!"),
        )
        session.add_all([manager, cashier])
        await session.flush()

        session.add_all(
            [
                UserBranch(
                    user_id=manager.id,
                    branch_id=branch_a.id,
                    role=UserRole.MANAGER.value,
                ),
                UserBranch(
                    user_id=cashier.id,
                    branch_id=branch_a.id,
                    role=UserRole.CASHIER.value,
                ),
            ]
        )
        await session.commit()

        branch_ids = [branch_a.id, branch_b.id]
        user_ids = [manager.id, cashier.id]

    yield {
        "branch_a": branch_a,
        "branch_b": branch_b,
        "manager_email": f"mgr_{suffix}@lenasabor.com",
        "cashier_email": f"cash_{suffix}@lenasabor.com",
    }

    async with AsyncSessionLocal() as session:
        await session.execute(
            delete(ProductModifier).where(ProductModifier.branch_id.in_(branch_ids))
        )
        await session.execute(delete(Product).where(Product.branch_id.in_(branch_ids)))
        await session.execute(delete(Category).where(Category.branch_id.in_(branch_ids)))
        await session.execute(delete(UserBranch).where(UserBranch.branch_id.in_(branch_ids)))
        await session.execute(delete(User).where(User.id.in_(user_ids)))
        await session.execute(delete(Branch).where(Branch.id.in_(branch_ids)))
        await session.commit()


async def _login(client: AsyncClient, email: str) -> str:
    res = await client.post("/api/v1/auth/login", json={"email": email, "password": "Pass123!"})
    assert res.status_code == 200
    return str(res.json()["access_token"])


async def test_catalog_crud_accent_search_and_soft_delete(
    catalog_env: dict[str, object],
) -> None:
    manager_email = str(catalog_env["manager_email"])
    cashier_email = str(catalog_env["cashier_email"])
    branch_b = catalog_env["branch_b"]
    assert isinstance(branch_b, Branch)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        mgr_token = await _login(client, manager_email)
        cash_token = await _login(client, cashier_email)
        mgr_headers = {"Authorization": f"Bearer {mgr_token}"}
        cash_headers = {"Authorization": f"Bearer {cash_token}"}

        # Cashier no puede crear categoría (403)
        forbidden = await client.post(
            "/api/v1/categories",
            headers=cash_headers,
            json={"name": "Bebidas"},
        )
        assert forbidden.status_code == 403

        # Manager crea categoría
        cat_res = await client.post(
            "/api/v1/categories",
            headers=mgr_headers,
            json={"name": "Bebidas Frías", "sort_order": 1},
        )
        assert cat_res.status_code == 201
        cat_id = cat_res.json()["id"]

        # Crear producto con acento y precio Decimal
        prod_res = await client.post(
            "/api/v1/products",
            headers=mgr_headers,
            json={
                "category_id": cat_id,
                "name": "Café Helado de Limón",
                "price": "22.50",
                "cost": "8.25",
                "is_beverage": True,
            },
        )
        assert prod_res.status_code == 201
        prod_data = prod_res.json()
        assert Decimal(prod_data["price"]) == Decimal("22.50")
        prod_id = prod_data["id"]
        assert prod_data["sku"] == f"BEB-{prod_id:04d}"

        # Agregar modificador
        mod_res = await client.post(
            f"/api/v1/products/{prod_id}/modifiers",
            headers=mgr_headers,
            json={"name": "Leche de almendras", "price_delta": "4.00"},
        )
        assert mod_res.status_code == 201
        mod_id = mod_res.json()["id"]

        # Búsqueda sin acentos encuentra "Café Helado de Limón"
        search_cafe = await client.get("/api/v1/products?q=cafe", headers=cash_headers)
        assert search_cafe.status_code == 200
        assert any(p["id"] == prod_id for p in search_cafe.json())

        search_limon = await client.get("/api/v1/products?q=limon", headers=cash_headers)
        assert search_limon.status_code == 200
        assert any(p["id"] == prod_id for p in search_limon.json())

        # No se puede borrar categoría con productos activos (409)
        del_cat_conflict = await client.delete(
            f"/api/v1/categories/{cat_id}",
            headers=mgr_headers,
        )
        assert del_cat_conflict.status_code == 409
        assert del_cat_conflict.json()["error"]["code"] == "CATEGORY_HAS_ACTIVE_PRODUCTS"

        # Soft delete modificador y producto, luego categoría
        del_mod = await client.delete(f"/api/v1/modifiers/{mod_id}", headers=mgr_headers)
        assert del_mod.status_code == 200
        assert del_mod.json()["active"] is False

        del_prod = await client.delete(f"/api/v1/products/{prod_id}", headers=mgr_headers)
        assert del_prod.status_code == 200
        assert del_prod.json()["active"] is False

        del_cat_ok = await client.delete(f"/api/v1/categories/{cat_id}", headers=mgr_headers)
        assert del_cat_ok.status_code == 200
        assert del_cat_ok.json()["active"] is False

        # Manager no puede consultar catálogo de otra sucursal
        cross_res = await client.get(
            f"/api/v1/products?branch_id={branch_b.id}",
            headers=mgr_headers,
        )
        assert cross_res.status_code == 403
