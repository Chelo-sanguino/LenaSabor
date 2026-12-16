import asyncio
import logging
from datetime import time
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import AsyncSessionLocal
from app.core.logging import configure_logging
from app.core.security import hash_password
from app.models.auth import Branch, User, UserBranch, UserRole
from app.models.catalog import Category, Product

configure_logging()
logger = logging.getLogger(__name__)

SEED_USERS = [
    ("owner@lenasabor.com", "Dueño Principal", "OwnerPass123!", UserRole.OWNER),
    ("manager@lenasabor.com", "Gerente Central", "ManagerPass123!", UserRole.MANAGER),
    ("cashier@lenasabor.com", "Cajero Central", "CashierPass123!", UserRole.CASHIER),
]


async def run_seed() -> None:
    """Crea la sucursal inicial y usuarios base de forma idempotente."""
    async with AsyncSessionLocal() as session:
        branch = (
            await session.execute(select(Branch).where(Branch.code == "CENTRAL"))
        ).scalar_one_or_none()
        if branch is None:
            branch = Branch(
                name="Sucursal Central",
                code="CENTRAL",
                timezone="America/La_Paz",
                business_day_cutoff=time(2, 0),
                active=True,
            )
            session.add(branch)
            await session.flush()

        for email, full_name, raw_password, role in SEED_USERS:
            user = (
                await session.execute(select(User).where(User.email == email))
            ).scalar_one_or_none()
            if user is None:
                user = User(
                    email=email,
                    full_name=full_name,
                    hashed_password=hash_password(raw_password),
                    active=True,
                )
                session.add(user)
                await session.flush()

            ub = (
                await session.execute(
                    select(UserBranch).where(
                        UserBranch.user_id == user.id,
                        UserBranch.branch_id == branch.id,
                    )
                )
            ).scalar_one_or_none()
            if ub is None:
                session.add(
                    UserBranch(
                        user_id=user.id,
                        branch_id=branch.id,
                        role=role.value,
                        active=True,
                    )
                )

        await session.commit()
        await _seed_catalog(session, branch.id)
        logger.info("Seed completado", extra={"branch_id": branch.id})


async def _seed_catalog(session: AsyncSession, branch_id: int) -> None:
    """Crea categorías y productos iniciales si la sucursal aún no tiene catálogo."""
    existing = (
        await session.execute(select(Category.id).where(Category.branch_id == branch_id).limit(1))
    ).scalar_one_or_none()
    if existing is not None:
        return

    bebidas = Category(branch_id=branch_id, name="Bebidas", sort_order=1)
    leña = Category(branch_id=branch_id, name="Platos a la Leña", sort_order=2)
    session.add_all([bebidas, leña])
    await session.flush()

    session.add_all(
        [
            Product(
                branch_id=branch_id,
                category_id=bebidas.id,
                name="Limonada de Limón",
                sku="BEB-001",
                price=Decimal("15.00"),
                cost=Decimal("4.50"),
                is_beverage=True,
            ),
            Product(
                branch_id=branch_id,
                category_id=bebidas.id,
                name="Café Americano",
                sku="BEB-002",
                price=Decimal("18.00"),
                cost=Decimal("5.00"),
                is_beverage=True,
            ),
            Product(
                branch_id=branch_id,
                category_id=bebidas.id,
                name="Cerveza Artesanal 355ml",
                sku="BEB-003",
                price=Decimal("28.00"),
                cost=Decimal("14.00"),
                is_beverage=True,
            ),
            Product(
                branch_id=branch_id,
                category_id=leña.id,
                name="Pollo a la Leña (1/2)",
                sku="PLA-001",
                price=Decimal("65.00"),
                cost=Decimal("32.00"),
                is_beverage=False,
            ),
        ]
    )
    await session.commit()


if __name__ == "__main__":
    asyncio.run(run_seed())
