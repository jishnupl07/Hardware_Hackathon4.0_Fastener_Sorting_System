# Software Architecture

## 1. High-Level Architecture

The system follows a lightweight, three-layer local-network architecture:

```text
+-----------------------------------+
|  React + TypeScript Web Frontend  |  (Desktop/Mobile browser; future Capacitor Android app)
+-----------------+-----------------+
                  | HTTP / REST (JSON) over localhost or local Wi-Fi
                  v
+-----------------------------------+
|     FastAPI + Uvicorn Backend     |  (Runs on the control laptop)
|  - API Layer (/api/v1/...)        |
|  - Central State Manager (memory) |
|  - Persistence Manager (buffered) |
|  - Future: CV & Workflow Services |
+--------+-----------------+--------+
         |                 |
         | CSV flush       | Local Wi-Fi (future)
         v                 v
+-----------------+  +--------------------+
|   CSV Files     |  |     ESP32-CAM      |
| (csv_files/)    |  | - Camera           |
| & data/images/  |  | - BO Motor Driver  |
+-----------------+  | - 2× Servos        |
                     +--------------------+
```

## 2. Frontend Layer

- Built with **React**, **TypeScript**, **Vite**, and **plain CSS**.
- Designed to be responsive across desktop and mobile viewports from day one.
- Communicates with the backend strictly via the configured `VITE_API_BASE_URL` environment variable.
- Will later be wrapped into an Android application using **Capacitor** without creating a separate frontend codebase.

## 3. Backend Layer

- Built with **Python**, **FastAPI**, and **Uvicorn**.
- Organized into focused directories:
  - `app/api/` — HTTP route handlers (`/api/v1/...`).
  - `app/core/` — Configuration and (later) central state management.
  - `app/models/` — Runtime data models (planned).
  - `app/schemas/` — Pydantic request/response schemas.
  - `app/services/` — Business logic, machine communication, and CV orchestration (planned).
  - `app/storage/csv_files/` — Persistent CSV storage location.
- Configurable host and port (`APP_HOST`, `APP_PORT`) so the backend runs locally during setup and can bind to the LAN interface (`0.0.0.0`) during hardware integration.
- Capable of running independently without any ESP32-CAM hardware attached.

## 4. In-Memory State Management (Planned)

- Runtime operational state will be stored in Python **dictionaries**, **lists**, and **queues** managed by a central state manager in `backend/app/core/`.
- Keeping hot state in memory avoids disk latency during live sorting and kitting cycles and simplifies synchronization across API requests and hardware callbacks.

## 5. CSV Persistence (Planned)

- No SQL or NoSQL database is used.
- A dedicated persistence manager will maintain write buffers/queues and periodically flush new or updated records to CSV files under `backend/app/storage/csv_files/`.
- See [CSV_STORAGE_DESIGN.md](CSV_STORAGE_DESIGN.md) for details on atomic writes, uniqueness, and crash recovery.

## 6. ESP32-CAM Communication (Planned)

- The single ESP32-CAM connects to the laptop over local Wi-Fi.
- The laptop performs computer vision classification and kitting decisions; the ESP32-CAM executes low-level actuator sequences and enforces local motor safety interlocks.
- Communication protocol details (HTTP/WebSocket payloads, timeouts, retry rules) will be finalized during the hardware integration stage.
