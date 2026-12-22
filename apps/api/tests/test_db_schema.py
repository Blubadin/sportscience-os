import uuid
from datetime import date

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.core.database import set_tenant_context
from app.main import app
from app.models import AthleteProfile, FoodItem, Organization, TrainingSession

SEED_NS = uuid.UUID("a4b8f19c-2e57-4c11-9d2a-000000000001")
ORG_A_ID = uuid.uuid5(SEED_NS, "org-a")
ORG_B_ID = uuid.uuid5(SEED_NS, "org-b")
ATH_001_ID = uuid.uuid5(SEED_NS, "ath-001")

EXPECTED_TABLES = {
    "organizations",
    "teams",
    "users",
    "athlete_profiles",
    "athlete_care_assignments",
    "data_consents",
    "athlete_anthropometry",
    "food_items",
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
}


async def test_all_tables_and_pg_trgm_exist(owner_session):
    res = await owner_session.execute(
        text(
            "SELECT tablename FROM pg_tables "
            "WHERE schemaname = 'public'"
        )
    )
    tables = {row[0] for row in res.fetchall()}
    missing = EXPECTED_TABLES - tables
    assert not missing, f"Missing tables: {missing}"

    ext = await owner_session.execute(
        text("SELECT extname FROM pg_extension WHERE extname = 'pg_trgm'")
    )
    assert ext.scalar() == "pg_trgm"


async def test_seed_has_at_least_60_thai_food_items(owner_session):
    res = await owner_session.execute(select(FoodItem))
    items = res.scalars().all()
    assert len(items) >= 60

    # Verify WADA supplement metadata exists
    supplements = [i for i in items if i.source == "SUPPLEMENT"]
    assert len(supplements) >= 3
    assert any(s.supplement_meta and s.supplement_meta.get("certification") for s in supplements)

    # Verify Thai household servings exist
    kaprao = next((i for i in items if "กะเพรา" in i.name_th), None)
    assert kaprao is not None
    assert len(kaprao.household_servings) >= 1


async def test_food_logs_has_three_layer_immutable_columns(owner_session):
    res = await owner_session.execute(
        text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = 'food_logs'"
        )
    )
    cols = {row[0] for row in res.fetchall()}
    assert {"ai_raw_output", "athlete_confirmed_items", "verified_items", "is_clinically_verified"} <= cols


async def test_training_session_srpe_load_generated_column(owner_session):
    session_id = uuid.uuid4()
    ts = TrainingSession(
        id=session_id,
        organization_id=ORG_A_ID,
        athlete_id=ATH_001_ID,
        session_date=date.today(),
        session_type="CONDITIONING",
        duration_min=75,
        rpe_score=8,
        external_source="TEST",
    )
    owner_session.add(ts)
    await owner_session.flush()
    await owner_session.refresh(ts)
    assert ts.srpe_load == 600
    await owner_session.rollback()


async def test_user_role_check_constraint_enforced(owner_session):
    with pytest.raises(IntegrityError):
        await owner_session.execute(
            text(
                "INSERT INTO users (organization_id, email, full_name, role) "
                "VALUES (:org_id, 'badrole@test.local', 'Bad Role', 'INVALID_ROLE')"
            ),
            {"org_id": str(ORG_A_ID)},
        )
        await owner_session.flush()
    await owner_session.rollback()


async def test_rls_blocks_cross_organization_reads(app_session):
    # First confirm app role is NOT a superuser and does NOT bypass RLS
    role_info = await app_session.execute(
        text(
            "SELECT rolsuper, rolbypassrls FROM pg_roles "
            "WHERE rolname = current_user"
        )
    )
    rolsuper, rolbypassrls = role_info.one()
    await app_session.rollback()
    assert rolsuper is False, "RLS tests must not run as superuser"
    assert rolbypassrls is False, "RLS tests must not run with BYPASSRLS"

    # Without tenant context, ZERO tenant-scoped rows are visible
    async with app_session.begin():
        res_unset = await app_session.execute(select(AthleteProfile))
        assert len(res_unset.scalars().all()) == 0

    # When tenant context = Org A, all 5 Org A athlete profiles are visible
    async with app_session.begin():
        await set_tenant_context(app_session, ORG_A_ID)
        res_a = await app_session.execute(select(AthleteProfile))
        athletes_a = res_a.scalars().all()
        assert len(athletes_a) == 5

    # When tenant context = Org B, ZERO Org A athletes are visible
    async with app_session.begin():
        await set_tenant_context(app_session, ORG_B_ID)
        res_b = await app_session.execute(select(AthleteProfile))
        athletes_b = res_b.scalars().all()
        assert len(athletes_b) == 0

        res_orgs = await app_session.execute(select(Organization))
        visible_orgs = res_orgs.scalars().all()
        assert [o.id for o in visible_orgs] == [ORG_B_ID]

        # Global food_items (organization_id IS NULL) remain readable from Org B
        res_foods = await app_session.execute(select(FoodItem))
        assert len(res_foods.scalars().all()) >= 60


async def test_health_endpoint():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["service"] == "sportscience-os-api"
    assert payload["database"] == "connected"
