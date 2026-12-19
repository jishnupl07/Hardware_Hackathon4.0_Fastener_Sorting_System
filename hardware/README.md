# Hardware Directory

This directory is reserved for future **ESP32-CAM** firmware, wiring notes, and physical calibration records.

## Status (Stage 2 — Device Communication)

The FastAPI backend endpoints for heartbeat, raw JPEG upload (`/api/v1/devices/{device_id}/images` and temporary `/capture` compatibility route), and test command polling (`PING`, `CAPTURE_TEST`) are ready.

Reference firmware/scripts mentioned for integration (`server.py`, `sender.py`, `classifier.py`, `CameraWebServer_Test.ino`, `board_config.h`, `camera_pins.h`, `Team41Bench.ino`) were **not present** in this workspace. Do not assume or modify AI Thinker camera pins or actuator GPIOs until those reference files are provided and verified.

## Confirmed Hardware Components

- 1× ESP32-CAM
- 1× BO DC motor
- 1× TB motor driver
- 1× Buck converter
- 1× Hopper with rotary dispensing disc
- 1× MG90S inspection shutter servo
- 1× Chute-direction servo

Pin assignments, servo angles, motor timings, and electrical schematics remain `TBD`. See [../docs/HARDWARE_INTERFACE.md](../docs/HARDWARE_INTERFACE.md).
