"""Initial schema with all 7 modules, pg_trgm indexes, and multi-tenant FORCE RLS

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-22 00:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import app.models  # noqa: F401
from app.core.database import Base

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TENANT_TABLES = [
    "teams",
    "users",
    "athlete_profiles",
    "athlete_care_assignments",
    "data_consents",
    "athlete_anthropometry",
    "nutrition_plans",
    "nutrition_plan_meals",
    "food_logs",
    "hydration_logs",
    "athlete_streaks",
    "streak_events",
    "training_sessions",
    "performance_tests",
    "recovery_logs",
    "integration_api_keys",
    "messages",
    "notifications",
    "audit_logs",
]


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto;")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")

    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)

    # Fuzzy Thai & English trigram search indexes for food_items
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_food_items_name_th_trgm "
        "ON food_items USING gin (name_th gin_trgm_ops);"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_food_items_name_en_trgm "
        "ON food_items USING gin (name_en gin_trgm_ops);"
    )

    # Multi-tenant RLS on organizations
    op.execute("ALTER TABLE organizations ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE organizations FORCE ROW LEVEL SECURITY;")
    op.execute("DROP POLICY IF EXISTS org_isolation_select ON organizations;")
    op.execute(
        """
        CREATE POLICY org_isolation_select ON organizations
        USING (id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
        WITH CHECK (id = NULLIF(current_setting('app.current_org_id', true), '')::uuid);
        """
    )

    # Multi-tenant RLS on food_items (NULL organization_id = Global Thai FCT/INMUCAL/USDA/Supplement)
    op.execute("ALTER TABLE food_items ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE food_items FORCE ROW LEVEL SECURITY;")
    op.execute("DROP POLICY IF EXISTS food_items_tenant_read ON food_items;")
    op.execute("DROP POLICY IF EXISTS food_items_tenant_write ON food_items;")
    op.execute(
        """
        CREATE POLICY food_items_tenant_read ON food_items
        FOR SELECT
        USING (
            organization_id IS NULL
            OR organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
        );
        """
    )
    op.execute(
        """
        CREATE POLICY food_items_tenant_write ON food_items
        FOR INSERT
        WITH CHECK (
            organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
        );
        """
    )
    op.execute(
        """
        CREATE POLICY food_items_tenant_update ON food_items
        FOR UPDATE
        USING (
            organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
        )
        WITH CHECK (
            organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
        );
        """
    )
    op.execute(
        """
        CREATE POLICY food_items_tenant_delete ON food_items
        FOR DELETE
        USING (
            organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
        );
        """
    )

    # Strict tenant isolation on all org-owned tables
    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")
        op.execute(f"DROP POLICY IF EXISTS {table}_tenant_isolation ON {table};")
        op.execute(
            f"""
            CREATE POLICY {table}_tenant_isolation ON {table}
            USING (organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
            WITH CHECK (organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid);
            """
        )

    # Grant permissions to sportscience_app role if present
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'sportscience_app') THEN
                GRANT USAGE ON SCHEMA public TO sportscience_app;
                GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO sportscience_app;
                GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO sportscience_app;
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
