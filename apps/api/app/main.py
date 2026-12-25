from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.core.config import settings
from app.core.database import app_engine, engine
from app.modules.ai_intelligence.router import router as ai_router
from app.modules.athletes.router import router as athletes_router
from app.modules.communication.router import router as communication_router
from app.modules.communication.ws_manager import ws_manager
from app.modules.dashboard.router import router as dashboard_router
from app.modules.gamification.router import router as gamification_router
from app.modules.iam.router import router as iam_router
from app.modules.nutrition.plan_router import router as plan_router
from app.modules.nutrition.router import router as nutrition_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield
    await ws_manager.close()
    await engine.dispose()
    await app_engine.dispose()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Modular Sports Science & Athlete Nutrition Intelligence Platform",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(iam_router)
app.include_router(athletes_router)
app.include_router(dashboard_router)
app.include_router(nutrition_router)
app.include_router(plan_router)
app.include_router(communication_router)
app.include_router(gamification_router)
app.include_router(ai_router)


@app.get("/health", tags=["System"])
async def health_check() -> dict[str, Any]:
    db_status = "unknown"
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
            db_status = "connected"
    except Exception:
        db_status = "disconnected"

    return {
        "status": "ok" if db_status == "connected" else "degraded",
        "service": "sportscience-os-api",
        "version": settings.app_version,
        "environment": settings.app_env,
        "ai_provider": settings.ai_provider,
        "database": db_status,
    }
