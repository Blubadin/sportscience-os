from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import CurrentUser, get_tenant_db, require_roles
from app.modules.dashboard import service
from app.modules.dashboard.schemas import DietitianOverviewResponse

router = APIRouter(prefix="/api/v1/dashboard", tags=["Dashboard"])


@router.get("/dietitian/overview", response_model=DietitianOverviewResponse)
async def get_overview(
    current_user: CurrentUser = Depends(
        require_roles("ORG_ADMIN", "SPORTS_DIETITIAN", "SPORTS_SCIENCE_STAFF")
    ),
    session: AsyncSession = Depends(get_tenant_db),
) -> DietitianOverviewResponse:
    return await service.get_dietitian_overview(session, current_user)
