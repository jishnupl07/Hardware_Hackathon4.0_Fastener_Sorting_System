"""Send classification results to the ESP32 over UDP."""
import json
import socket

# Set this to the ESP32 IP printed in the Arduino Serial Monitor.
ESP32_IP = "10.225.134.28"
ESP32_UDP_PORT = 4210


def send_result(result: dict, esp32_ip: str | None = None) -> None:
    target_ip = esp32_ip or ESP32_IP
    payload = json.dumps(result, separators=(",", ":")).encode("utf-8")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.sendto(payload, (target_ip, ESP32_UDP_PORT))
    print(f"[UDP SENT -> {target_ip}:{ESP32_UDP_PORT}] {payload.decode('utf-8')}", flush=True)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Send a test classification to ESP32")
    parser.add_argument("--ip", default=ESP32_IP, help="ESP32 IP address")
    parser.add_argument("--class-name", default="M3", choices=["M3", "M4", "UNKNOWN"])
    parser.add_argument("--cycle", default="test")
    args = parser.parse_args()
    data = json.dumps({"cycle_id": args.cycle, "class": args.class_name, "message": "Test result"}).encode()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.sendto(data, (args.ip, ESP32_UDP_PORT))
    print(f"Sent test result to {args.ip}:{ESP32_UDP_PORT}")
