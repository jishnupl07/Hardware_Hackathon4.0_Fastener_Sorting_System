from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api import devices as devices_module
from app.core.config import Settings
from app.core.state_manager import CentralStateManager
from app.main import app


def _make_valid_jpeg(tag: bytes = b"0") -> bytes:
    header = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    payload = (b"FSS-TEST-" + tag) * 16
    return header + payload + b"\xff\xd9"


@pytest.fixture()
def isolated_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[TestClient, CentralStateManager]:
    test_settings = Settings(
        images_dir=tmp_path / "images",
        csv_dir=tmp_path / "csv_files",
        heartbeat_timeout_seconds=10,
        command_timeout_seconds=10,
        min_image_size_bytes=50,
        max_image_size_bytes=1024 * 1024,
    )
    manager = CentralStateManager(test_settings)
    monkeypatch.setattr(devices_module, "state_manager", manager)
    monkeypatch.setattr(devices_module, "settings", test_settings)
    client = TestClient(app)
    return client, manager


def test_valid_jpeg_upload_and_persistence(isolated_client: tuple[TestClient, CentralStateManager]) -> None:
    client, manager = isolated_client
    jpeg = _make_valid_jpeg(b"A")

    response = client.post(
        "/api/v1/devices/esp32-cam-01/images",
        headers={"Content-Type": "image/jpeg", "X-Cycle-Id": "CYC-001"},
        content=jpeg,
    )
    assert response.status_code == 201
    data = response.json()
    assert data["device_id"] == "esp32-cam-01"
    assert data["cycle_id"] == "CYC-001"
    assert data["size_bytes"] == len(jpeg)

    saved_path = manager.settings.images_dir / data["relative_path"]
    assert saved_path.exists()
    assert saved_path.read_bytes() == jpeg

    with manager.csv.image_metadata_path.open("r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 1
    assert rows[0]["image_id"] == data["image_id"]


def test_esp32_cam_fixed_upload_endpoint_with_headers(
    isolated_client: tuple[TestClient, CentralStateManager],
) -> None:
    client, _ = isolated_client
    jpeg = _make_valid_jpeg(b"E")

    res = client.post(
        "/api/v1/devices/esp32-cam/images",
        headers={
            "Content-Type": "image/jpeg",
            "X-Device-ID": "esp32-cam-01",
            "X-Cycle-ID": "CYC-FIXED-1",
        },
        content=jpeg,
    )
    assert res.status_code == 201
    data = res.json()
    assert data["device_id"] == "esp32-cam-01"
    assert data["cycle_id"] == "CYC-FIXED-1"
    assert data["source_endpoint"] == "/api/v1/devices/esp32-cam/images"


def test_invalid_jpeg_rejection(isolated_client: tuple[TestClient, CentralStateManager]) -> None:
    client, _ = isolated_client

    assert (
        client.post(
            "/api/v1/devices/esp32-cam-01/images",
            headers={"Content-Type": "text/plain", "X-Cycle-Id": "CYC-BAD-1"},
            content=b"not an image" * 10,
        ).status_code
        == 415
    )
    assert (
        client.post(
            "/api/v1/devices/esp32-cam-01/images",
            headers={"Content-Type": "image/jpeg", "X-Cycle-Id": "CYC-BAD-2"},
            content=b"BADDATA" * 20,
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/devices/esp32-cam-01/images",
            headers={"Content-Type": "image/jpeg", "X-Cycle-Id": "CYC-BAD-3"},
            content=b"\xff\xd8\xff\xd9",
        ).status_code
        == 400
    )


def test_missing_device_id_and_missing_cycle_id(
    isolated_client: tuple[TestClient, CentralStateManager],
) -> None:
    client, _ = isolated_client
    jpeg = _make_valid_jpeg(b"B")

    assert (
        client.post(
            "/api/v1/devices/%20/images",
            headers={"Content-Type": "image/jpeg", "X-Cycle-Id": "CYC-DEV-1"},
            content=jpeg,
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/devices/esp32-cam-01/images",
            headers={"Content-Type": "image/jpeg"},
            content=jpeg,
        ).status_code
        == 400
    )


def test_duplicate_upload_prevention(isolated_client: tuple[TestClient, CentralStateManager]) -> None:
    client, _ = isolated_client
    jpeg_1 = _make_valid_jpeg(b"1")
    jpeg_2 = _make_valid_jpeg(b"2")

    assert (
        client.post(
            "/api/v1/devices/esp32-cam-01/images",
            headers={"Content-Type": "image/jpeg", "X-Cycle-Id": "CYC-DUP"},
            content=jpeg_1,
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/devices/esp32-cam-01/images",
            headers={"Content-Type": "image/jpeg", "X-Cycle-Id": "CYC-DUP"},
            content=jpeg_2,
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/v1/devices/esp32-cam-01/images",
            headers={"Content-Type": "image/jpeg", "X-Cycle-Id": "CYC-DUP-2"},
            content=jpeg_1,
        ).status_code
        == 409
    )


def test_heartbeat_updates_and_online_offline_timeout(
    isolated_client: tuple[TestClient, CentralStateManager],
) -> None:
    client, manager = isolated_client

    hb = client.post(
        "/api/v1/devices/esp32-cam-01/heartbeat",
        json={
            "firmware_version": "0.3.0-test",
            "wifi_rssi": -62,
            "camera_initialized": True,
        },
    )
    assert hb.status_code == 200
    assert hb.json()["is_online"] is True

    # Actuator states remain UNKNOWN until firmware explicitly reports them
    ms = client.get("/api/v1/devices/esp32-cam-01/machine-state").json()
    assert ms["bo_motor_state"] == "UNKNOWN"
    assert ms["inspection_shutter_state"] == "UNKNOWN"

    old_ts = (datetime.now(timezone.utc) - timedelta(seconds=30)).isoformat()
    manager.devices["esp32-cam-01"]["last_heartbeat"] = old_ts
    assert client.get("/api/v1/devices/esp32-cam-01/status").json()["is_online"] is False


def test_command_lifecycle_and_dispense_interlock(
    isolated_client: tuple[TestClient, CentralStateManager],
) -> None:
    client, manager = isolated_client

    # Reject unknown command type
    assert (
        client.post(
            "/api/v1/devices/esp32-cam-01/commands",
            json={"command_type": "SPIN_MOTOR"},
        ).status_code
        == 422
    )

    # Create DISPENSE_PERMISSION for cycle 1
    cmd_1 = client.post(
        "/api/v1/devices/esp32-cam-01/commands",
        json={
            "command_type": "DISPENSE_PERMISSION",
            "cycle_id": "CYC-100",
            "classification": "M3",
            "destination_bin": "BIN_M3",
        },
    )
    assert cmd_1.status_code == 201
    cmd_1_id = cmd_1.json()["command_id"]
    assert cmd_1.json()["status"] == "PENDING"

    # Interlock blocks new DISPENSE_PERMISSION until CYC-100 is physically completed
    blocked = client.post(
        "/api/v1/devices/esp32-cam-01/commands",
        json={
            "command_type": "DISPENSE_PERMISSION",
            "cycle_id": "CYC-101",
            "classification": "M4",
            "destination_bin": "BIN_M4",
        },
    )
    assert blocked.status_code == 409

    # Poll next command -> DELIVERED
    delivered = client.get("/api/v1/devices/esp32-cam-01/commands/next")
    assert delivered.status_code == 200
    assert delivered.json()["status"] == "DELIVERED"

    # Actuator state is still UNKNOWN after mere delivery
    assert (
        client.get("/api/v1/devices/esp32-cam-01/machine-state").json()["bo_motor_state"]
        == "UNKNOWN"
    )

    # Duplicate poll blocked while DELIVERED
    assert client.get("/api/v1/devices/esp32-cam-01/commands/next").status_code == 204

    # Acknowledge WITHOUT physical cycle completion -> interlock still active
    ack = client.post(
        f"/api/v1/devices/esp32-cam-01/commands/{cmd_1_id}/ack",
        json={
            "status": "ACKNOWLEDGED",
            "message": "completed",
            "cycle_completed": True,
            "machine_state": "IDLE",
            "bo_motor_state": "STOPPED",
            "inspection_shutter_state": "CLOSED",
            "chute_destination": "BIN_M3",
        },
    )
    assert ack.status_code == 200
    assert ack.json()["status"] == "ACKNOWLEDGED"
    assert ack.json()["cycle_completed"] is True

    # Duplicate ack rejected
    assert (
        client.post(
            f"/api/v1/devices/esp32-cam-01/commands/{cmd_1_id}/ack",
            json={"status": "ACKNOWLEDGED"},
        ).status_code
        == 409
    )

    # Now firmware-reported actuator states are updated and CYC-101 is permitted
    ms = client.get("/api/v1/devices/esp32-cam-01/machine-state").json()
    assert ms["bo_motor_state"] == "STOPPED"
    assert ms["inspection_shutter_state"] == "CLOSED"
    assert ms["chute_destination"] == "BIN_M3"

    cmd_2 = client.post(
        "/api/v1/devices/esp32-cam-01/commands",
        json={
            "command_type": "DISPENSE_PERMISSION",
            "cycle_id": "CYC-101",
            "classification": "M4",
            "destination_bin": "BIN_M4",
        },
    )
    assert cmd_2.status_code == 201

    # Verify sorting_events.csv recorded physical completion
    with manager.csv.sorting_events_path.open("r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert any(r["outcome"] == "CYCLE_COMPLETED" and r["reported_by_firmware"] == "true" for r in rows)


def test_compat_capture_endpoint(isolated_client: tuple[TestClient, CentralStateManager]) -> None:
    client, _ = isolated_client
    jpeg = _make_valid_jpeg(b"C")

    res = client.post("/capture", headers={"Content-Type": "image/jpeg"}, content=jpeg)
    assert res.status_code == 201
    assert res.json()["source_endpoint"] == "/capture"


def test_classify_endpoint_interface_with_uncertain_blank_image(
    isolated_client: tuple[TestClient, CentralStateManager],
) -> None:
    cv2 = pytest.importorskip("cv2")
    np = pytest.importorskip("numpy")
    client, manager = isolated_client

    # Create a real blank dark 320x240 JPEG (no nut -> UNCERTAIN -> BIN_REJECT)
    blank = np.zeros((240, 320, 3), dtype=np.uint8)
    ok, buf = cv2.imencode(".jpg", blank)
    assert ok
    jpeg_bytes = buf.tobytes()

    upload = client.post(
        "/api/v1/devices/esp32-cam/images",
        headers={
            "Content-Type": "image/jpeg",
            "X-Device-ID": "esp32-cam-01",
            "X-Cycle-ID": "CYC-CLS-1",
        },
        content=jpeg_bytes,
    )
    assert upload.status_code == 201
    image_id = upload.json()["image_id"]

    cls_res = client.post(f"/api/v1/devices/esp32-cam-01/images/{image_id}/classify")
    assert cls_res.status_code == 200
    data = cls_res.json()
    assert data["cycle_id"] == "CYC-CLS-1"
    assert data["image_id"] == image_id
    assert data["classification"] == "UNCERTAIN"
    assert data["destination_bin"] == "BIN_REJECT"
    assert data["classification_status"] == "NO_NUT_DETECTED"
    assert isinstance(data["processing_time"], float)

    # Verify classification_history.csv persistence
    with manager.csv.classification_history_path.open("r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 1
    assert rows[0]["classification"] == "UNCERTAIN"
    assert rows[0]["destination_bin"] == "BIN_REJECT"
