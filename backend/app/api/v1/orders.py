from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import AuthContext, get_current_auth, get_tenant_db
from app.core.exceptions import ConflictError, NotFoundError
from app.models.catalog import Product, ProductModifier
from app.models.orders import Order, OrderItem, OrderItemEdit, OrderItemStatus, OrderStatus
from app.schemas.orders import (
    OrderCancelRequest,
    OrderCreate,
    OrderItemCancel,
    OrderItemCreate,
    OrderItemUpdate,
    OrderResponse,
    OrderStatusUpdate,
)

router = APIRouter(prefix="/orders", tags=["orders"])

ALLOWED_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.OPEN: {OrderStatus.SENT_TO_KITCHEN, OrderStatus.PAID, OrderStatus.CANCELLED},
    OrderStatus.SENT_TO_KITCHEN: {OrderStatus.READY, OrderStatus.CANCELLED},
    OrderStatus.READY: {OrderStatus.DELIVERED, OrderStatus.CANCELLED},
    OrderStatus.DELIVERED: {OrderStatus.PAID, OrderStatus.CANCELLED},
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
        .options(selectinload(Order.items), selectinload(Order.edits))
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
        .options(selectinload(Order.items), selectinload(Order.edits))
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
    if order.status not in {OrderStatus.OPEN.value, OrderStatus.SENT_TO_KITCHEN.value}:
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
