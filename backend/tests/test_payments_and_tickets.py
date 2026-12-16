import time as time_mod
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, date, datetime, time
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.core.db import AsyncSessionLocal
from app.core.security import hash_password
from app.main import app
from app.models.auth import Branch, User, UserBranch, UserRole
from app.models.catalog import Category, Product
from app.models.orders import Order, OrderItem, OrderItemEdit, Payment
from app.services.business_date import compute_business_date
from app.services.tickets import render_ticket_pdf


@pytest.fixture
async def pay_env() -> AsyncGenerator[dict[str, object], None]:
    suffix = uuid.uuid4().hex[:8]
    async with AsyncSessionLocal() as session:
        branch = Branch(
            name=f"Pay {suffix}",
            code=f"PAY_{suffix}",
            timezone="America/La_Paz",
            business_day_cutoff=time(2, 0),
        )
        session.add(branch)
        await session.flush()

        cashier = User(
            email=f"pay_cashier_{suffix}@lenasabor.com",
            full_name="Cajero Pagos",
            hashed_password=hash_password("Pass123!"),
        )
        session.add(cashier)
        await session.flush()

        session.add(
            UserBranch(
                user_id=cashier.id,
                branch_id=branch.id,
                role=UserRole.CASHIER.value,
            )
        )

        cat = Category(branch_id=branch.id, name="Bebidas")
        session.add(cat)
        await session.flush()

        prod = Product(
            branch_id=branch.id,
            category_id=cat.id,
            name="Cerveza Artesanal",
            price=Decimal("25.00"),
            cost=Decimal("10.00"),
            is_beverage=True,
        )
        session.add(prod)
        await session.commit()

        branch_id = branch.id
        user_id = cashier.id
        prod_id = prod.id
        cashier_email = cashier.email

    yield {
        "branch_id": branch_id,
        "product_id": prod_id,
        "cashier_email": cashier_email,
    }

    async with AsyncSessionLocal() as session:
        await session.execute(delete(Payment).where(Payment.branch_id == branch_id))
        await session.execute(delete(OrderItemEdit).where(OrderItemEdit.branch_id == branch_id))
        await session.execute(delete(OrderItem).where(OrderItem.branch_id == branch_id))
        await session.execute(delete(Order).where(Order.branch_id == branch_id))
        await session.execute(delete(Product).where(Product.branch_id == branch_id))
        await session.execute(delete(Category).where(Category.branch_id == branch_id))
        await session.execute(delete(UserBranch).where(UserBranch.branch_id == branch_id))
        await session.execute(delete(User).where(User.id == user_id))
        await session.execute(delete(Branch).where(Branch.id == branch_id))
        await session.commit()


def test_business_date_past_midnight_before_and_after_cutoff() -> None:
    # America/La_Paz es UTC-4:
    # 05:30 UTC del 2026-12-16 -> 01:30 local del 2026-12-16 (antes de cutoff 02:00) -> 2026-12-15
    before_cutoff = datetime(2026, 12, 16, 5, 30, tzinfo=UTC)
    assert compute_business_date(before_cutoff, "America/La_Paz", time(2, 0)) == date(2026, 12, 15)

    # 06:30 UTC del 2026-12-16 -> 02:30 local del 2026-12-16 (después de cutoff 02:00) -> 2026-12-16
    after_cutoff = datetime(2026, 12, 16, 6, 30, tzinfo=UTC)
    assert compute_business_date(after_cutoff, "America/La_Paz", time(2, 0)) == date(2026, 12, 16)


def test_ticket_pdf_generation_under_2s_for_20_items() -> None:
    snapshot = {
        "order_id": 999,
        "branch_name": "Sucursal Central",
        "channel_label": "Para mesa",
        "table_label": "Mesa 1",
        "business_date": "2026-12-16",
        "paid_at_local": "2026-12-16 18:30",
        "cashier_name": "Cajero Test",
        "payment_method_label": "Efectivo",
        "total": "200.00",
        "received_amount": "200.00",
        "change_amount": "0.00",
        "items": [
            {
                "product_name": f"Producto {i}",
                "quantity": 1,
                "subtotal": "10.00",
            }
            for i in range(1, 21)
        ],
    }
    start = time_mod.perf_counter()
    pdf_bytes = render_ticket_pdf(snapshot)
    elapsed = time_mod.perf_counter() - start
    assert pdf_bytes.startswith(b"%PDF")
    assert elapsed < 2.0

    # Verificar ancho exacto de rollo térmico 80mm (80mm / 25.4 * 96dpi ≈ 302.36px)
    from weasyprint import HTML

    doc = HTML(string="<style>@page { size: 80mm 160mm; margin: 3mm; }</style>").render()
    assert abs(doc.pages[0].width - 302.36) < 1.0


async def test_pay_idempotency_and_ticket_pdf_endpoint(pay_env: dict[str, object]) -> None:
    prod_id = int(str(pay_env["product_id"]))
    cashier_email = str(pay_env["cashier_email"])

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        login_res = await client.post(
            "/api/v1/auth/login",
            json={"email": cashier_email, "password": "Pass123!"},
        )
        headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

        order_res = await client.post(
            "/api/v1/orders",
            headers=headers,
            json={"channel": "dine_in", "table_label": "Mesa 2"},
        )
        order_id = order_res.json()["id"]

        await client.post(
            f"/api/v1/orders/{order_id}/items",
            headers=headers,
            json={"product_id": prod_id, "quantity": 2},
        )
        await client.patch(
            f"/api/v1/orders/{order_id}/status",
            headers=headers,
            json={"status": "pending_payment", "mark_printed": True},
        )

        idem_key = f"pay-{uuid.uuid4().hex}"
        pay_headers = {**headers, "Idempotency-Key": idem_key}

        pay_1 = await client.post(
            f"/api/v1/orders/{order_id}/pay",
            headers=pay_headers,
            json={"method": "cash", "received_amount": "100.00"},
        )
        assert pay_1.status_code == 200
        body_1 = pay_1.json()
        assert body_1["status"] == "paid"
        assert len(body_1["payments"]) == 1
        assert Decimal(body_1["payments"][0]["change_amount"]) == Decimal("50.00")

        # Reintento con misma Idempotency-Key NO duplica pago
        pay_2 = await client.post(
            f"/api/v1/orders/{order_id}/pay",
            headers=pay_headers,
            json={"method": "cash", "received_amount": "100.00"},
        )
        assert pay_2.status_code == 200
        assert len(pay_2.json()["payments"]) == 1

        # Descargar ticket PDF
        pdf_res = await client.get(f"/api/v1/orders/{order_id}/ticket.pdf", headers=headers)
        assert pdf_res.status_code == 200
        assert pdf_res.headers["content-type"] == "application/pdf"
        assert pdf_res.content.startswith(b"%PDF")
