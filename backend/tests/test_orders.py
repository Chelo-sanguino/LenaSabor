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
from app.models.catalog import Category, Product
from app.models.orders import Order, OrderItem, OrderItemEdit


@pytest.fixture
async def orders_env() -> AsyncGenerator[dict[str, object], None]:
    suffix = uuid.uuid4().hex[:8]
    async with AsyncSessionLocal() as session:
        branch = Branch(name=f"POS {suffix}", code=f"POS_{suffix}")
        session.add(branch)
        await session.flush()

        cashier = User(
            email=f"pos_cashier_{suffix}@lenasabor.com",
            full_name="Cajero POS",
            hashed_password=hash_password("Pass123!"),
        )
        manager = User(
            email=f"pos_mgr_{suffix}@lenasabor.com",
            full_name="Gerente POS",
            hashed_password=hash_password("Pass123!"),
        )
        session.add_all([cashier, manager])
        await session.flush()

        session.add_all(
            [
                UserBranch(
                    user_id=cashier.id,
                    branch_id=branch.id,
                    role=UserRole.CASHIER.value,
                ),
                UserBranch(
                    user_id=manager.id,
                    branch_id=branch.id,
                    role=UserRole.MANAGER.value,
                ),
            ]
        )

        cat = Category(branch_id=branch.id, name="Bebidas")
        session.add(cat)
        await session.flush()

        prod = Product(
            branch_id=branch.id,
            category_id=cat.id,
            name="Limonada",
            price=Decimal("15.00"),
            cost=Decimal("5.00"),
            is_beverage=True,
        )
        session.add(prod)
        await session.commit()

        branch_id = branch.id
        user_ids = [cashier.id, manager.id]
        prod_id = prod.id
        cashier_email = cashier.email
        manager_email = manager.email

    yield {
        "branch_id": branch_id,
        "product_id": prod_id,
        "cashier_email": cashier_email,
        "manager_email": manager_email,
    }

    async with AsyncSessionLocal() as session:
        await session.execute(delete(OrderItemEdit).where(OrderItemEdit.branch_id == branch_id))
        await session.execute(delete(OrderItem).where(OrderItem.branch_id == branch_id))
        await session.execute(delete(Order).where(Order.branch_id == branch_id))
        await session.execute(delete(Product).where(Product.branch_id == branch_id))
        await session.execute(delete(Category).where(Category.branch_id == branch_id))
        await session.execute(delete(UserBranch).where(UserBranch.branch_id == branch_id))
        await session.execute(delete(User).where(User.id.in_(user_ids)))
        await session.execute(delete(Branch).where(Branch.id == branch_id))
        await session.commit()


async def _login(client: AsyncClient, email: str) -> dict[str, str]:
    res = await client.post("/api/v1/auth/login", json={"email": email, "password": "Pass123!"})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


async def test_order_cart_state_machine_and_audit(orders_env: dict[str, object]) -> None:
    prod_id = int(str(orders_env["product_id"]))
    cashier_email = str(orders_env["cashier_email"])
    manager_email = str(orders_env["manager_email"])

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        cash_headers = await _login(client, cashier_email)
        mgr_headers = await _login(client, manager_email)

        # 1. Crear orden abierta
        order_res = await client.post(
            "/api/v1/orders",
            headers=cash_headers,
            json={"channel": "dine_in", "table_label": "Mesa 4"},
        )
        assert order_res.status_code == 201
        order_id = order_res.json()["id"]
        assert order_res.json()["status"] == "open"

        # 2. Agregar 2 limonadas (15.00 c/u = 30.00)
        add_res = await client.post(
            f"/api/v1/orders/{order_id}/items",
            headers=cash_headers,
            json={"product_id": prod_id, "quantity": 2},
        )
        assert add_res.status_code == 201
        data = add_res.json()
        assert Decimal(data["total"]) == Decimal("30.00")
        item_id = data["items"][0]["id"]

        # 3. Editar cantidad en open -> 3 (45.00), SIN registrar auditoría aún
        patch_res = await client.patch(
            f"/api/v1/orders/{order_id}/items/{item_id}",
            headers=cash_headers,
            json={"quantity": 3},
        )
        assert patch_res.status_code == 200
        assert Decimal(patch_res.json()["total"]) == Decimal("45.00")
        assert len(patch_res.json()["edits"]) == 0

        # 4. Cambiar precio en catálogo NO altera el snapshot de la orden existente
        price_change = await client.patch(
            f"/api/v1/products/{prod_id}",
            headers=mgr_headers,
            json={"price": "20.00"},
        )
        assert price_change.status_code == 200
        order_check = await client.get(f"/api/v1/orders/{order_id}", headers=cash_headers)
        assert Decimal(order_check.json()["items"][0]["unit_price_snapshot"]) == Decimal("15.00")

        # 5. Enviar a cocina: open -> pending_payment con mark_printed=True
        sent_res = await client.patch(
            f"/api/v1/orders/{order_id}/status",
            headers=cash_headers,
            json={"status": "pending_payment", "mark_printed": True},
        )
        assert sent_res.status_code == 200
        assert sent_res.json()["status"] == "pending_payment"
        assert sent_res.json()["printed_at"] is not None

        # 6. Transición inválida: pending_payment -> open debe devolver 409
        invalid_status = await client.patch(
            f"/api/v1/orders/{order_id}/status",
            headers=cash_headers,
            json={"status": "open"},
        )
        assert invalid_status.status_code == 409
        assert invalid_status.json()["error"]["code"] == "INVALID_ORDER_TRANSITION"

        # 7. DELETE directo tras enviar a cocina / por cobrar debe fallar (409)
        del_blocked = await client.delete(
            f"/api/v1/orders/{order_id}/items/{item_id}",
            headers=cash_headers,
        )
        assert del_blocked.status_code == 409
        assert del_blocked.json()["error"]["code"] == "REASON_REQUIRED_AFTER_KITCHEN"

        # 8. Cancelar con motivo vacío debe fallar (422)
        cancel_empty = await client.post(
            f"/api/v1/orders/{order_id}/items/{item_id}/cancel",
            headers=cash_headers,
            json={"reason": "   "},
        )
        assert cancel_empty.status_code == 422

        # 9. Cancelar con motivo válido genera auditoría y conserva el ítem (no borrado físico)
        cancel_ok = await client.post(
            f"/api/v1/orders/{order_id}/items/{item_id}/cancel",
            headers=cash_headers,
            json={"reason": "Cliente cambió de opinión"},
        )
        assert cancel_ok.status_code == 200
        final_order = cancel_ok.json()
        assert Decimal(final_order["total"]) == Decimal("0.00")
        assert len(final_order["items"]) == 1
        assert final_order["items"][0]["status"] == "cancelled"
        assert len(final_order["edits"]) == 1
        assert final_order["edits"][0]["action"] == "cancel"
        assert final_order["edits"][0]["reason"] == "Cliente cambió de opinión"

        # 10. Marcar comanda como impresa
        print_res = await client.post(
            f"/api/v1/orders/{order_id}/print",
            headers=cash_headers,
        )
        assert print_res.status_code == 200
        assert print_res.json()["printed_at"] is not None

        # 11. Cancelar comanda completa exige motivo y guarda cancel_reason
        cancel_order_empty = await client.post(
            f"/api/v1/orders/{order_id}/cancel",
            headers=cash_headers,
            json={"reason": "  "},
        )
        assert cancel_order_empty.status_code == 422

        cancel_order_ok = await client.post(
            f"/api/v1/orders/{order_id}/cancel",
            headers=cash_headers,
            json={"reason": "Cliente se retiró antes de servir"},
        )
        assert cancel_order_ok.status_code == 200
        assert cancel_order_ok.json()["status"] == "cancelled"
        assert cancel_order_ok.json()["cancel_reason"] == "Cliente se retiró antes de servir"
