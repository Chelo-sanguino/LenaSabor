from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import AuthContext, get_current_auth, get_tenant_db, require_roles
from app.core.exceptions import BranchAccessDeniedError, ConflictError, NotFoundError
from app.models.auth import UserRole
from app.models.catalog import Category, Product, ProductModifier
from app.schemas.catalog import (
    CategoryCreate,
    CategoryResponse,
    CategoryUpdate,
    ModifierCreate,
    ModifierResponse,
    ModifierUpdate,
    ProductCreate,
    ProductResponse,
    ProductUpdate,
)

router = APIRouter(tags=["catalog"])


def _resolve_branch_id(auth: AuthContext, requested_branch_id: int | None) -> int:
    if requested_branch_id is None:
        return auth.branch_id
    if auth.role != UserRole.OWNER and requested_branch_id != auth.branch_id:
        raise BranchAccessDeniedError()
    return requested_branch_id


# ---------------------------------------------------------------------------
# Categorías
# ---------------------------------------------------------------------------


@router.get("/categories", response_model=list[CategoryResponse])
async def list_categories(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
    branch_id: int | None = Query(default=None),
    include_inactive: bool = Query(default=False),
) -> list[Category]:
    """Lista categorías de la sucursal."""
    target_branch = _resolve_branch_id(auth, branch_id)
    stmt = (
        select(Category)
        .where(Category.branch_id == target_branch)
        .order_by(Category.sort_order.asc(), Category.id.asc())
    )
    if not include_inactive:
        stmt = stmt.where(Category.active.is_(True))
    return list((await db.execute(stmt)).scalars().all())


@router.post("/categories", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
async def create_category(
    payload: CategoryCreate,
    auth: Annotated[AuthContext, Depends(require_roles(UserRole.OWNER, UserRole.MANAGER))],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> Category:
    """Crea una categoría en la sucursal activa."""
    category = Category(
        branch_id=auth.branch_id,
        name=payload.name.strip(),
        description=payload.description,
        sort_order=payload.sort_order,
    )
    db.add(category)
    await db.commit()
    await db.refresh(category)
    return category


@router.patch("/categories/{category_id}", response_model=CategoryResponse)
async def update_category(
    category_id: int,
    payload: CategoryUpdate,
    auth: Annotated[AuthContext, Depends(require_roles(UserRole.OWNER, UserRole.MANAGER))],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> Category:
    """Actualiza una categoría existente."""
    category = (
        await db.execute(
            select(Category).where(Category.id == category_id, Category.branch_id == auth.branch_id)
        )
    ).scalar_one_or_none()
    if category is None:
        raise NotFoundError("CATEGORY_NOT_FOUND", "La categoría no existe")

    for field, value in payload.model_dump(exclude_unset=True).items():
        if field == "name" and isinstance(value, str):
            value = value.strip()
        setattr(category, field, value)

    await db.commit()
    await db.refresh(category)
    return category


@router.delete("/categories/{category_id}", response_model=CategoryResponse)
async def delete_category(
    category_id: int,
    auth: Annotated[AuthContext, Depends(require_roles(UserRole.OWNER, UserRole.MANAGER))],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> Category:
    """Desactiva una categoría (soft delete) si no tiene productos activos."""
    category = (
        await db.execute(
            select(Category).where(Category.id == category_id, Category.branch_id == auth.branch_id)
        )
    ).scalar_one_or_none()
    if category is None:
        raise NotFoundError("CATEGORY_NOT_FOUND", "La categoría no existe")

    active_product = (
        await db.execute(
            select(Product.id)
            .where(
                Product.category_id == category_id,
                Product.branch_id == auth.branch_id,
                Product.active.is_(True),
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if active_product is not None:
        raise ConflictError(
            "CATEGORY_HAS_ACTIVE_PRODUCTS",
            "No se puede desactivar una categoría con productos activos",
        )

    category.active = False
    await db.commit()
    await db.refresh(category)
    return category


# ---------------------------------------------------------------------------
# Productos
# ---------------------------------------------------------------------------


@router.get("/products", response_model=list[ProductResponse])
async def list_products(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
    branch_id: int | None = Query(default=None),
    category_id: int | None = Query(default=None),
    is_beverage: bool | None = Query(default=None),
    q: str | None = Query(default=None),
    include_inactive: bool = Query(default=False),
) -> list[Product]:
    """Lista productos con búsqueda insensible a acentos y filtros."""
    target_branch = _resolve_branch_id(auth, branch_id)
    stmt = (
        select(Product)
        .options(selectinload(Product.modifiers))
        .where(Product.branch_id == target_branch)
        .order_by(Product.id.asc())
    )
    if not include_inactive:
        stmt = stmt.where(Product.active.is_(True))
    if category_id is not None:
        stmt = stmt.where(Product.category_id == category_id)
    if is_beverage is not None:
        stmt = stmt.where(Product.is_beverage.is_(is_beverage))
    if q is not None and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(func.unaccent(Product.name).ilike(func.unaccent(pattern)))

    return list((await db.execute(stmt)).scalars().all())


@router.post("/products", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
async def create_product(
    payload: ProductCreate,
    auth: Annotated[AuthContext, Depends(require_roles(UserRole.OWNER, UserRole.MANAGER))],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> Product:
    """Crea un producto validando categoría de la misma sucursal."""
    category = (
        await db.execute(
            select(Category).where(
                Category.id == payload.category_id,
                Category.branch_id == auth.branch_id,
                Category.active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if category is None:
        raise NotFoundError("CATEGORY_NOT_FOUND", "La categoría no existe o está inactiva")

    product = Product(
        branch_id=auth.branch_id,
        category_id=payload.category_id,
        name=payload.name.strip(),
        sku=payload.sku.strip() if payload.sku and payload.sku.strip() else None,
        description=payload.description,
        price=payload.price,
        cost=payload.cost,
        is_beverage=payload.is_beverage,
    )
    db.add(product)
    await db.flush()
    if product.sku is None:
        prefix = "BEB" if product.is_beverage else "PLA"
        product.sku = f"{prefix}-{product.id:04d}"
    await db.commit()
    result = await db.execute(
        select(Product).options(selectinload(Product.modifiers)).where(Product.id == product.id)
    )
    return result.scalar_one()


@router.patch("/products/{product_id}", response_model=ProductResponse)
async def update_product(
    product_id: int,
    payload: ProductUpdate,
    auth: Annotated[AuthContext, Depends(require_roles(UserRole.OWNER, UserRole.MANAGER))],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> Product:
    """Actualiza un producto existente."""
    product = (
        await db.execute(
            select(Product)
            .options(selectinload(Product.modifiers))
            .where(Product.id == product_id, Product.branch_id == auth.branch_id)
        )
    ).scalar_one_or_none()
    if product is None:
        raise NotFoundError("PRODUCT_NOT_FOUND", "El producto no existe")

    updates = payload.model_dump(exclude_unset=True)
    if "category_id" in updates:
        cat = (
            await db.execute(
                select(Category).where(
                    Category.id == updates["category_id"],
                    Category.branch_id == auth.branch_id,
                    Category.active.is_(True),
                )
            )
        ).scalar_one_or_none()
        if cat is None:
            raise NotFoundError("CATEGORY_NOT_FOUND", "La categoría no existe o está inactiva")

    for field, value in updates.items():
        if field == "name" and isinstance(value, str):
            value = value.strip()
        setattr(product, field, value)

    await db.commit()
    await db.refresh(product)
    return product


@router.delete("/products/{product_id}", response_model=ProductResponse)
async def delete_product(
    product_id: int,
    auth: Annotated[AuthContext, Depends(require_roles(UserRole.OWNER, UserRole.MANAGER))],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> Product:
    """Desactiva un producto (soft delete)."""
    product = (
        await db.execute(
            select(Product)
            .options(selectinload(Product.modifiers))
            .where(Product.id == product_id, Product.branch_id == auth.branch_id)
        )
    ).scalar_one_or_none()
    if product is None:
        raise NotFoundError("PRODUCT_NOT_FOUND", "El producto no existe")

    product.active = False
    await db.commit()
    await db.refresh(product)
    return product


# ---------------------------------------------------------------------------
# Modificadores
# ---------------------------------------------------------------------------


@router.post(
    "/products/{product_id}/modifiers",
    response_model=ModifierResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_modifier(
    product_id: int,
    payload: ModifierCreate,
    auth: Annotated[AuthContext, Depends(require_roles(UserRole.OWNER, UserRole.MANAGER))],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> ProductModifier:
    """Agrega un modificador a un producto."""
    product = (
        await db.execute(
            select(Product).where(Product.id == product_id, Product.branch_id == auth.branch_id)
        )
    ).scalar_one_or_none()
    if product is None:
        raise NotFoundError("PRODUCT_NOT_FOUND", "El producto no existe")

    modifier = ProductModifier(
        branch_id=auth.branch_id,
        product_id=product_id,
        name=payload.name.strip(),
        price_delta=payload.price_delta,
    )
    db.add(modifier)
    await db.commit()
    await db.refresh(modifier)
    return modifier


@router.patch("/modifiers/{modifier_id}", response_model=ModifierResponse)
async def update_modifier(
    modifier_id: int,
    payload: ModifierUpdate,
    auth: Annotated[AuthContext, Depends(require_roles(UserRole.OWNER, UserRole.MANAGER))],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> ProductModifier:
    """Actualiza un modificador."""
    modifier = (
        await db.execute(
            select(ProductModifier).where(
                ProductModifier.id == modifier_id,
                ProductModifier.branch_id == auth.branch_id,
            )
        )
    ).scalar_one_or_none()
    if modifier is None:
        raise NotFoundError("MODIFIER_NOT_FOUND", "El modificador no existe")

    for field, value in payload.model_dump(exclude_unset=True).items():
        if field == "name" and isinstance(value, str):
            value = value.strip()
        setattr(modifier, field, value)

    await db.commit()
    await db.refresh(modifier)
    return modifier


@router.delete("/modifiers/{modifier_id}", response_model=ModifierResponse)
async def delete_modifier(
    modifier_id: int,
    auth: Annotated[AuthContext, Depends(require_roles(UserRole.OWNER, UserRole.MANAGER))],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> ProductModifier:
    """Desactiva un modificador (soft delete)."""
    modifier = (
        await db.execute(
            select(ProductModifier).where(
                ProductModifier.id == modifier_id,
                ProductModifier.branch_id == auth.branch_id,
            )
        )
    ).scalar_one_or_none()
    if modifier is None:
        raise NotFoundError("MODIFIER_NOT_FOUND", "El modificador no existe")

    modifier.active = False
    await db.commit()
    await db.refresh(modifier)
    return modifier
