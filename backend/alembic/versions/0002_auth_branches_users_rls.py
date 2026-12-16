"""auth branches users and rls

Revision ID: 0002_auth_branches_users_rls
Revises: 0001_initial_empty
Create Date: 2026-12-15 21:26:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_auth_branches_users_rls"
down_revision: str | None = "0001_initial_empty"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "branches",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("business_day_cutoff", sa.Time(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )

    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("hashed_password", sa.String(length=255), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)

    op.create_table(
        "user_branches",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "branch_id", name="uq_user_branch"),
    )
    op.create_index(op.f("ix_user_branches_branch_id"), "user_branches", ["branch_id"], unique=False)
    op.create_index(op.f("ix_user_branches_user_id"), "user_branches", ["user_id"], unique=False)

    # Rol de aplicación sin privilegios de superusuario para garantizar cumplimiento de RLS
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pos_app') THEN
                CREATE ROLE pos_app NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
            END IF;
        END
        $$;
        """
    )
    op.execute("GRANT USAGE ON SCHEMA public TO pos_app;")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON branches, users, user_branches TO pos_app;"
    )
    op.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO pos_app;")

    op.execute("ALTER TABLE user_branches ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE user_branches FORCE ROW LEVEL SECURITY;")
    op.execute(
        """
        CREATE POLICY user_branches_tenant_isolation ON user_branches
            USING (
                current_setting('app.current_role', true) = 'owner'
                OR branch_id = NULLIF(current_setting('app.current_branch_id', true), '')::integer
            )
            WITH CHECK (
                current_setting('app.current_role', true) = 'owner'
                OR branch_id = NULLIF(current_setting('app.current_branch_id', true), '')::integer
            );
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS user_branches_tenant_isolation ON user_branches;")
    op.execute("ALTER TABLE user_branches DISABLE ROW LEVEL SECURITY;")
    op.drop_index(op.f("ix_user_branches_user_id"), table_name="user_branches")
    op.drop_index(op.f("ix_user_branches_branch_id"), table_name="user_branches")
    op.drop_table("user_branches")
    op.drop_index(op.f("ix_users_email"), table_name="users")
    op.drop_table("users")
    op.drop_table("branches")
