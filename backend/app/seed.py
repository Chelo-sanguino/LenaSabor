import asyncio
import logging
from datetime import time

from sqlalchemy import select

from app.core.db import AsyncSessionLocal
from app.core.logging import configure_logging
from app.core.security import hash_password
from app.models.auth import Branch, User, UserBranch, UserRole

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
        logger.info("Seed completado", extra={"branch_id": branch.id})


if __name__ == "__main__":
    asyncio.run(run_seed())
