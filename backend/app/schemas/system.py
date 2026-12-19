from pydantic import BaseModel


class HealthResponse(BaseModel):
    app_name: str
    status: str
    version: str
    timestamp: str


class SystemInfoResponse(BaseModel):
    app_name: str
    api_version: str
    environment: str
    development_phase: str
    host: str
    port: int
    storage_backend: str
    machine_connected: bool
    machine_status: str
    timestamp: str
