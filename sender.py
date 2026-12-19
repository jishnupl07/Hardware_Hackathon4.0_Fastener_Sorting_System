"""Reliable UDP delivery of a cycle result to the ESP32-CAM."""
import json
import socket
import time

ESP32_UDP_PORT = 4210
ESP32_IP = "192.168.1.100"  # fallback only; normally use the uploader source IP
ACK_TIMEOUT_SECONDS = 0.8
MAX_ATTEMPTS = 4

def send_result(result: dict, esp32_ip: str | None = None) -> None:
    ip = esp32_ip or ESP32_IP
    cycle_id = int(result["cycle_id"])
    expected = f"ACK:{cycle_id}".encode("ascii")
    payload = json.dumps(result, separators=(",", ":")).encode("utf-8")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(ACK_TIMEOUT_SECONDS)
        for attempt in range(1, MAX_ATTEMPTS + 1):
            sock.sendto(payload, (ip, ESP32_UDP_PORT))
            try:
                ack, peer = sock.recvfrom(128)
                if peer[0] == ip and ack.strip() == expected:
                    print(f"[UDP ACK <- {ip}] cycle={cycle_id} attempt={attempt}", flush=True)
                    return
            except socket.timeout:
                pass
            time.sleep(0.05)
    raise OSError(f"ESP32 did not acknowledge cycle {cycle_id} after {MAX_ATTEMPTS} attempts")
