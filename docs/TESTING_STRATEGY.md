# Testing Strategy

Testing will expand alongside each development stage while keeping the toolchain lightweight.

## 1. Backend Testing

- **Tooling:** `pytest` with FastAPI's `TestClient` (`httpx`).
- **Initial Setup (current):**
  - Verify `GET /api/v1/health` returns `200 OK` with app name, status, version, and ISO timestamp.
  - Verify `GET /api/v1/system/info` returns configuration and `machine_connected: false`.
- **Future Stages:**
  - Unit tests for central state manager (thread/async safety, state transitions).
  - Unit tests for CSV persistence manager (buffered flush, atomic replacement, deduplication, header creation, recovery from malformed lines).
  - API integration tests for products, BOMs, inventory, orders, and kitting allocation logic.

## 2. Frontend Testing

- **Initial Setup (current):**
  - TypeScript type checking (`tsc --noEmit`) and production build check (`vite build`).
  - Live verification that the frontend calls `GET /api/v1/health` and accurately reflects both reachable and unreachable backend states.
  - Responsive layout check on desktop and mobile viewports.
- **Future Stages:**
  - Component/integration tests for critical operator controls (start/pause/stop, BOM validation, live status states).

## 3. Hardware Communication Testing (Future)

- Simulate ESP32-CAM requests/responses using a lightweight mock client before connecting real hardware.
- Verify timeout handling, disconnect detection (`NOT CONNECTED`), reconnect behavior, and command acknowledgement.
- Confirm local motor safety interlocks on the physical machine before running unattended cycles.

## 4. Production Workflow Testing (Future)

- End-to-end dry runs for Automatic Sorting, Sequential Kitting, and Simultaneous Multi-Kitting using mock classifications.
- Verify CSV persistence totals match runtime counters and kit completion records.
- Verify image paths recorded in `classifications.csv` resolve to saved files in `data/images/`.
