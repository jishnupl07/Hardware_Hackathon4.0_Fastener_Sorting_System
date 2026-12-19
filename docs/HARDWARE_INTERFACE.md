# Hardware Interface

> **Note:** Pin assignments, servo angles, motor timings, power voltages, and unconfirmed sensor hardware are intentionally **not** defined here. They will be recorded only after hardware verification.

## 1. Confirmed Machine Components

The physical fastener sorting and kitting machine contains:

1. **ESP32-CAM** (single microcontroller for the entire machine)
   - Captures inspection images.
   - Controls the BO DC motor via the TB motor driver.
   - Controls both servos.
   - Communicates with the laptop backend over local Wi-Fi.
2. **BO DC motor** — drives the rotary dispensing disc.
3. **TB motor driver** — interfaces between the ESP32-CAM and the BO DC motor.
4. **Buck converter** — provides regulated power to the machine electronics.
5. **Hopper with rotary dispensing disc** — feeds fasteners one at a time toward the inspection zone.
6. **MG90S inspection shutter servo** — controls the inspection shutter mechanism to hold and release each fastener.
7. **Chute-direction servo** — directs released fasteners to the target chute/bin.

## 2. Responsibility Split

| Responsibility | Owner |
| --- | --- |
| Physical sequence execution | ESP32-CAM |
| Local motor safety interlocks | ESP32-CAM |
| Image capture & Wi-Fi transport | ESP32-CAM |
| Image storage & classification | Laptop Backend |
| Product/BOM, inventory & kitting logic | Laptop Backend |
| Operator UI & monitoring | React Frontend |

## 3. Confirmed Physical Operating Sequence (High-Level)

1. Hopper and rotary dispensing disc advance a fastener toward the inspection area.
2. The inspection shutter (MG90S servo) positions the fastener for camera capture.
3. The ESP32-CAM captures an image and sends it to the laptop backend over local Wi-Fi.
4. The backend classifies the fastener and determines the target chute/bin based on the active mode (sorting or kitting).
5. The backend instructs the ESP32-CAM with the target chute direction.
6. The ESP32-CAM positions the chute-direction servo and opens the inspection shutter to release the fastener into the selected chute.
7. The cycle repeats while active and while local safety interlocks remain satisfied.

## 4. Open / TBD Specifications

The following items are **TBD** and must not be assumed in code:

- GPIO pin assignments on the ESP32-CAM.
- Closed/open angles for the MG90S inspection shutter servo.
- Bin angle mapping for the chute-direction servo.
- BO motor PWM/duration timings and dispense intervals.
- Whether additional physical sensors (e.g., break-beam, limit switch, bin-full) will be added.
- Exact Wi-Fi communication framing and watchdog timeout values.
