# Unified Backend ↔ ESP32 Protocol (Stage 4)

## Image upload
ESP32 sends `POST /capture` with a raw JPEG body and `X-Cycle-ID: <integer>`. The backend classifies the image and sends one UDP result to the uploader's source IP, port 4210.

## UDP result JSON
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

- `mode`: AUTO, SEQUENTIAL or MULTI.
- `cycle_id`: must match the ESP32's current physical cycle.
- `class`: M3, M4, UNKNOWN or NONE.
- `bin`: zero-based physical destination index 0–4.
- `stop_after_cycle`: complete the current release sequence, then stop continuous dispensing.
- `kit_complete`: compatibility alias for older Type 2/3 firmware.
- `outcome`: diagnostic text only.

## UDP acknowledgement and retry
The ESP32 replies to the UDP sender with the exact ASCII payload `ACK:<cycle_id>` after accepting a valid classification. The backend retries the same result up to four times if no matching acknowledgement arrives. The ESP32 re-acknowledges a duplicate of the most recently accepted cycle without executing the release sequence twice. If all retries fail, the HTTP upload request returns an error and the ESP32's classification timeout will stop the machine in FAULT.

## Mode switching
The dashboard polls `GET /status` on the ESP32 and reports the returned state to `POST /api/machine/state`. The backend accepts a mode change only when it has received a fresh (within 3 seconds) `IDLE` report, no classification request is active, and no logical operation is RUNNING. This is a LAN-level application interlock, not cryptographic device authentication; keep the machine network trusted and isolated.

## Limits
There is no physical sensor confirming that a fastener actually passed through the chute. `CONFIRM` and the `done` counter are timer/state-machine completion, not optical or mechanical release verification. Dispensing remains time-based. The current UDP ACK confirms that the ESP32 accepted a command, not that the fastener was physically sorted.
