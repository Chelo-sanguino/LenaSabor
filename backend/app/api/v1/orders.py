import logging
import uuid
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import AuthContext, get_current_auth, get_tenant_db
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.models.catalog import Product, ProductModifier
from app.models.orders import (
    Order,
    OrderItem,
    OrderItemEdit,
    OrderItemStatus,
    OrderStatus,
    Payment,
)
from app.schemas.orders import (
    OrderCancelRequest,
    OrderCreate,
    OrderItemCancel,
    OrderItemCreate,
    OrderItemUpdate,
    OrderPayRequest,
    OrderResponse,
    OrderStatusUpdate,
)
from app.services.business_date import compute_business_date
from app.services.tickets import (
    download_ticket_pdf,
    render_ticket_pdf,
    ticket_object_key,
    upload_ticket_pdf,
)

router = APIRouter(prefix="/orders", tags=["orders"])
logger = logging.getLogger(__name__)

CHANNEL_LABELS = {
    "dine_in": "Para mesa",
    "takeout": "Para recoger",
    "delivery": "Delivery",
}

PAYMENT_METHOD_LABELS = {
    "cash": "Efectivo",
    "qr": "QR",
    "card": "Tarjeta",
}

ALLOWED_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.OPEN: {OrderStatus.PENDING_PAYMENT, OrderStatus.PAID, OrderStatus.CANCELLED},
    OrderStatus.PENDING_PAYMENT: {OrderStatus.PAID, OrderStatus.CANCELLED},
    OrderStatus.PAID: set(),
    OrderStatus.CANCELLED: set(),
}


def _money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _item_snapshot(item: OrderItem) -> dict[str, Any]:
    return {
        "id": item.id,
        "product_id": item.product_id,
        "product_name_snapshot": item.product_name_snapshot,
        "unit_price_snapshot": str(item.unit_price_snapshot),
        "quantity": item.quantity,
        "subtotal": str(item.subtotal),
        "notes": item.notes,
        "status": item.status,
    }


async def _load_order(db: AsyncSession, order_id: int, branch_id: int) -> Order:
    stmt = (
        select(Order)
        .options(
            selectinload(Order.items),
            selectinload(Order.edits),
            selectinload(Order.payments),
        )
        .execution_options(populate_existing=True)
        .where(Order.id == order_id, Order.branch_id == branch_id)
    )
    order = (await db.execute(stmt)).scalar_one_or_none()
    if order is None:
        raise NotFoundError("ORDER_NOT_FOUND", "La orden no existe")
    return order


def _recalculate_order_totals(order: Order) -> None:
    total = sum(
        (item.subtotal for item in order.items if item.status == OrderItemStatus.ACTIVE.value),
        start=Decimal("0.00"),
    )
    quantized = _money(total)
    order.subtotal = quantized
    order.total = quantized
    order.updated_at = datetime.now(UTC)


@router.get("", response_model=list[OrderResponse])
async def list_orders(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
    status_filter: Annotated[OrderStatus | None, Query(alias="status")] = None,
) -> list[Order]:
    """Lista las órdenes de la sucursal activa."""
    stmt = (
        select(Order)
        .options(
            selectinload(Order.items),
            selectinload(Order.edits),
            selectinload(Order.payments),
        )
        .where(Order.branch_id == auth.branch_id)
        .order_by(Order.id.desc())
    )
    if status_filter is not None:
        stmt = stmt.where(Order.status == status_filter.value)
    return list((await db.execute(stmt)).scalars().all())


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def create_order(
    payload: OrderCreate,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> Order:
    """Crea una nueva orden en estado open."""
    order = Order(
        branch_id=auth.branch_id,
        created_by=auth.user.id,
        channel=payload.channel.value,
        table_label=payload.table_label.strip() if payload.table_label else None,
        notes=payload.notes,
        status=OrderStatus.OPEN.value,
    )
    db.add(order)
    await db.commit()
    return await _load_order(db, order.id, auth.branch_id)


@router.get("/{order_id}", response_model=OrderResponse)
async def get_order(
    order_id: int,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> Order:
    """Obtiene una orden con sus ítems y bitácora de auditoría."""
    return await _load_order(db, order_id, auth.branch_id)


@router.post("/{order_id}/items", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def add_order_item(
    order_id: int,
    payload: OrderItemCreate,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> Order:
    """Agrega un ítem al carrito guardando snapshot de nombre y precio."""
    order = await _load_order(db, order_id, auth.branch_id)
    if order.status not in {OrderStatus.OPEN.value, OrderStatus.PENDING_PAYMENT.value}:
        raise ConflictError(
            "ORDER_NOT_EDITABLE",
            "No se pueden agregar ítems en el estado actual de la orden",
        )

    product = (
        await db.execute(
            select(Product).where(
                Product.id == payload.product_id,
                Product.branch_id == auth.branch_id,
                Product.active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if product is None:
        raise NotFoundError("PRODUCT_NOT_FOUND", "El producto no existe o está inactivo")

    unit_price = product.price
    modifier_names: list[str] = []
    if payload.modifier_ids:
        modifiers = list(
            (
                await db.execute(
                    select(ProductModifier).where(
                        ProductModifier.id.in_(payload.modifier_ids),
                        ProductModifier.product_id == product.id,
                        ProductModifier.branch_id == auth.branch_id,
                        ProductModifier.active.is_(True),
                    )
                )
            )
            .scalars()
            .all()
        )
        for mod in modifiers:
            unit_price += mod.price_delta
            modifier_names.append(mod.name)

    unit_price = _money(unit_price)
    item_subtotal = _money(unit_price * payload.quantity)
    display_name = (
        f"{product.name} ({', '.join(modifier_names)})" if modifier_names else product.name
    )

    item = OrderItem(
        branch_id=auth.branch_id,
        order_id=order.id,
        product_id=product.id,
        product_name_snapshot=display_name,
        unit_price_snapshot=unit_price,
        quantity=payload.quantity,
        subtotal=item_subtotal,
        notes=payload.notes,
        status=OrderItemStatus.ACTIVE.value,
    )
    db.add(item)
    order.items.append(item)
    _recalculate_order_totals(order)
    await db.commit()
    return await _load_order(db, order.id, auth.branch_id)


@router.patch("/{order_id}/items/{item_id}", response_model=OrderResponse)
async def update_order_item(
    order_id: int,
    item_id: int,
    payload: OrderItemUpdate,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> Order:
    """Modifica cantidad o notas de un ítem (solo si la orden está open) y audita el cambio."""
    order = await _load_order(db, order_id, auth.branch_id)
    if order.status != OrderStatus.OPEN.value:
        raise ConflictError(
            "ORDER_NOT_OPEN",
            "Solo se pueden editar ítems cuando la orden está en estado open",
        )

    item = next((i for i in order.items if i.id == item_id), None)
    if item is None or item.status != OrderItemStatus.ACTIVE.value:
        raise NotFoundError("ORDER_ITEM_NOT_FOUND", "El ítem no existe o está cancelado")

    if payload.quantity is not None:
        item.quantity = payload.quantity
        item.subtotal = _money(item.unit_price_snapshot * item.quantity)
    if payload.notes is not None:
        item.notes = payload.notes

    _recalculate_order_totals(order)
    await db.commit()
    return await _load_order(db, order.id, auth.branch_id)


@router.delete("/{order_id}/items/{item_id}", response_model=OrderResponse)
async def delete_order_item(
    order_id: int,
    item_id: int,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> Order:
    """Soft-delete en carrito abierto sin auditoría; tras cocina exige motivo."""
    order = await _load_order(db, order_id, auth.branch_id)
    if order.status != OrderStatus.OPEN.value:
        raise ConflictError(
            "REASON_REQUIRED_AFTER_KITCHEN",
            "El ítem ya fue enviado a cocina; usa cancelación con motivo obligatorio",
        )

    item = next((i for i in order.items if i.id == item_id), None)
    if item is None or item.status != OrderItemStatus.ACTIVE.value:
        raise NotFoundError("ORDER_ITEM_NOT_FOUND", "El ítem no existe o ya fue cancelado")

    item.status = OrderItemStatus.CANCELLED.value
    _recalculate_order_totals(order)
    await db.commit()
    return await _load_order(db, order.id, auth.branch_id)


@router.post("/{order_id}/items/{item_id}/cancel", response_model=OrderResponse)
async def cancel_order_item(
    order_id: int,
    item_id: int,
    payload: OrderItemCancel,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> Order:
    """Cancela un ítem con motivo obligatorio y registra auditoría append-only."""
    order = await _load_order(db, order_id, auth.branch_id)
    if order.status in {OrderStatus.PAID.value, OrderStatus.CANCELLED.value}:
        raise ConflictError(
            "ORDER_CLOSED",
            "No se pueden cancelar ítems de una orden pagada o cancelada",
        )

    item = next((i for i in order.items if i.id == item_id), None)
    if item is None or item.status != OrderItemStatus.ACTIVE.value:
        raise NotFoundError("ORDER_ITEM_NOT_FOUND", "El ítem no existe o ya fue cancelado")

    before = _item_snapshot(item)
    item.status = OrderItemStatus.CANCELLED.value
    _recalculate_order_totals(order)
    after = _item_snapshot(item)

    db.add(
        OrderItemEdit(
            branch_id=auth.branch_id,
            order_id=order.id,
            order_item_id=item.id,
            edited_by=auth.user.id,
            action="cancel",
            reason=payload.reason,
            before_snapshot=before,
            after_snapshot=after,
        )
    )
    await db.commit()
    return await _load_order(db, order.id, auth.branch_id)


@router.patch("/{order_id}/status", response_model=OrderResponse)
async def update_order_status(
    order_id: int,
    payload: OrderStatusUpdate,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> Order:
    """Ejecuta una transición válida en la máquina de estados de la orden."""
    order = await _load_order(db, order_id, auth.branch_id)
    current = OrderStatus(order.status)
    target = payload.status

    if target not in ALLOWED_TRANSITIONS[current]:
        raise ConflictError(
            "INVALID_ORDER_TRANSITION",
            f"Transición inválida de '{current.value}' a '{target.value}'",
        )

    order.status = target.value
    if payload.mark_printed and order.printed_at is None:
        order.printed_at = datetime.now(UTC)
    order.updated_at = datetime.now(UTC)
    await db.commit()
    return await _load_order(db, order.id, auth.branch_id)


@router.post("/{order_id}/print", response_model=OrderResponse)
async def mark_order_printed(
    order_id: int,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> Order:
    """Marca la comanda como impresa registrando la fecha y hora."""
    order = await _load_order(db, order_id, auth.branch_id)
    order.printed_at = datetime.now(UTC)
    order.updated_at = datetime.now(UTC)
    await db.commit()
    return await _load_order(db, order.id, auth.branch_id)


@router.post("/{order_id}/cancel", response_model=OrderResponse)
async def cancel_order(
    order_id: int,
    payload: OrderCancelRequest,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> Order:
    """Cancela una comanda completa con motivo obligatorio para reportes."""
    order = await _load_order(db, order_id, auth.branch_id)
    if order.status in {OrderStatus.PAID.value, OrderStatus.CANCELLED.value}:
        raise ConflictError(
            "ORDER_CLOSED",
            "No se puede cancelar una orden ya pagada o cancelada",
        )

    order.status = OrderStatus.CANCELLED.value
    order.cancel_reason = payload.reason
    order.updated_at = datetime.now(UTC)
    await db.commit()
    return await _load_order(db, order.id, auth.branch_id)


@router.post("/{order_id}/pay", response_model=OrderResponse)
async def pay_order(
    order_id: int,
    payload: OrderPayRequest,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> Order:
    """Cobra una orden con idempotencia, business_date, snapshot inmutable y ticket PDF."""
    idem_key = (idempotency_key or "").strip() or str(uuid.uuid4())

    existing_payment = (
        await db.execute(
            select(Payment).where(
                Payment.branch_id == auth.branch_id,
                Payment.idempotency_key == idem_key,
            )
        )
    ).scalar_one_or_none()
    if existing_payment is not None:
        return await _load_order(db, existing_payment.order_id, auth.branch_id)

    # Lock de la orden para evitar cobros concurrentes
    locked_order = (
        await db.execute(
            select(Order)
            .where(Order.id == order_id, Order.branch_id == auth.branch_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if locked_order is None:
        raise NotFoundError("ORDER_NOT_FOUND", "La orden no existe")

    if locked_order.status not in {OrderStatus.OPEN.value, OrderStatus.PENDING_PAYMENT.value}:
        raise ConflictError(
            "ORDER_NOT_PAYABLE",
            "Solo se pueden cobrar órdenes abiertas o por cobrar",
        )

    order = await _load_order(db, order_id, auth.branch_id)
    received = payload.received_amount if payload.received_amount is not None else order.total
    if received < order.total:
        raise AppError(
            code="INSUFFICIENT_PAYMENT",
            message="El monto recibido es menor al total de la orden",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    now_utc = datetime.now(UTC)
    b_date = compute_business_date(now_utc, auth.branch.timezone, auth.branch.business_day_cutoff)
    change = _money(received - order.total)
    local_dt = now_utc.astimezone(ZoneInfo(auth.branch.timezone))

    active_items = [i for i in order.items if i.status == OrderItemStatus.ACTIVE.value]
    snapshot: dict[str, Any] = {
        "order_id": order.id,
        "branch_id": auth.branch_id,
        "branch_name": auth.branch.name,
        "channel": order.channel,
        "channel_label": CHANNEL_LABELS.get(order.channel, order.channel),
        "table_label": order.table_label,
        "business_date": b_date.isoformat(),
        "paid_at_utc": now_utc.isoformat(),
        "paid_at_local": local_dt.strftime("%Y-%m-%d %H:%M"),
        "cashier_name": auth.user.full_name,
        "payment_method": payload.method.value,
        "payment_method_label": PAYMENT_METHOD_LABELS.get(
            payload.method.value,
            payload.method.value,
        ),
        "total": f"{order.total:.2f}",
        "received_amount": f"{received:.2f}",
        "change_amount": f"{change:.2f}",
        "items": [
            {
                "product_id": i.product_id,
                "product_name": i.product_name_snapshot,
                "unit_price": f"{i.unit_price_snapshot:.2f}",
                "quantity": i.quantity,
                "subtotal": f"{i.subtotal:.2f}",
            }
            for i in active_items
        ],
    }

    obj_key = ticket_object_key(auth.branch_id, order.id)
    order.status = OrderStatus.PAID.value
    order.business_date = b_date
    order.order_snapshot = snapshot
    order.updated_at = now_utc

    payment = Payment(
        branch_id=auth.branch_id,
        order_id=order.id,
        paid_by=auth.user.id,
        method=payload.method.value,
        amount=order.total,
        received_amount=received,
        change_amount=change,
        idempotency_key=idem_key,
        business_date=b_date,
        ticket_object_key=obj_key,
    )
    db.add(payment)
    await db.commit()

    # Generación y subida de PDF fuera de la transacción de DB
    try:
        pdf_bytes = render_ticket_pdf(snapshot)
        upload_ticket_pdf(obj_key, pdf_bytes)
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "No se pudo guardar el ticket PDF en MinIO: %s",
            exc,
            extra={"branch_id": auth.branch_id, "user_id": auth.user.id},
        )

    return await _load_order(db, order.id, auth.branch_id)


@router.get("/{order_id}/ticket.pdf")
async def get_order_ticket_pdf(
    order_id: int,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> Response:
    """Devuelve el ticket PDF de 80mm generado desde el snapshot inmutable de la orden."""
    order = await _load_order(db, order_id, auth.branch_id)
    if order.status != OrderStatus.PAID.value or order.order_snapshot is None:
        raise ConflictError(
            "TICKET_NOT_AVAILABLE",
            "El ticket PDF solo está disponible para órdenes pagadas",
        )

    obj_key = ticket_object_key(auth.branch_id, order.id)
    pdf_bytes = download_ticket_pdf(obj_key)
    if pdf_bytes is None:
        pdf_bytes = render_ticket_pdf(order.order_snapshot)
        try:
            upload_ticket_pdf(obj_key, pdf_bytes)
        except Exception as exc:  # noqa: BLE001
            logger.warning("No se pudo cachear ticket PDF en MinIO: %s", exc)

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="ticket-{order.id}.pdf"'},
    )
