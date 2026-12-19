# Stage 3 — Unified dashboard

## Included
- One `dashboard.html` with all three selectable operating modes.
- Product recipe creation/deletion and shared five-bin assignment.
- Automatic sorting controls and counters.
- Sequential single-kit progress.
- Multi-kitting batch selection, allocation progress, and completion QR display.
- Shared ESP32 status, latest inspection image, physical-bin summary, and classification history.
- Stage 2 backend, classifier, UDP sender, firmware, and camera headers.

## Dashboard integration
The dashboard is served by FastAPI at `/`. It uses the Stage 2 API endpoints and communicates with the ESP32 `/status`, `/cmd`, and `/latest.jpg` endpoints. Before changing mode, the browser fetches the ESP32 status and requires `state` to equal `IDLE`; the backend also checks the submitted state string and rejects a switch while a software operation is running or a capture is being processed.

Important limitation: the backend does not independently poll/authenticate the ESP32 state. The IDLE check for mode switching is performed by the browser, and the backend currently trusts the `machine_state` value submitted by that browser. This is not a tamper-proof safety interlock. The ESP32 firmware's physical state machine remains the final motor/servo controller.

## Validation performed
- Python syntax compilation passed for `server.py`, `classifier.py`, and `sender.py`.
- FastAPI smoke tests passed for `/`, `/api/health`, `/api/config`, `/api/state`, and `/api/session`.
- The mode endpoint rejected a non-IDLE state in a negative test.
- Dashboard JavaScript syntax checked with Node.js.

No Arduino compilation, ESP32 network test, physical machine test, servo calibration, or sorting accuracy validation was performed in this stage.
