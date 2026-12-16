from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.orders import OrderChannel, OrderStatus, PaymentMethod


class OrderCreate(BaseModel):
    """Payload para crear una nueva orden/comanda."""

    channel: OrderChannel = OrderChannel.DINE_IN
    table_label: str | None = Field(default=None, max_length=64)
    notes: str | None = None


class OrderStatusUpdate(BaseModel):
    """Payload para cambiar el estado de una orden."""

    status: OrderStatus
    mark_printed: bool = False


class OrderItemCreate(BaseModel):
    """Payload para agregar un producto al carrito de la orden."""

    product_id: int
    quantity: int = Field(ge=1, le=999)
    modifier_ids: list[int] = Field(default_factory=list)
    notes: str | None = None


class OrderItemUpdate(BaseModel):
    """Payload para modificar un ítem cuando la orden está abierta."""

    quantity: int | None = Field(default=None, ge=1, le=999)
    notes: str | None = None
    reason: str | None = None


class OrderItemCancel(BaseModel):
    """Payload para cancelar un ítem con motivo obligatorio."""

    reason: str = Field(min_length=1)

    @field_validator("reason")
    @classmethod
    def validate_non_empty_reason(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("El motivo de cancelación es obligatorio")
        return cleaned


class OrderCancelRequest(BaseModel):
    """Payload para cancelar una comanda completa con motivo obligatorio."""

    reason: str = Field(min_length=1)

    @field_validator("reason")
    @classmethod
    def validate_non_empty_reason(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("El motivo de cancelación es obligatorio")
        return cleaned


class OrderPayRequest(BaseModel):
    """Payload para cobrar una orden."""

    method: PaymentMethod = PaymentMethod.CASH
    received_amount: Decimal | None = Field(default=None, ge=Decimal("0.00"))

    @field_validator("received_amount")
    @classmethod
    def quantize_received(cls, v: Decimal | None) -> Decimal | None:
        return v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if v is not None else None


class PaymentResponse(BaseModel):
    """Respuesta de pago registrado."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    method: str
    amount: Decimal
    received_amount: Decimal
    change_amount: Decimal
    idempotency_key: str
    business_date: date
    ticket_object_key: str | None
    created_at: datetime


class OrderItemResponse(BaseModel):
    """Respuesta de un ítem de orden."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    product_id: int
    product_name_snapshot: str
    unit_price_snapshot: Decimal
    quantity: int
    subtotal: Decimal
    notes: str | None
    status: str


class OrderItemEditResponse(BaseModel):
    """Registro de auditoría de edición/cancelación."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    order_item_id: int
    edited_by: int
    action: str
    reason: str
    before_snapshot: dict[str, Any] | None
    after_snapshot: dict[str, Any] | None
    created_at: datetime


class OrderResponse(BaseModel):
    """Respuesta completa de una orden con sus ítems y auditoría."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    branch_id: int
    created_by: int
    channel: str
    table_label: str | None
    notes: str | None
    status: str
    subtotal: Decimal
    total: Decimal
    printed_at: datetime | None
    cancel_reason: str | None
    business_date: date | None
    created_at: datetime
    updated_at: datetime
    items: list[OrderItemResponse] = []
    edits: list[OrderItemEditResponse] = []
    payments: list[PaymentResponse] = []
