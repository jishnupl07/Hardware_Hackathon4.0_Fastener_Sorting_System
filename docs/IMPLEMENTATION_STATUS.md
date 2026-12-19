# Implementation Status

## Current Development Phase

- **Phase:** `INTEGRATION — CAMERA, CLASSIFIER & COMMANDS`
- **Last Updated:** 2026-12-18

## Completed Work

### Stage 1 — Project Foundation
- [x] Base repository structure (`docs/`, `backend/`, `frontend/`, `hardware/`, `data/images/`).
- [x] Permanent architectural rules in `AGENTS.md`.
- [x] Documentation across `docs/`.
- [x] Minimal FastAPI backend (`GET /api/v1/health`, `GET /api/v1/system/info`).
- [x] Responsive React + TypeScript + Vite + plain CSS frontend shell.

### Stage 2 — ESP32-CAM Communication and Image Acquisition
- [x] Raw JPEG image reception API (`POST /api/v1/devices/{device_id}/images` and temporary `POST /capture` compatibility endpoint).
- [x] Device heartbeat and status endpoints with configurable timeout.
- [x] Image storage under `backend/data/images/YYYY/MM/` and serving via `GET /api/v1/images/{image_id}`.
- [x] React **Machine Communication** page and live Dashboard status.

### Integration Task — Camera, Classifier & Acknowledged Command Manager
- [x] Inspected supplied reference files in `Board_Schematic_and_source_files/` (`server.py`, `classifier.py`, `sender.py`, `CameraWebServer_Test.ino`).
- [x] Integrated `server.py` JPEG upload behaviour into existing FastAPI app with `POST /api/v1/devices/esp32-cam/images` (`X-Cycle-ID` and `X-Device-ID` headers) plus temporary `/capture` compatibility endpoint.
- [x] Migrated `classifier.py` HSV metal segmentation + connected-component area logic into modular, FastAPI-independent `backend/app/services/classifier_service.py` (experimental M3/M4 only; uncertain/empty/clipped/near-threshold/ambiguous frames return `UNCERTAIN` -> `BIN_REJECT`).
- [x] Fixed `sender.py` signature mismatch (`send_result(result: dict, esp32_ip: str | None = None)`). UDP sender is **not** used by the production backend.
- [x] Replaced direct UDP control with acknowledged HTTP command manager supporting `PENDING`, `DELIVERED`, `ACKNOWLEDGED`, `FAILED`, duplicate prevention, and dispensing interlock (blocks new `DISPENSE_PERMISSION` until ESP32 firmware reports previous cycle as physically completed).
- [x] Extended central state manager to track device connectivity, cycle ID, machine state, firmware-reported BO motor state, shutter state, chute destination, classification, last image, last command, last acknowledgement, cycle completion status, and faults.
- [x] CSV persistence across all 5 files: `image_metadata.csv`, `classification_history.csv`, `command_history.csv`, `sorting_events.csv`, and `device_events.csv`.
- [x] Added React **Automatic Sorting** page and wired **Machine Monitoring** / **Machine Communication** views to live backend telemetry.
- [x] Updated backend pytest suite covering upload endpoints, classifier interface, dispensing interlock, firmware-reported actuator states, and CSV persistence.

## Unresolved Issues / Pending Hardware Work

- Reference ESP32 firmware (`CameraWebServer_Test.ino`) currently posts to `/capture` and listens on UDP port 4210; firmware updates to poll `/api/v1/devices/{device_id}/commands/next`, post heartbeats, and acknowledge physical cycle completion are intentionally out of scope for this task.
- Experimental M3/M4 HSV area threshold (`1868 px` at `320x240`) is provisional and requires re-calibration on the final camera lighting/enclosure setup.
- M5/M6 classification is not implemented.
- Physical actuator GPIO assignments, servo angles, and motor timings remain `TBD`.
