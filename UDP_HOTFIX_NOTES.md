# UDP acknowledgement deadlock hotfix

## Root cause
The ESP32 posts a JPEG to `/capture` using a synchronous `HTTPClient.POST`. The backend previously sent the UDP classification packet and waited for `ACK:<cycle_id>` before returning the HTTP response. The ESP32 cannot service UDP while blocked inside the HTTP POST, so neither side can progress. The backend exhausted its ACK retries and returned HTTP 502; the ESP32 then saw a failed upload and entered FAULT.

## Change
`/capture` now schedules UDP delivery as a FastAPI background task and returns HTTP 200 first. After the response is sent, the ESP32 can leave `HTTPClient.POST`, return to `loop()`, receive the UDP packet, execute the cycle result handler and send the ACK. The backend retries up to four times as before. The cycle remains marked busy until the background delivery task succeeds or exhausts retries.

## Validation
Python syntax and backend import/API smoke tests are performed on this package. Hardware/network timing still requires bench validation. If the backend logs `[UDP DELIVERY FAILED]`, verify the ESP32 IP and that UDP port 4210 is reachable; the ESP32 should log `classification ... (ACK sent)`.
