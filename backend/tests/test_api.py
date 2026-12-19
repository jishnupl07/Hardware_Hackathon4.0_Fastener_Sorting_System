from datetime import datetime

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint() -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200

    data = response.json()
    assert data["app_name"] == "Intelligent Fastener Sorting and Kitting System"
    assert data["status"] == "ok"
    assert "version" in data
    assert "timestamp" in data
    datetime.fromisoformat(data["timestamp"])


def test_system_info_endpoint() -> None:
    response = client.get("/api/v1/system/info")
    assert response.status_code == 200

    data = response.json()
    assert data["app_name"] == "Intelligent Fastener Sorting and Kitting System"
    assert "development_phase" in data
    assert data["storage_backend"] == "csv"
    assert isinstance(data["machine_connected"], bool)
    assert data["machine_status"] in ("NOT CONNECTED", "ONLINE")
    datetime.fromisoformat(data["timestamp"])
