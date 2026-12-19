# AGENTS.md — Permanent Architectural Rules and Constraints

This file defines the permanent rules, technology constraints, and architectural decisions for the **Intelligent Fastener Sorting and Kitting System**. All future development tasks must follow these instructions.

## 1. System Overview

This project operates a physical fastener sorting and kitting machine controlled by **one ESP32-CAM** communicating over local Wi-Fi with a **central Python (FastAPI) backend** running on a laptop. A **React + TypeScript** web application serves as the operator interface and will later be packaged for Android using **Capacitor**.

## 2. Technology Stack Constraints (Strict)

### Frontend
- **Allowed:** React, TypeScript, Vite, Plain CSS, responsive design.
- **Forbidden:** Heavy UI frameworks or component libraries (no Tailwind, MUI, Ant Design, Chakra, Bootstrap, etc.) unless explicitly approved.
- **Future Android:** Capacitor will wrap the existing React application. Do **not** create a separate Android frontend. Do **not** install or configure Capacitor until the designated stage.

### Backend
- **Allowed:** Python, FastAPI, Uvicorn, Pydantic.
- **Forbidden:** Unnecessary frameworks or premature microservice splits.

### Data Storage
- **Allowed:**
  - **CSV files** for persistent storage (`backend/app/storage/csv_files/`).
  - **Python dictionaries, lists, and queues** for runtime in-memory data.
  - A **central state manager** for application state.
  - A **persistence manager** to periodically flush buffered records to CSV.
- **Forbidden:** Do **not** introduce SQLite, PostgreSQL, MySQL, MongoDB, Redis, or any other database engine or ORM.

## 3. Hardware Architecture Constraints

The confirmed physical machine consists of:
- **One** ESP32-CAM (controls camera, BO motor driver, and both servos).
- **One** BO DC motor.
- **One** TB motor driver.
- **One** buck converter.
- **One** hopper with a rotary dispensing disc.
- **One** MG90S inspection shutter servo.
- **One** chute-direction servo.

### Rules
- The laptop runs the Python backend and computer vision system.
- The ESP32-CAM communicates with the laptop over local Wi-Fi.
- The ESP32-CAM executes the physical machine sequence and enforces local motor safety interlocks.
- **Never invent** hardware pin assignments, servo angles, motor timings, voltage rails, or unconfirmed sensors in documentation, backend code, or firmware. Mark unconfirmed values as `TBD`.
- The backend must be able to run without any physical ESP32-CAM connected.

## 4. API & Communication Rules

- Prefix all REST API routes with `/api/v1/`.
- Configure backend host/port and CORS origins through environment variables so devices on the local Wi-Fi network can connect when needed.
- Never hardcode backend URLs in frontend source code; use `VITE_API_BASE_URL`.
- Never hardcode simulated "connected" or "success" statuses in the UI. Always reflect real backend/machine state.

## 5. Development Discipline

- Keep the project structure clean and minimal. Do not create empty placeholder modules for every future feature or speculative abstractions.
- Implement only the scope requested in the current development stage. Do not jump ahead to OpenCV classification, model training, ESP32 firmware, motor/servo control, production workflows, inventory transactions, QR generation, authentication, or Android packaging before they are requested.
- Update `docs/IMPLEMENTATION_STATUS.md` whenever a stage or significant feature is completed.
- Write concise, maintainable, well-typed code and verify both backend and frontend after every change.
