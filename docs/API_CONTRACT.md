# API Contract

## 1. Communication Principles

- **Base URL prefix:** `/api/v1`
- **Format:** JSON over HTTP (`application/json`), except raw JPEG image upload (`image/jpeg`).
- **Timestamps:** ISO 8601 UTC strings.
- **CORS:** Configured via `CORS_ORIGINS` environment variable.
- **No fabricated state:** Endpoints report real backend and ESP32-CAM state.
- **Safety:** An `online` device state only indicates recent communication — not physical safety or actuator readiness.

## 2. System Endpoints

### `GET /api/v1/health`

```json
{
  "app_name": "Intelligent Fastener Sorting and Kitting System",
  "status": "ok",
  "version": "0.2.0",
  "timestamp": "2026-12-18T17:30:00.000000+00:00"
}
```

### `GET /api/v1/system/info`

Returns configuration and real device connectivity (`machine_connected` is `true` only if at least one device has sent a heartbeat within `HEARTBEAT_TIMEOUT_SECONDS`).

```json
{
  "app_name": "Intelligent Fastener Sorting and Kitting System",
  "api_version": "0.2.0",
  "environment": "development",
  "development_phase": "STAGE 2 — DEVICE COMMUNICATION",
  "host": "127.0.0.1",
  "port": 8000,
  "storage_backend": "csv",
  "machine_connected": false,
  "machine_status": "NOT CONNECTED",
  "timestamp": "2026-12-18T17:30:00.000000+00:00"
}
```

## 3. Image Reception Endpoints (Stage 2)

### `POST /api/v1/devices/{device_id}/images`

Accepts a raw JPEG body from the ESP32-CAM.

- **Required Headers:**
  - `Content-Type: image/jpeg`
  - `X-Cycle-Id: <cycle-id>`
- **Validation:**
  - Valid `device_id` and `cycle_id` (`400 Bad Request` if missing/invalid).
  - Content type must be `image/jpeg` or `image/jpg` (`415 Unsupported Media Type`).
  - Size between `MIN_IMAGE_SIZE_BYTES` and `MAX_IMAGE_SIZE_BYTES` (`400` / `413`).
  - JPEG SOI (`0xFF 0xD8`) and EOI (`0xFF 0xD9`) markers (`400`).
  - Duplicate `(device_id, cycle_id)` or `(device_id, sha256)` rejected (`409 Conflict`).
- **Storage:** Original bytes written unmodified to `backend/data/images/YYYY/MM/{image_id}.jpg`; metadata persisted to `image_metadata.csv`.

**Response (`201 Created`):**

```json
{
  "image_id": "IMG-20261218-A1B2C3D4",
  "device_id": "esp32-cam-01",
  "cycle_id": "CYC-001",
  "relative_path": "2026/12/IMG-20261218-A1B2C3D4.jpg",
  "image_url": "/api/v1/images/IMG-20261218-A1B2C3D4",
  "content_type": "image/jpeg",
  "size_bytes": 18432,
  "sha256": "...",
  "source_endpoint": "/api/v1/devices/esp32-cam-01/images",
  "received_at": "2026-12-18T17:30:05.000000+00:00"
}
```

### `GET /api/v1/devices/{device_id}/images?limit=25`

Lists recent uploaded image metadata (newest first).

### `GET /api/v1/images/{image_id}`

Serves the original JPEG file (`image/jpeg`) for preview in the frontend UI.

### `POST /capture` (Temporary Compatibility Endpoint)

Temporary route for legacy ESP32-CAM test firmware. Accepts raw JPEG bytes, reads optional `X-Device-Id` (defaults to `DEFAULT_DEVICE_ID`) and `X-Cycle-Id` (auto-generates `compat-<timestamp>` if omitted), and delegates to the same validation and persistence pipeline.

## 4. Device Heartbeat & Status Endpoints (Stage 2)

### `POST /api/v1/devices/{device_id}/heartbeat`

**Request:**

```json
{
  "firmware_version": "0.2.0",
  "wifi_rssi": -61,
  "camera_initialized": true,
  "last_error": null
}
```

**Response (`200 OK`):** Same schema as `GET /api/v1/devices/{device_id}/status`.

### `GET /api/v1/devices/{device_id}/status`

```json
{
  "device_id": "esp32-cam-01",
  "connection_state": "online",
  "is_online": true,
  "last_heartbeat": "2026-12-18T17:30:00.000000+00:00",
  "heartbeat_timeout_seconds": 15,
  "firmware_version": "0.2.0",
  "wifi_rssi": -61,
  "camera_initialized": true,
  "last_image_upload": "2026-12-18T17:30:05.000000+00:00",
  "last_error": null,
  "images_count": 1,
  "safety_note": "Online status means the device communicated recently. It does not imply the machine is physically safe or operational."
}
```

### `GET /api/v1/devices`

Lists all known devices and their current computed connection status.

### `GET /api/v1/devices/{device_id}/events?limit=25`

Lists recent communication events for the device.

## 5. Command Delivery Endpoints (Stage 2 — Test Commands Only)

Only harmless test commands are allowed: `PING` and `CAPTURE_TEST`. No motor or servo commands are exposed.

### `POST /api/v1/devices/{device_id}/commands`

**Request:**

```json
{
  "command_type": "CAPTURE_TEST",
  "payload": {}
}
```

**Response (`201 Created`):**

```json
{
  "command_id": "CMD-20261218-1234ABCD",
  "device_id": "esp32-cam-01",
  "command_type": "CAPTURE_TEST",
  "payload": {},
  "status": "pending",
  "delivery_attempts": 0,
  "created_at": "2026-12-18T17:30:10.000000+00:00",
  "delivered_at": null,
  "acknowledged_at": null,
  "ack_message": null,
  "result_image_id": null
}
```

### `GET /api/v1/devices/{device_id}/commands?limit=25`

Lists command history for the device (newest first).

### `GET /api/v1/devices/{device_id}/commands/next`

- Returns the next `pending` command and marks it `delivered` (`200 OK`).
- Returns `204 No Content` if no command is pending or if another command for the same device is currently `delivered` (single active delivery attempt).
- Delivered commands exceeding `COMMAND_TIMEOUT_SECONDS` without acknowledgement transition to `failed`.

### `POST /api/v1/devices/{device_id}/commands/{command_id}/ack`

**Request:**

```json
{
  "status": "acknowledged",
  "message": "Captured and uploaded image",
  "result_image_id": "IMG-20261218-A1B2C3D4"
}
```

- Returns `200 OK` with updated command record.
- Returns `409 Conflict` if the command is still `pending` or already finalized (`acknowledged` / `failed`).
- Returns `404 Not Found` if unknown or mismatched `device_id`.

## 6. Planned Endpoint Groups (Future Stages)

- `/api/v1/sorting/...`
- `/api/v1/products/...`
- `/api/v1/kitting/...`
- `/api/v1/inventory/...`
- `/api/v1/classifications/...`
- `/api/v1/orders/...`
- `/api/v1/notifications/...`
