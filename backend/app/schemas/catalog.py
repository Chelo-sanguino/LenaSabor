from decimal import ROUND_HALF_UP, Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _quantize_money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class CategoryCreate(BaseModel):
    """Payload para crear una categoría."""

    name: str = Field(min_length=1, max_length=120)
    description: str | None = None
    sort_order: int = 0


class CategoryUpdate(BaseModel):
    """Payload para actualizar una categoría."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = None
    sort_order: int | None = None
    active: bool | None = None


class CategoryResponse(BaseModel):
    """Respuesta de categoría."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    branch_id: int
    name: str
    description: str | None
    sort_order: int
    active: bool


class ModifierCreate(BaseModel):
    """Payload para crear un modificador de producto."""

    name: str = Field(min_length=1, max_length=120)
    price_delta: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))

    @field_validator("price_delta")
    @classmethod
    def round_delta(cls, v: Decimal) -> Decimal:
        return _quantize_money(v)


class ModifierUpdate(BaseModel):
    """Payload para actualizar un modificador."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    price_delta: Decimal | None = Field(default=None, ge=Decimal("0.00"))
    active: bool | None = None

    @field_validator("price_delta")
    @classmethod
    def round_delta(cls, v: Decimal | None) -> Decimal | None:
        return _quantize_money(v) if v is not None else None


class ModifierResponse(BaseModel):
    """Respuesta de modificador."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    branch_id: int
    product_id: int
    name: str
    price_delta: Decimal
    active: bool


class ProductCreate(BaseModel):
    """Payload para crear un producto."""

    category_id: int
    name: str = Field(min_length=1, max_length=150)
    sku: str | None = Field(default=None, max_length=64)
    description: str | None = None
    price: Decimal = Field(gt=Decimal("0.00"))
    cost: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    is_beverage: bool = False

    @field_validator("price", "cost")
    @classmethod
    def round_money(cls, v: Decimal) -> Decimal:
        return _quantize_money(v)


class ProductUpdate(BaseModel):
    """Payload para actualizar un producto."""

    category_id: int | None = None
    name: str | None = Field(default=None, min_length=1, max_length=150)
    sku: str | None = Field(default=None, max_length=64)
    description: str | None = None
    price: Decimal | None = Field(default=None, gt=Decimal("0.00"))
    cost: Decimal | None = Field(default=None, ge=Decimal("0.00"))
    is_beverage: bool | None = None
    active: bool | None = None

    @field_validator("price", "cost")
    @classmethod
    def round_money(cls, v: Decimal | None) -> Decimal | None:
        return _quantize_money(v) if v is not None else None


class ProductResponse(BaseModel):
    """Respuesta de producto con sus modificadores activos."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    branch_id: int
    category_id: int
    name: str
    sku: str | None
    description: str | None
    price: Decimal
    cost: Decimal
    is_beverage: bool
    active: bool
    modifiers: list[ModifierResponse] = []
