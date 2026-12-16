import uuid
from collections.abc import AsyncGenerator
from datetime import timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import AsyncSessionLocal
from app.core.security import create_refresh_token, hash_password
from app.main import app
from app.models.auth import Branch, User, UserBranch, UserRole


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session


@pytest.fixture
async def seeded_branches(
    db_session: AsyncSession,
) -> AsyncGenerator[dict[str, object], None]:
    suffix = uuid.uuid4().hex[:8]
    branch_a = Branch(name=f"Sucursal A {suffix}", code=f"BA_{suffix}")
    branch_b = Branch(name=f"Sucursal B {suffix}", code=f"BB_{suffix}")
    db_session.add_all([branch_a, branch_b])
    await db_session.flush()

    owner = User(
        email=f"owner_{suffix}@lenasabor.com",
        full_name="Owner Test",
        hashed_password=hash_password("Pass123!"),
    )
    cashier_a = User(
        email=f"cashier_a_{suffix}@lenasabor.com",
        full_name="Cashier A",
        hashed_password=hash_password("Pass123!"),
    )
    cashier_b = User(
        email=f"cashier_b_{suffix}@lenasabor.com",
        full_name="Cashier B",
        hashed_password=hash_password("Pass123!"),
    )
    db_session.add_all([owner, cashier_a, cashier_b])
    await db_session.flush()

    ub_owner = UserBranch(user_id=owner.id, branch_id=branch_a.id, role=UserRole.OWNER.value)
    ub_ca = UserBranch(user_id=cashier_a.id, branch_id=branch_a.id, role=UserRole.CASHIER.value)
    ub_cb = UserBranch(user_id=cashier_b.id, branch_id=branch_b.id, role=UserRole.CASHIER.value)
    db_session.add_all([ub_owner, ub_ca, ub_cb])
    await db_session.commit()

    branch_ids = [branch_a.id, branch_b.id]
    user_ids = [owner.id, cashier_a.id, cashier_b.id]

    yield {
        "branch_a": branch_a,
        "branch_b": branch_b,
        "owner": owner,
        "cashier_a": cashier_a,
        "cashier_b": cashier_b,
        "suffix": suffix,
    }

    await db_session.execute(delete(UserBranch).where(UserBranch.branch_id.in_(branch_ids)))
    await db_session.execute(delete(User).where(User.id.in_(user_ids)))
    await db_session.execute(delete(Branch).where(Branch.id.in_(branch_ids)))
    await db_session.commit()


async def test_login_me_and_refresh_flow(seeded_branches: dict[str, object]) -> None:
    cashier_a = seeded_branches["cashier_a"]
    branch_a = seeded_branches["branch_a"]
    assert isinstance(cashier_a, User)
    assert isinstance(branch_a, Branch)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        login_res = await client.post(
            "/api/v1/auth/login",
            json={"email": cashier_a.email, "password": "Pass123!"},
        )
        assert login_res.status_code == 200
        tokens = login_res.json()
        assert "access_token" in tokens
        assert "refresh_token" in tokens

        me_res = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )
        assert me_res.status_code == 200
        me_data = me_res.json()
        assert me_data["email"] == cashier_a.email
        assert me_data["branch_id"] == branch_a.id
        assert me_data["role"] == "cashier"

        refresh_res = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": tokens["refresh_token"]},
        )
        assert refresh_res.status_code == 200
        assert "access_token" in refresh_res.json()

        expired_refresh = create_refresh_token(
            user_id=cashier_a.id,
            branch_id=branch_a.id,
            role=UserRole.CASHIER.value,
            expires_delta=timedelta(seconds=-10),
        )
        expired_res = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": expired_refresh},
        )
        assert expired_res.status_code == 401
        assert expired_res.json()["error"]["code"] == "INVALID_TOKEN"


async def test_cashier_cannot_access_other_branch_or_owner_endpoints(
    seeded_branches: dict[str, object],
    db_session: AsyncSession,
) -> None:
    cashier_a = seeded_branches["cashier_a"]
    owner = seeded_branches["owner"]
    branch_a = seeded_branches["branch_a"]
    branch_b = seeded_branches["branch_b"]
    suffix = seeded_branches["suffix"]
    assert isinstance(cashier_a, User)
    assert isinstance(owner, User)
    assert isinstance(branch_a, Branch)
    assert isinstance(branch_b, Branch)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        ca_login = await client.post(
            "/api/v1/auth/login",
            json={"email": cashier_a.email, "password": "Pass123!"},
        )
        ca_token = ca_login.json()["access_token"]

        # Cashier solo ve su sucursal
        branches_res = await client.get(
            "/api/v1/branches",
            headers={"Authorization": f"Bearer {ca_token}"},
        )
        assert branches_res.status_code == 200
        ids = [b["id"] for b in branches_res.json()]
        assert ids == [branch_a.id]

        # Cashier no puede consultar otra sucursal
        cross_res = await client.get(
            f"/api/v1/branches?branch_id={branch_b.id}",
            headers={"Authorization": f"Bearer {ca_token}"},
        )
        assert cross_res.status_code == 403
        assert cross_res.json()["error"]["code"] == "BRANCH_ACCESS_DENIED"

        # Cashier no puede crear sucursal (endpoint de owner)
        create_forbidden = await client.post(
            "/api/v1/branches",
            headers={"Authorization": f"Bearer {ca_token}"},
            json={"name": "Hack Branch", "code": f"HACK_{suffix}"},
        )
        assert create_forbidden.status_code == 403
        assert create_forbidden.json()["error"]["code"] == "FORBIDDEN"

        # Owner sí puede crear sucursal
        owner_login = await client.post(
            "/api/v1/auth/login",
            json={"email": owner.email, "password": "Pass123!"},
        )
        owner_token = owner_login.json()["access_token"]
        create_ok = await client.post(
            "/api/v1/branches",
            headers={"Authorization": f"Bearer {owner_token}"},
            json={"name": f"Nueva {suffix}", "code": f"NEW_{suffix}"},
        )
        assert create_ok.status_code == 201
        created_id = create_ok.json()["id"]

    await db_session.execute(delete(Branch).where(Branch.id == created_id))
    await db_session.commit()


async def test_rls_blocks_cross_branch_reads_and_writes(
    seeded_branches: dict[str, object],
    db_session: AsyncSession,
) -> None:
    branch_a = seeded_branches["branch_a"]
    branch_b = seeded_branches["branch_b"]
    cashier_b = seeded_branches["cashier_b"]
    assert isinstance(branch_a, Branch)
    assert isinstance(branch_b, Branch)
    assert isinstance(cashier_b, User)

    # 1. Lectura directa con SET LOCAL ROLE pos_app sin WHERE: solo ve branch_a
    await db_session.execute(text("SET LOCAL ROLE pos_app"))
    await db_session.execute(
        text("SELECT set_config('app.current_branch_id', :bid, true)"),
        {"bid": str(branch_a.id)},
    )
    await db_session.execute(
        text("SELECT set_config('app.current_role', 'cashier', true)"),
    )

    rows = list((await db_session.execute(select(UserBranch))).scalars().all())
    assert len(rows) > 0
    assert all(row.branch_id == branch_a.id for row in rows)

    # 2. Escritura cruzada hacia branch_b debe fallar por política RLS
    with pytest.raises(ProgrammingError):
        await db_session.execute(
            text(
                "INSERT INTO user_branches (user_id, branch_id, role, active, created_at) "
                "VALUES (:uid, :bid, 'cashier', true, NOW())"
            ),
            {"uid": cashier_b.id, "bid": branch_b.id},
        )
    await db_session.rollback()
