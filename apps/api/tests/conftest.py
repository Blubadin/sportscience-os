import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.database import app_engine, engine
from app.main import app


@pytest_asyncio.fixture(autouse=True)
async def dispose_global_engines():
    """Dispose module-level asyncpg pools per test loop to avoid cross-loop errors."""
    yield
    await engine.dispose()
    await app_engine.dispose()


@pytest.fixture(autouse=True)
def ai_enabled_for_tests(monkeypatch):
    """AI ships switched off, and one test run makes more calls than a daily quota."""
    monkeypatch.setattr(settings, "ai_photo_enabled", True)
    monkeypatch.setattr(settings, "ai_daily_limit_per_athlete", 100_000)
    monkeypatch.setattr(settings, "ai_daily_limit_per_org", 100_000)


@pytest_asyncio.fixture
async def owner_session() -> AsyncSession:
    test_engine = create_async_engine(settings.database_url, echo=False)
    session_factory = async_sessionmaker(
        bind=test_engine, class_=AsyncSession, expire_on_commit=False
    )
    async with session_factory() as session:
        yield session
    await test_engine.dispose()


@pytest_asyncio.fixture
async def app_session() -> AsyncSession:
    """Non-superuser NOBYPASSRLS session for verifying PostgreSQL RLS isolation."""
    test_engine = create_async_engine(settings.database_url_app, echo=False)
    session_factory = async_sessionmaker(
        bind=test_engine, class_=AsyncSession, expire_on_commit=False
    )
    async with session_factory() as session:
        yield session
    await test_engine.dispose()


@pytest_asyncio.fixture
async def api_client() -> AsyncClient:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
