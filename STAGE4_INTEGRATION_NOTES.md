# Stage 4 Integration Notes

## Changes
- Added UDP acknowledgement and bounded retry. The ESP32 acknowledges a validated cycle result; duplicate retries for the last accepted cycle are acknowledged without running the physical release sequence again.
- Added a freshness-checked machine-state report. The dashboard reports ESP32 `/status` during polling and immediately before a mode change. The backend requires a recent IDLE report and also checks active logical operations and image-processing state.
- Kept the physical cycle interlock: the motor is stopped before inspection; classification timeout and upload failure enter FAULT; mid-cycle operator STOP enters FAULT.
- Documented that timer-based CONFIRM is not physical release sensing.

## Verification performed
- Python syntax compilation for backend, classifier and UDP sender.
- Dashboard JavaScript syntax check with Node.js.
- Backend API smoke tests for health, state reporting, guarded mode changes, product creation, bin validation and operation starts/stops.
- UDP sender retry/ACK unit test using a local UDP test responder.
- ZIP integrity test.

## Not verified
- Arduino/ESP32 compilation (board package and target board toolchain were not available in this validation run).
- Live Wi-Fi communication between a physical ESP32-CAM and laptop.
- Motor/servo calibration, camera image quality, one-fastener dispensing, chute alignment, or actual fastener release.
- GPIO12 boot-strapping behaviour with the installed motor driver.

## Safety and operational limits
- No release sensor is present. The firmware's `CONFIRM` state is elapsed-time based and must not be interpreted as proof of physical passage.
- Dispensing is timed, not closed-loop single-fastener detection.
- The state report is a dashboard-mediated LAN interlock, not authenticated device attestation. Do not expose the control endpoints to the public internet.
- Configure Wi-Fi credentials and the laptop's reachable LAN IP in the firmware before flashing.
