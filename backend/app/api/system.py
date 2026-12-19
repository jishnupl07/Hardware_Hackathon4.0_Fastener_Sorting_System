from datetime import datetime, timezone

from fastapi import APIRouter

from app.core.config import settings
from app.core.state_manager import state_manager
from app.schemas.system import HealthResponse, SystemInfoResponse

router = APIRouter(prefix="/api/v1", tags=["system"])


def _utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


@router.get("/health", response_model=HealthResponse)
def get_health() -> HealthResponse:
    return HealthResponse(
        app_name=settings.app_name,
        status="ok",
        version=settings.api_version,
        timestamp=_utc_timestamp(),
    )


@router.get("/system/info", response_model=SystemInfoResponse)
def get_system_info() -> SystemInfoResponse:
    any_online = state_manager.has_any_online_device()
    return SystemInfoResponse(
        app_name=settings.app_name,
        api_version=settings.api_version,
        environment=settings.environment,
        development_phase=settings.development_phase,
        host=settings.host,
        port=settings.port,
        storage_backend=settings.storage_backend,
        machine_connected=any_online,
        machine_status="ONLINE" if any_online else "NOT CONNECTED",
        timestamp=_utc_timestamp(),
    )
