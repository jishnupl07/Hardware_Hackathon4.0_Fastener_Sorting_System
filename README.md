# NutPack / NutSorter Unified — Team 41 (PS09, Trial 4.1)

An integrated **M3 / M4 fastener sorting and kitting machine** combining a custom mechanical frame, a dual-layer Rear Carrier PCB (**Rev F**), **AI-Thinker ESP32-CAM** unified firmware, a **FastAPI + OpenCV** backend, and a single-page **web dashboard** supporting three operating modes: **Automatic Sorting (`AUTO`)**, **Sequential Single-Kit (`SEQUENTIAL`)**, and **Multi-Product Batch Kitting (`MULTI`)**.

> **Status note:** This repository reflects **Stage 4** integration plus the **UDP ACK deadlock hotfix**. The backend, OpenCV classifier, UDP sender, and web dashboard have been syntax-checked and smoke-tested in software. Physical ESP32-CAM flashing, motor/servo calibration, and live hardware validation must be completed on the bench (see [Bench Commissioning & Safety Checklist](#bench-commissioning--safety-checklist)).

---

## Team Photo

![Team Photo](docs/images/team-photo.jpg)

**Team of Computer Science Department from SSN College of Engineering.**

---

## Build Photos

| Build Photo 1 | Build Photo 2 |
| :---: | :---: |
| ![Build Photo 1](docs/images/build-01.jpg) | ![Build Photo 2](docs/images/build-02.jpg) |

| Build Photo 3 | Build Photo 4 |
| :---: | :---: |
| ![Build Photo 3](docs/images/build-03.jpg) | ![Build Photo 4](docs/images/build-04.jpg) |

---

## PCB

![PCB](docs/images/pcb.jpg)

---

## FirmGen Workflow

**Demo Video:** [Watch the FirmGen Walkthrough on YouTube](https://youtu.be/ET80Mbdaw3A?si=XnZOAkw5EtUc4WxR)

Below is the step-by-step workflow used with **FirmGen** to inspect our hardware connections, plan firmware modules, visualize the firmware topology, and verify in the emulator for the `Team41FSS` ESP32 project.

### Step 1: Verify Documented Board Connections

![FirmGen Step 1 — Reading Board Connections](docs/images/firmgen-01-connections.png)

FirmGen reads the uploaded project sources (13 files under `sources/`) and extracts the documented ESP32-CAM connections—mapping the BO motor driver `PWMA` (`GPIO12`), gate servo (`GPIO13`), chute servo (`GPIO14`), existing AI-Thinker camera pins, and driver `STBY` / `AIN1` fixed to `3.3 V`. This ensures the generated test program matches the Rev F carrier PCB wiring before any code is written.

### Step 2: Select Existing Firmware Project & Plan Changes

![FirmGen Step 2 — Selecting Project and Planning](docs/images/firmgen-02-planning.png)

After prompting FirmGen with the test goal, we select the existing `cam_comm_test` project. FirmGen enters the **Planning** stage, inspecting key firmware files (`sorter_platform.h`, `sorter_platform.c`, `overview.md`, `app.c`, `board.h`, `app_config.h`) to map out the implementation before moving to **Coding**, **Building**, **Flashing**, and **Monitoring**.

### Step 3: Inspect Auto-Generated Firmware Topology

![FirmGen Step 3 — Firmware Topology Graph](docs/images/firmgen-03-topology.png)

FirmGen analyzes the project sources (19 files) and builds an interactive **Firmware topology** node graph connecting `Boot / app_main`, `MOTOR GPIO (GPIO 12)`, `WIFI`, `Task sorter_network`, and `Storage Manager`. Selecting any node opens its properties, ports, and runtime metadata in the right-hand inspector.

### Step 4: Preview & Test in the Emulator View

![FirmGen Step 4 — ESP32 Emulator View](docs/images/firmgen-04-emulator.png)

Before flashing physical hardware, FirmGen's **Emulator** tab provides an interactive `ESP32-DevKitC` stand-in (since the emulator does not include an `ESP32_CAM` model directly) with live **Output**, **Signals**, **Tests**, and **Registers** panels. We confirm the target project (`Use cam_comm_test`) and prepare firmware checks alongside the generated task list.

### Step 5: Live Integration on the Bench

![FirmGen Step 5 — Using FirmGen on the Laptop](docs/images/firmgen-05-working.jpg)

Running FirmGen on the laptop during build/integration lets the team iterate quickly on firmware tasks, inspect generated files alongside the physical PCB and chassis assembly, and coordinate testing across hardware and software.

---

## Table of Contents

1. [Team Photo](#team-photo)
2. [Build Photos](#build-photos)
3. [PCB](#pcb)
4. [FirmGen Workflow](#firmgen-workflow)
5. [System Overview](#system-overview)
6. [Mechanical Architecture (CAD Renders)](#mechanical-architecture-cad-renders)
7. [Electrical Architecture & Carrier PCB (Rev F)](#electrical-architecture--carrier-pcb-rev-f)
8. [Software & Control Architecture](#software--control-architecture)
9. [Repository Structure](#repository-structure)
10. [Quick Start — Backend & Dashboard](#quick-start--backend--dashboard)
11. [Firmware Setup & Flashing (ESP32-CAM)](#firmware-setup--flashing-esp32-cam)
12. [Operating Modes & Five-Bin Setup](#operating-modes--five-bin-setup)
13. [API & Communication Protocol](#api--communication-protocol)
14. [Vision Classifier Calibration (M3 / M4)](#vision-classifier-calibration-m3--m4)
15. [Bench Commissioning & Safety Checklist](#bench-commissioning--safety-checklist)
16. [Troubleshooting](#troubleshooting)
17. [Bugs / Failures](#bugs--failures)
18. [Known Limitations](#known-limitations)
19. [Further Documentation](#further-documentation)

---

## System Overview

The system operates as a closed-loop software/hardware cycle where the **laptop** handles computer vision and mode-specific business logic, while the **ESP32-CAM** executes one validated physical cycle at a time:

```text
Close Shutter -> Dispense (DC Motor) -> Stop Motor & Settle -> Capture RGB565 & Convert to JPEG
  -> HTTP POST /capture -> OpenCV M3/M4 Classify -> HTTP 200 (Immediate Return)
  -> Background UDP Result (Port 4210) -> ESP32 Sends ACK:<cycle_id>
  -> Align Chute Servo -> Open Shutter -> Release -> Close Shutter -> Confirm -> Next Cycle
```

### Key Features
- **Three unified modes in one dashboard:** `AUTO`, `SEQUENTIAL`, and `MULTI` (up to 200 kits per batch with earliest-created-kit allocation and automatic QR label generation).
- **Shared five-bin mapping:** Zero-based physical bin indices `0–4` (Physical Bins 1–5) mapped across `feed_bin`, `M3`, `M4`, `reject`, and `overflow`.
- **Reliable UDP delivery with deadlock fix:** `/capture` returns HTTP `200` *before* awaiting `ACK:<cycle_id>` in a FastAPI background task, so the ESP32-CAM never deadlocks inside `HTTPClient.POST`.
- **Guarded mode switching:** The backend requires a fresh (≤ 3 s) `IDLE` machine-state report from the dashboard, no active physical cycle, and no `RUNNING` operation before switching modes.
- **Persistent state:** Products, bin configuration, active sessions/batches, and the last 500 history records are atomically persisted to `nut_sorter_data.json`.

---

## Mechanical Architecture (CAD Renders)

All mechanical renders for the **Trial 4.1** frame are stored in `docs/images/`.

### Full Machine Overview

![NutPack Trial 4.1 CAD Overview](docs/images/fig1-cad-overview.png)
*Figure 1 (`fig1-cad-overview.png`): Full isometric CAD overview showing the top pyramidal hopper, rotary feeding disc, ESP32-CAM inspection mount, sliding shutter deck, vertical drop-tube collar, angled pivoting chute, rear electronics carrier panel, and the semicircular array of five removable sorting bins.*

### Removable Five-Bin Array

![Removable five-bin semicircular array](docs/images/fig2-removable-bins.png)
*Figure 2 (`fig2-removable-bins.png`): Five removable sorting bins with flat wooden bases arranged along the sweep arc of the pivoting chute. In software these map to zero-based indices `0–4` (displayed as Physical Bins `1–5`).*

### Rear Electronics Access & Drop-Tube Assembly

| Rear Access Panel | Drop-Tube & Sliding Shutter |
| :---: | :---: |
| ![Rear access panel with electronics carrier](docs/images/fig3a-rear-access.png) | ![Drop tube and sliding shutter deck](docs/images/fig3b-drop-tube.png) |
| *Figure 3a (`fig3a-rear-access.png`): Rear-quarter view of the upper frame showing the removable rear carrier PCB panel holding the three LM2596 buck converter modules, power/switch cutouts, and motor driver bay.* | *Figure 3b (`fig3b-drop-tube.png`): Detail of the sliding shutter gate paddle, circular release aperture, square drop-tube collar, and angled sorting chute channel.* |

### Feeder Deck, Motor Mount & Hopper Throat

| Motor Mounted Below Deck | Rotary Feeding Disc | Hopper & Throat |
| :---: | :---: | :---: |
| ![Motor mounted below upper deck](docs/images/fig4a-motor-below-deck.png) | ![Rotary feeding disc and inspection ring](docs/images/fig4b-feeding-disc.png) | ![Hopper and rectangular throat](docs/images/fig4c-hopper-throat.png) |
| *Figure 4a (`fig4a-motor-below-deck.png`): Underside of the upper feeder deck showing the geared DC motor driving the rotary singulation disc shaft, mounting slots, and drop opening.* | *Figure 4b (`fig4b-feeding-disc.png`): Top view of the hopper throat feeding onto the notched rotary disc, front inspection camera plate, and lower inspection ring platform.* | *Figure 4c (`fig4c-hopper-throat.png`): Isolated view of the pyramidal hopper and rectangular throat assembly that meters fasteners onto the feeding disc.* |

---

## Electrical Architecture & Carrier PCB (Rev F)

The custom rear carrier PCB (**TEAM 41 / PS09 — Trial 4.1 / Rear PCB / Rev F**, designed in KiCad 10.0.8) distributes power from a single **24 V DC** input jack through three isolated LM2596 buck converters to the ESP32-CAM, servos, and DC motor driver.

### Schematic (Rev F — Bench Draft)

![Rev F Rear Carrier PCB Schematic](docs/images/drawing-e1-schematic-rev-f.png)
*Drawing E1 (`drawing-e1-schematic-rev-f.png`): Complete Rev F schematic (`Trial41_F.kicad_sch`). Verify LM2596 input/output ratings, jack polarity, and motor voltage before powering loads. `J1–J7` are wire pads; `J2` receives `3V3` logic power from the ESP32-CAM board.*

### PCB Layout & Copper Layers

![Rear PCB Layout and Silkscreen](docs/images/drawing-e2-pcb-layout.png)
*Drawing E2 (`drawing-e2-pcb-layout.png`): Rear-view component layout and pad map (`U1–U3` LM2596 modules, `U4` GM010 / TB6612FNG driver, `J1–J7` wire pads).*

| Front Copper (`F.Cu`) | Rear Copper (`B.Cu`) |
| :---: | :---: |
| ![Front copper layer](docs/images/drawing-e3-front-copper.png) | ![Rear copper layer](docs/images/drawing-e4-rear-copper.png) |
| *Drawing E3 (`drawing-e3-front-copper.png`): Front copper layer with ground pour and signal/power routing.* | *Drawing E4 (`drawing-e4-rear-copper.png`): Rear copper layer with ground pour and power distribution traces.* |

### Power Rails & Modules

| Ref | Component | Output / Role | Notes |
| :---: | :--- | :--- | :--- |
| `J1` | DC Panel Jack Leads | `24V` / `GND` input | Feed 24 V **only** to `U1–U3` inputs; verify polarity before power-on. |
| `U1` | LM2596 Buck Module | `CAM_5V` (5.0 V) | Dedicated supply for AI-Thinker ESP32-CAM (`J2` pin 1). |
| `U2` | LM2596 Buck Module | `SERVO_5V` (5.0 V) | Dedicated supply for shutter (`J4`) and chute (`J5`) servos. |
| `U3` | LM2596 Buck Module | `MOTOR_VM` (verify) | Set according to installed DC motor rated voltage before connecting `U4`. |
| `U4` | TB6612FNG (`GM010`) | Disc Motor Driver | Fixed direction (`AIN1 = 3V3`, `AIN2 = GND`, `STBY = 3V3`, `PWMA = IO12`). Leave `BO1`/`BO2` open. |

### ESP32-CAM Pin & Connector Map (`J2`–`J7`)

| PCB Pad / Header | ESP32-CAM Pin | Signal | Function / Firmware Mapping |
| :---: | :---: | :---: | :--- |
| `J2` pin 1 | `5V` | `CAM_5V` | 5.0 V power in from `U1` |
| `J2` pin 2 | `GND` | `GND` | Common ground |
| `J2` pin 3 | `3V3` | `LOGIC` | 3.3 V logic reference **from** ESP32-CAM to `U4` (`VCC`, `AIN1`, `STBY`) |
| `J2` pin 4 / `J4` pin 3 | `GPIO13` | `SHUTTER` | Shutter/gate servo PWM (`CH_GATE = 2`, 50 Hz, timer 1) |
| `J2` pin 5 / `J5` pin 3 | `GPIO14` | `CHUTE` | Chute servo PWM (`CH_CHUTE = 3`, 50 Hz, timer 1) |
| `J2` pin 6 / `U4` pin 1 | `GPIO12` | `DRIVE` | Motor PWM (`CH_MOTOR = 4`, 20 kHz, timer 2) — **strapping pin, keep LOW at boot** |
| `J2` pin 7 / `J6` pin 1 | `GPIO2` | `PICKUP` | Optional pickup switch (`NO`/`COM`, `INPUT_PULLUP` — *reserved; not yet read in Stage 4 firmware*) |
| `J2` pin 8 / `J7` pin 1 | `GPIO15` | `DROP` | Optional discharge switch (`NO`/`COM`, `INPUT_PULLUP` — *reserved; not yet read in Stage 4 firmware*) |
| `J3` pins 1–2 | — | `MA` / `MB` | Disc DC motor leads (clockwise from above) |

> **Hardware note from Rev F schematic:** Remove the microSD card when using `GPIO2` and `GPIO15` as switch inputs, and verify the board still boots cleanly with each switch held closed.

---

## Software & Control Architecture

```mermaid
flowchart LR
    subgraph Hardware["ESP32-CAM + Carrier PCB (Rev F)"]
        CAM["OV2640/Camera (RGB565 QVGA)"]
        FSM["Physical State Machine\n(CLOSE -> DISPENSE -> CAPTURE -> ALIGN -> RELEASE)"]
        DRV["Motor (GPIO12) & Servos (GPIO13/14)"]
    end

    subgraph Laptop["Laptop Backend (FastAPI :8000)"]
        API["server.py\n(REST API + State Interlock)"]
        CV["classifier.py\n(OpenCV Lab + Convex Hull)"]
        UDP["sender.py\n(UDP Port 4210 + ACK/Retry)"]
        DATA["nut_sorter_data.json\n+ captured_images/ + static/qr/"]
    end

    UI["dashboard.html\n(Single-Page Web UI)"]

    FSM -->|"POST /capture\n(JPEG + X-Cycle-ID)"| API
    API --> CV
    CV --> API
    API -->|"HTTP 200 (Immediate)"| FSM
    API -->|"Background Task\nUDP JSON"| UDP
    UDP -->|"Result Packet :4210"| FSM
    FSM -->|"ACK:<cycle_id>"| UDP
    API <--> DATA
    UI <-->|"REST /api/*"| API
    UI <-->|"GET /status, /latest.jpg\n/cmd?c=..."| FSM
    FSM --> DRV
    CAM --> FSM
```

---

## Repository Structure

| Path | Description |
| :--- | :--- |
| `server.py` | Main FastAPI backend serving `/`, `/api/*`, and `/capture` (with non-blocking background UDP delivery). |
| `classifier.py` | OpenCV M3/M4 classifier using CIELAB `b`-channel segmentation and convex-hull equivalent diameter. |
| `sender.py` | Reliable UDP sender targeting ESP32 port `4210` with `ACK:<cycle_id>` verification and up to 4 retries. |
| `dashboard.html` | Unified single-page web UI for `AUTO`, `SEQUENTIAL`, and `MULTI` modes, bin setup, products, and live status. |
| `requirements.txt` | Python dependencies (`fastapi`, `uvicorn[standard]`, `opencv-python`, `numpy`, `qrcode[pil]`). |
| `firmware/NutSorter_Unified/NutSorter_Unified.ino` | Unified ESP32-CAM Arduino sketch (state machine, non-blocking servo ramping, web API, UDP handler). |
| `firmware/NutSorter_Unified/board_config.h` | Camera model selection (`CAMERA_MODEL_AI_THINKER` enabled by default). |
| `firmware/NutSorter_Unified/camera_pins.h` | Standard pin definitions for supported ESP32 camera modules. |
| `docs/images/` | All 11 mechanical CAD renders (`fig1`–`fig4c`) and PCB/schematic drawings (`drawing-e1`–`drawing-e4`). |
| `captured_images/` | Runtime folder storing raw JPEG inspection frames uploaded to `/capture`. |
| `static/qr/` | Runtime folder storing generated QR label PNGs for completed multi-kitting kits. |
| `logs/` | Runtime logs directory. |
| `nut_sorter_data.json` | Auto-created persistent JSON store for products, bin config, sessions, batches, and history. |
| `COMMUNICATION_PROTOCOL.md` | Protocol v1 specification for HTTP upload, UDP result JSON, ACK/retry, and mode-switch interlock. |
| `STAGE3_NOTES.md` | Stage 3 unified dashboard notes and software validation summary. |
| `STAGE4_INTEGRATION_NOTES.md` | Stage 4 integration changes, verification scope, and unverified hardware items. |
| `UDP_HOTFIX_NOTES.md` | Root cause and fix for the synchronous `HTTPClient.POST` vs. UDP ACK deadlock. |
| `old_server.py`, `classifier_old.py`, `index_old.html` | Legacy reference files retained from earlier iterations (not used by `server.py`). |

---

## Quick Start — Backend & Dashboard

### Prerequisites
- **Python 3.10+**
- Laptop and ESP32-CAM connected to the same trusted local Wi-Fi network.

### 1. Create a Virtual Environment & Install Dependencies

**Windows (PowerShell):**
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Start the Backend

```bash
python server.py
```

The backend listens on `http://0.0.0.0:8000`:
- **Dashboard:** `http://localhost:8000/` (or `http://<laptop-lan-ip>:8000/`)
- **Health check:** `GET http://localhost:8000/api/health`

---

## Firmware Setup & Flashing (ESP32-CAM)

1. Open [NutSorter_Unified.ino](file:///c:/Users/lavan/Desktop/FSS_SOFTWARE/firmware/NutSorter_Unified/NutSorter_Unified.ino) in **Arduino IDE** with `board_config.h` and `camera_pins.h` in the same folder.
2. **Board settings:**
   - Select **AI Thinker ESP32-CAM** (or ESP32 Wrover Module with PSRAM enabled).
   - Select a **partition scheme with at least 3 MB APP space** (e.g., *Huge APP*).
   - Confirm `CAMERA_MODEL_AI_THINKER` is uncommented in [board_config.h](file:///c:/Users/lavan/Desktop/FSS_SOFTWARE/firmware/NutSorter_Unified/board_config.h).
3. **Update network configuration** at the top of `NutSorter_Unified.ino` (lines 16–19) before flashing:
   ```cpp
   const char *WIFI_SSID  = "<YOUR_WIFI_SSID>";
   const char *WIFI_PASS  = "<YOUR_WIFI_PASSWORD>";
   const char *SERVER_URL = "http://<LAPTOP_LAN_IP>:8000/capture";
   const uint16_t UDP_PORT = 4210;
   ```
   *(Make sure to replace the existing placeholder values with your own network credentials and laptop IP.)*
4. **Flash & verify Serial output (`115200` baud):**
   - Note the printed `ESP32 IP: x.x.x.x` address and enter it in the web dashboard.
   - Verify the camera initializes as `RGB565 QVGA, PSRAM=yes`.
   - Serial bench shortcuts: `o` = single cycle, `c` = continuous mode, `x` = stop/fault.

### Default Calibration Constants in Firmware

| Constant | Default | Description |
| :--- | :---: | :--- |
| `GATE_OPEN_US` | `2000` | Shutter servo open pulse width (180°). |
| `GATE_CLOSED_US` | `1444` | Shutter servo closed pulse width (80°). |
| `BIN_US[5]` | `{900, 1200, 1500, 1800, 2100}` | Chute servo pulse widths for bins `0–4`. |
| `MOTOR_DUTY` | `60` (`0–255`) | Initial low PWM (~23.5% duty) for slow rotary-disc dispensing. |
| `DISPENSE_MS` | `1200` ms | Timed motor run duration per cycle. |
| `STOP_SETTLE_MS` | `500` ms | Settle time after stopping motor before capture. |
| `RELEASE_MS` | `800` ms | Shutter open duration to drop fastener. |
| `NEXT_GAP_MS` | `500` ms | Delay in `CONFIRM` before starting the next cycle. |
| `CLASS_TIMEOUT_MS` | `10000` ms | Timeout in `WAIT_CLASS` before entering `FAULT`. |
| `MAX_EMPTY` | `30` | Consecutive `NONE` cycles before stopping continuous mode. |
| `SERVO_STEP_US` / `INTERVAL` | `20` µs / `20` ms | Non-blocking gradual servo ramping rate. |

---

## Operating Modes & Five-Bin Setup

### Five-Bin Configuration
All five physical bins must be assigned distinct zero-based indices (`0–4`) via `PUT /api/config` or the dashboard:

| Role | Default Index | Physical Bin | Purpose |
| :--- | :---: | :---: | :--- |
| `feed_bin` | `0` | Bin 1 | Manual storage designation (not controlled by ESP32). |
| `M3` | `1` | Bin 2 | Sorted/allocated M3 nuts. |
| `M4` | `2` | Bin 3 | Sorted/allocated M4 nuts. |
| `reject` | `3` | Bin 4 | `UNKNOWN` (multiple/ambiguous/clipped) and `NONE` outcomes. |
| `overflow` | `4` | Bin 5 | Fasteners detected beyond a kit or batch requirement. |

### Mode Identifiers

| Mode | Description | Stop Behavior |
| :--- | :--- | :--- |
| `AUTO` | Continuous sorting of M3 and M4 nuts into their configured bins; `UNKNOWN`/`NONE` go to Reject. | Manual stop or `MAX_EMPTY` reached. |
| `SEQUENTIAL` | Tracks a single selected product kit (`M3` and `M4` target counts). Excess goes to Overflow. | Sends `stop_after_cycle: true` when kit completes. |
| `MULTI` | Allocates each incoming M3/M4 nut to the **earliest-created kit** still needing that class (max 100 kits per product selection, 200 kits per batch). Generates QR labels in `static/qr/` on kit completion. | Sends `stop_after_cycle: true` when all kits complete. |

---

## API & Communication Protocol

### Backend REST API (`server.py`, Port `8000`)

| Method | Endpoint | Description |
| :---: | :--- | :--- |
| `GET` | `/` | Serves `dashboard.html`. |
| `GET` | `/api/health` | Health status, active mode, and `machine_cycle_busy` flag. |
| `GET` | `/api/state` | Full dashboard state (mode, products, bins, operations, last 100 history rows). |
| `GET` | `/api/config` | Current products, bin config, and active mode. |
| `PUT` | `/api/config` | Update five distinct zero-based bin assignments (`0–4`). |
| `GET` | `/api/session` | Current operation state and batch totals. |
| `POST` | `/api/machine/state` | Report live ESP32 state (`state`, `cycle`); must be fresh `IDLE` (≤ 3 s) for mode changes. |
| `POST` | `/api/mode` | Switch mode (`{"mode": "AUTO\|SEQUENTIAL\|MULTI"}`) while idle. |
| `POST` | `/api/products` | Create a product recipe (`name`, `code`, `m3`, `m4`). |
| `DELETE` | `/api/products/{id}` | Delete a product not used by an active operation. |
| `POST` | `/api/automatic/start` / `stop` | Start or stop `AUTO` sorting. |
| `POST` | `/api/sequential/start` / `stop` | Start (`{"product_id": "..."}`) or stop `SEQUENTIAL` kitting. |
| `POST` | `/api/batch/start` / `stop` | Start (`{"items": [{"product_id": "...", "kits": N}]}`) or stop `MULTI` batch. |
| `POST` | `/capture` | Raw JPEG body + `X-Cycle-ID: <int>` header. Returns HTTP `200` immediately and queues UDP delivery. |

### ESP32 HTTP API (Port `80`)

| Endpoint | Description |
| :--- | :--- |
| `GET /status` | Returns JSON with `state`, `cycle`, `done`, `cont`, `cls`, `bin`, `fault`, `bins[5]`, `img`, `rssi`, `up`, and recent event ring `ev[20]`. |
| `GET /cmd?c=once\|start\|stop\|reset` | Triggers a single cycle, continuous mode, emergency stop (`FAULT`), or fault reset (`IDLE`). |
| `GET /latest.jpg` | Serves the most recent captured JPEG image from PSRAM. |

### UDP Result Packet (Laptop -> ESP32 Port `4210`)

```json
{
  "protocol_version": 1,
  "mode": "AUTO",
  "cycle_id": 42,
  "class": "M3",
  "bin": 1,
  "stop_after_cycle": false,
  "kit_complete": false,
  "outcome": "SORTED"
}
```

Upon accepting a valid result for its current `cycle_id` in `WAIT_CLASS`, the ESP32 replies with the exact ASCII string:

```text
ACK:42
```

If an ACK is lost, `sender.py` retries up to **4 times** (`0.8 s` timeout per attempt). The ESP32 re-acknowledges duplicates of `lastAcceptedCycle` without re-running the release sequence. See [COMMUNICATION_PROTOCOL.md](file:///c:/Users/lavan/Desktop/FSS_SOFTWARE/COMMUNICATION_PROTOCOL.md) and [UDP_HOTFIX_NOTES.md](file:///c:/Users/lavan/Desktop/FSS_SOFTWARE/UDP_HOTFIX_NOTES.md) for details.

---

## Vision Classifier Calibration (M3 / M4)

[classifier.py](file:///c:/Users/lavan/Desktop/FSS_SOFTWARE/classifier.py) is tuned for **320×240 (QVGA)** top-down images:
1. Detects the warm, bright **wooden inspection disc** in CIELAB (`b >= 133`, `L > 150`) and erodes it by `15 px` to exclude rims and shadows.
2. Segments neutral/bluish **steel nuts** inside the disc using `b < 131` (wood and metal share similar brightness, so Lab `b` is used instead of luminance).
3. Computes each blob's **convex hull** (bridging the central hole and specular glare gaps) and classifies by equivalent diameter:
   - **M3:** ~`38.8–39.3 px`
   - **M4:** ~`60.1–61.7 px`
   - **Threshold:** `50.0 px` (`±4.0 px` uncertainty band flagged as `UNCERTAIN` → `UNKNOWN` → Reject)

Standalone CLI test:
```bash
python classifier.py path/to/image.jpg --no-send --save-overlay annotated.jpg
```

---

## Bench Commissioning & Safety Checklist

Before running with live actuators, follow the **Rev F schematic** notes and Stage 4 safety guidelines:

1. **Power checks (loads disconnected):**
   - Confirm `J1` DC jack polarity and verify `24 V` feeds only `U1–U3` inputs.
   - Measure and trim `U1` (`CAM_5V` = `5.0 V`), `U2` (`SERVO_5V` = `5.0 V`), and `U3` (`MOTOR_VM` = motor rated voltage) *before* connecting loads.
   - Confirm `U4` (`GM010` / TB6612FNG) pin 11 is `VM` and keep `BO1`/`BO2` open.
2. **Boot & strapping checks:**
   - Remove the microSD card if using `J6`/`J7` (`IO2`/`IO15`).
   - Verify the motor driver does **not** pull `GPIO12` HIGH during reset/boot.
   - Keep `GPIO12` PWM at zero on startup.
3. **Actuator tests (unloaded, one at a time):**
   - Confirm 3.3 V logic servo compatibility with motor power OFF; test shutter (`J4`) and chute (`J5`) sweeps while watching the `5 V` rail for dips.
   - Verify `GATE_CLOSED_US`, `GATE_OPEN_US`, and `BIN_US[5]` align cleanly with the drop opening and all five bins.
   - Run the disc motor under light load and verify `MOTOR_DUTY` starts reliably without stalling.
4. **Software/network dry run:**
   - Verify `GET /api/health`, dashboard polling of ESP32 `/status`, single-cycle `once` command, and `[UDP ACK <- <esp32-ip>]` logs in the backend console.

---

## Troubleshooting

| Symptom | Likely Cause | Fix |
| :--- | :--- | :--- |
| `[UDP DELIVERY FAILED]` in backend console | Firewall blocking UDP `4210`, wrong ESP32 IP, or Wi-Fi isolation | Allow inbound/outbound UDP `4210` on the laptop, verify both devices are on the same LAN, and confirm ESP32 logs `classification ... (ACK sent)`. |
| ESP32 enters `FAULT: classification timeout` | Laptop backend stopped, wrong `SERVER_URL`, or UDP packet never arrived | Check `server.py` is running on port `8000` and `SERVER_URL` matches the laptop's current LAN IP. |
| Mode switch returns HTTP `409` | ESP32 not in `IDLE`, stale report (> 3 s), or active operation running | Keep the dashboard open so it polls `/status`, stop any running operation, and ensure ESP32 reports `IDLE`. |
| `camera init blocked: PSRAM not detected` | Wrong Arduino board selected | Select **AI Thinker ESP32-CAM** (or a board option with PSRAM enabled). |
| Frequent `UNKNOWN` classifications | Lighting glare, multiple nuts on disc, or camera height changed | Check `captured_images/`, adjust diffuse lighting, verify single-nut dispensing, or retune `WOOD_MIN_B`, `METAL_MAX_B`, and `M3_M4_DIAMETER_THRESHOLD` in `classifier.py`. |

---

## Bugs / Failures

During development and bench integration, we encountered four major failure areas. Below is a brief summary of each issue along with an illustration of the root cause and fix.

### 1. WebSocket Error

Real-time WebSocket connections between the **ESP32-CAM**, **backend**, and **browser dashboard** frequently dropped or failed to establish due to Wi-Fi instability, blocking tasks on the ESP32, or mismatched URL/origin settings. This left the UI stuck in a disconnected or stale state until refreshed.

```mermaid
flowchart LR
    UI["Dashboard / Client"] -->|"WS Connect"| WS["WebSocket Endpoint"]
    WS -.->|"Drop / Timeout\n(Wi-Fi blip or blocking task)"| ERR["Connection Closed\n(Stale UI State)"]
    ERR -->|"Fix"| FIX["Use Stateless HTTP REST\n+ Heartbeat / Retry Polling"]
```

### 2. Camera Upload Failure

Raw JPEG uploads from the ESP32-CAM failed intermittently when frames were truncated (missing JPEG end marker `0xFF 0xD9`), timed out waiting on the server, or hit mismatched header/URL formats (`X-Cycle-ID`, wrong laptop LAN IP, or firewall blocks).

```mermaid
flowchart LR
    CAM["ESP32-CAM\n(Capture Frame)"] -->|"HTTP POST JPEG"| SRV["FastAPI Backend"]
    CAM -.->|"Truncated Frame / Timeout\nWrong IP or Missing Header"| FAIL["Upload Rejected\n(HTTP 400 / Timeout)"]
    FAIL -->|"Fix"| OK["Validate SOI (FFD8) & EOI (FFD9)\n+ Check X-Cycle-ID & Return Early"]
```

### 3. USB-to-TTL Converter Issues

Flashing and reading serial logs from the **AI-Thinker ESP32-CAM** required an external USB-to-TTL adapter, which caused frequent upload failures from swapped `TX`/`RX` lines, forgetting to pull `IO0` to `GND` for bootloader mode, missing common `GND`, or brownouts from an underpowered `5 V` USB rail.

```mermaid
flowchart LR
    PC["Laptop USB"] --> TTL["USB-to-TTL Adapter"]
    TTL -->|"TX -> RX (U0R)"| ESP["ESP32-CAM"]
    TTL -->|"RX <- TX (U0T)"| ESP
    TTL -->|"5V + Common GND"| ESP
    GND["GND"] -.->|"Bridge for Flashing\nRemove to Run"| IO0["IO0 Pin"]
```

### 4. Modelling Mistakes

Early mechanical CAD models required multiple revisions due to clearance and alignment issues—such as tight tolerances around the rotary dispensing disc, fasteners snagging on the hopper throat/shutter edge, misaligned drop-tube openings, and mounting cutouts that did not match the actual **ESP32-CAM**, servos, or carrier PCB dimensions.

```mermaid
flowchart TD
    CAD["Initial CAD Model"] -->|"Issue"| M1["Tight Disc / Shutter Clearance\n(Fastener Jamming)"]
    CAD -->|"Issue"| M2["Misaligned Drop Tube & Bins"]
    CAD -->|"Issue"| M3["PCB / Camera Mount\nDimensional Mismatch"]
    M1 & M2 & M3 -->|"Fix"| REV["Measure Real Hardware,\nAdd Tolerances & Revise Frame"]
```

---

## Known Limitations

- **Time-based dispensing & release:** There is currently no verified optical or mechanical sensor confirming single-fastener singulation or physical drop release. `CONFIRM` and the `done` counter represent timer/state-machine completion, not physical passage proof.
- **Reserved switch pads:** The Rev F PCB includes wire pads for `J6` (pickup switch, `IO2`) and `J7` (discharge switch, `IO15`), which are not yet read by `NutSorter_Unified.ino`.
- **LAN trust model:** Mode-switch `IDLE` reporting is dashboard-mediated and unauthenticated; operate only on a trusted, isolated local network.
- **Two-class classifier:** The current OpenCV model classifies **M3** and **M4** steel nuts only.

---

## Further Documentation

- [COMMUNICATION_PROTOCOL.md](file:///c:/Users/lavan/Desktop/FSS_SOFTWARE/COMMUNICATION_PROTOCOL.md) — Stage 4 Backend ↔ ESP32 protocol details.
- [UDP_HOTFIX_NOTES.md](file:///c:/Users/lavan/Desktop/FSS_SOFTWARE/UDP_HOTFIX_NOTES.md) — Explanation of the HTTP/UDP deadlock hotfix.
- [STAGE4_INTEGRATION_NOTES.md](file:///c:/Users/lavan/Desktop/FSS_SOFTWARE/STAGE4_INTEGRATION_NOTES.md) — Verification matrix and safety notes.
- [STAGE3_NOTES.md](file:///c:/Users/lavan/Desktop/FSS_SOFTWARE/STAGE3_NOTES.md) — Unified dashboard integration notes.
