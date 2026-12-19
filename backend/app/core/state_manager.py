from __future__ import annotations

import threading
import uuid
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core.config import Settings, settings
from app.storage.csv_manager import CSVPersistenceManager

ONLINE_SAFETY_NOTE = (
    "Online status means the device communicated recently. "
    "Actuator states are reported only by ESP32 firmware and are never inferred "
    "from backend command delivery."
)

ALLOWED_COMMAND_TYPES = {"PING", "CAPTURE_TEST", "DISPENSE_PERMISSION"}
DISPENSING_COMMAND_TYPES = {"DISPENSE_PERMISSION"}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_iso(dt: datetime | None = None) -> str:
    return (dt or utc_now()).isoformat()


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        parsed = datetime.fromisoformat(ts)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    except ValueError:
        return None


def _short_id(prefix: str, now: datetime | None = None) -> str:
    stamp = (now or utc_now()).strftime("%Y%m%d")
    token = uuid.uuid4().hex[:8].upper()
    return f"{prefix}-{stamp}-{token}"


class DuplicateImageError(Exception):
    """Raised when a duplicate image upload (cycle ID or content hash) is detected."""


class CommandNotFoundError(Exception):
    """Raised when a command does not exist for the specified device."""


class CommandConflictError(Exception):
    """Raised when a command state transition or dispensing interlock is violated."""


class CentralStateManager:
    """In-memory machine and communication state manager backed by CSV."""

    def __init__(self, app_settings: Settings) -> None:
        self.settings = app_settings
        self.csv = CSVPersistenceManager(app_settings.csv_dir)
        self._lock = threading.RLock()

        self.devices: dict[str, dict[str, Any]] = {}
        self.images_by_id: dict[str, dict[str, Any]] = {}
        self._image_cycle_keys: set[tuple[str, str]] = set()
        self._image_hash_keys: set[tuple[str, str]] = set()
        self.classifications_by_id: dict[str, dict[str, Any]] = {}
        self.commands_by_id: dict[str, dict[str, Any]] = {}
        self.command_queues: dict[str, deque[str]] = {}
        self.sorting_events: deque[dict[str, Any]] = deque(maxlen=500)
        self.completed_cycles: dict[str, set[str]] = {}
        self.events: deque[dict[str, Any]] = deque(maxlen=500)

        self._load_persisted_state()

    def _load_persisted_state(self) -> None:
        for img in self.csv.load_image_metadata():
            image_id = img["image_id"]
            device_id = img["device_id"]
            self.images_by_id[image_id] = img
            self._image_cycle_keys.add((device_id, img["cycle_id"]))
            self._image_hash_keys.add((device_id, img["sha256"]))
            device = self._ensure_device(device_id)
            if not device["last_captured_image"] or img["received_at"] > device["last_captured_image"]["received_at"]:
                device["last_captured_image"] = dict(img)
                device["last_image_upload"] = img["received_at"]

        for cls_rec in self.csv.load_classification_history():
            cls_id = cls_rec["classification_id"]
            self.classifications_by_id[cls_id] = cls_rec
            device_id = cls_rec.get("device_id") or self.settings.default_device_id
            device = self._ensure_device(device_id)
            device["current_classification"] = dict(cls_rec)

        for cmd in self.csv.load_command_history():
            command_id = cmd["command_id"]
            device_id = cmd["device_id"]
            self.commands_by_id[command_id] = cmd
            device = self._ensure_device(device_id)
            device["last_command"] = dict(cmd)
            if cmd.get("acknowledged_at"):
                device["last_acknowledgement"] = dict(cmd)
            if cmd.get("cycle_completed") and cmd.get("cycle_id"):
                self.completed_cycles.setdefault(device_id, set()).add(cmd["cycle_id"])
            if cmd.get("status") == "PENDING":
                self.command_queues.setdefault(device_id, deque()).append(command_id)

        for s_evt in self.csv.load_sorting_events()[-500:]:
            self.sorting_events.append(s_evt)
            if s_evt.get("outcome") == "CYCLE_COMPLETED" and s_evt.get("cycle_id"):
                self.completed_cycles.setdefault(s_evt["device_id"], set()).add(
                    s_evt["cycle_id"]
                )

        for event in self.csv.load_device_events()[-500:]:
            self.events.append(event)
            if event.get("device_id"):
                self._ensure_device(event["device_id"])

    def _ensure_device(self, device_id: str) -> dict[str, Any]:
        if device_id not in self.devices:
            self.devices[device_id] = {
                "device_id": device_id,
                "last_heartbeat": None,
                "firmware_version": None,
                "wifi_rssi": None,
                "camera_initialized": None,
                "last_image_upload": None,
                "last_error": None,
                # Firmware-reported machine & actuator state (never invented)
                "current_cycle_id": None,
                "machine_state": "UNKNOWN",
                "bo_motor_state": "UNKNOWN",
                "inspection_shutter_state": "UNKNOWN",
                "chute_destination": None,
                "current_classification": None,
                "last_captured_image": None,
                "last_command": None,
                "last_acknowledgement": None,
                "cycle_completion_status": "IDLE",
                "faults": [],
            }
        self.command_queues.setdefault(device_id, deque())
        self.completed_cycles.setdefault(device_id, set())
        return self.devices[device_id]

    def _record_event(
        self,
        device_id: str,
        event_type: str,
        message: str,
        severity: str = "info",
        metadata: dict[str, Any] | None = None,
        flush_now: bool = True,
    ) -> dict[str, Any]:
        event = {
            "event_id": _short_id("EVT"),
            "device_id": device_id,
            "event_type": event_type,
            "severity": severity,
            "message": message,
            "metadata": metadata or {},
            "timestamp": utc_iso(),
        }
        self.events.append(event)
        self.csv.buffer_event(event, flush_now=flush_now)
        return event

    def _record_sorting_event_unlocked(
        self,
        device_id: str,
        cycle_id: str | None,
        outcome: str,
        reported_by_firmware: bool,
        image_id: str | None = None,
        command_id: str | None = None,
        classification: str | None = None,
        destination_bin: str | None = None,
        notes: str | None = None,
    ) -> dict[str, Any]:
        event = {
            "sorting_event_id": _short_id("SRT"),
            "cycle_id": cycle_id,
            "device_id": device_id,
            "image_id": image_id,
            "command_id": command_id,
            "classification": classification,
            "destination_bin": destination_bin,
            "outcome": outcome,
            "reported_by_firmware": reported_by_firmware,
            "notes": notes,
            "timestamp": utc_iso(),
        }
        self.sorting_events.append(event)
        self.csv.append_sorting_event(event)
        return event

    def _expire_timed_out_commands_unlocked(self, device_id: str | None = None) -> None:
        now = utc_now()
        timeout_s = self.settings.command_timeout_seconds
        changed = False
        for cmd in self.commands_by_id.values():
            if device_id and cmd["device_id"] != device_id:
                continue
            if cmd["status"] != "DELIVERED":
                continue
            delivered_dt = _parse_iso(cmd.get("delivered_at"))
            if delivered_dt and (now - delivered_dt).total_seconds() >= timeout_s:
                cmd["status"] = "FAILED"
                cmd["ack_message"] = (
                    f"Command timed out after {timeout_s}s without acknowledgement"
                )
                changed = True
                device = self._ensure_device(cmd["device_id"])
                device["last_error"] = cmd["ack_message"]
                if cmd["ack_message"] not in device["faults"]:
                    device["faults"].append(cmd["ack_message"])
                device["last_command"] = dict(cmd)
                self._record_event(
                    cmd["device_id"],
                    "command_timeout",
                    cmd["ack_message"],
                    severity="warning",
                    metadata={"command_id": cmd["command_id"]},
                )
        if changed:
            self.csv.save_command_history(list(self.commands_by_id.values()))

    def _compute_device_status_unlocked(self, device_id: str) -> dict[str, Any]:
        device = self.devices.get(device_id)
        now = utc_now()
        timeout_s = self.settings.heartbeat_timeout_seconds
        images_count = sum(
            1 for img in self.images_by_id.values() if img["device_id"] == device_id
        )

        if device is None:
            return {
                "device_id": device_id,
                "connection_state": "offline",
                "is_online": False,
                "last_heartbeat": None,
                "heartbeat_timeout_seconds": timeout_s,
                "firmware_version": None,
                "wifi_rssi": None,
                "camera_initialized": None,
                "last_image_upload": None,
                "last_error": None,
                "images_count": images_count,
                "safety_note": ONLINE_SAFETY_NOTE,
            }

        last_hb_dt = _parse_iso(device.get("last_heartbeat"))
        is_online = (
            last_hb_dt is not None
            and (now - last_hb_dt).total_seconds() <= timeout_s
        )
        return {
            "device_id": device_id,
            "connection_state": "online" if is_online else "offline",
            "is_online": is_online,
            "last_heartbeat": device.get("last_heartbeat"),
            "heartbeat_timeout_seconds": timeout_s,
            "firmware_version": device.get("firmware_version"),
            "wifi_rssi": device.get("wifi_rssi"),
            "camera_initialized": device.get("camera_initialized"),
            "last_image_upload": device.get("last_image_upload"),
            "last_error": device.get("last_error"),
            "images_count": images_count,
            "safety_note": ONLINE_SAFETY_NOTE,
        }

    def get_machine_state(self, device_id: str) -> dict[str, Any]:
        with self._lock:
            self._expire_timed_out_commands_unlocked(device_id)
            status_info = self._compute_device_status_unlocked(device_id)
            device = self._ensure_device(device_id)
            return {
                **status_info,
                "current_cycle_id": device.get("current_cycle_id"),
                "machine_state": device.get("machine_state", "UNKNOWN"),
                "bo_motor_state": device.get("bo_motor_state", "UNKNOWN"),
                "inspection_shutter_state": device.get("inspection_shutter_state", "UNKNOWN"),
                "chute_destination": device.get("chute_destination"),
                "current_classification": device.get("current_classification"),
                "last_captured_image": device.get("last_captured_image"),
                "last_command": device.get("last_command"),
                "last_acknowledgement": device.get("last_acknowledgement"),
                "cycle_completion_status": device.get("cycle_completion_status", "IDLE"),
                "faults": list(device.get("faults", [])),
            }

    def record_heartbeat(
        self,
        device_id: str,
        firmware_version: str | None = None,
        wifi_rssi: int | None = None,
        camera_initialized: bool | None = None,
        last_error: str | None = None,
        machine_state: str | None = None,
        bo_motor_state: str | None = None,
        inspection_shutter_state: str | None = None,
        chute_destination: str | None = None,
        faults: list[str] | None = None,
        cycle_id: str | None = None,
        cycle_completed: bool | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            device = self._ensure_device(device_id)
            device["last_heartbeat"] = utc_iso()
            if firmware_version is not None:
                device["firmware_version"] = firmware_version
            if wifi_rssi is not None:
                device["wifi_rssi"] = wifi_rssi
            if camera_initialized is not None:
                device["camera_initialized"] = camera_initialized
            if last_error is not None:
                device["last_error"] = last_error or None
            # Actuator/machine states are updated strictly from firmware reports
            if machine_state is not None:
                device["machine_state"] = machine_state
            if bo_motor_state is not None:
                device["bo_motor_state"] = bo_motor_state
            if inspection_shutter_state is not None:
                device["inspection_shutter_state"] = inspection_shutter_state
            if chute_destination is not None:
                device["chute_destination"] = chute_destination
            if faults is not None:
                device["faults"] = list(faults)
            if cycle_id is not None:
                device["current_cycle_id"] = cycle_id
            if cycle_completed is True and (cycle_id or device.get("current_cycle_id")):
                completed_cycle = cycle_id or device["current_cycle_id"]
                if completed_cycle not in self.completed_cycles[device_id]:
                    self.completed_cycles[device_id].add(completed_cycle)
                    device["cycle_completion_status"] = "COMPLETED"
                    self._record_sorting_event_unlocked(
                        device_id=device_id,
                        cycle_id=completed_cycle,
                        outcome="CYCLE_COMPLETED",
                        reported_by_firmware=True,
                        destination_bin=device.get("chute_destination"),
                        notes="Physical cycle completion reported via firmware heartbeat",
                    )

            self._record_event(
                device_id,
                "heartbeat",
                "Heartbeat received from device",
                metadata={
                    "firmware_version": device["firmware_version"],
                    "wifi_rssi": device["wifi_rssi"],
                    "camera_initialized": device["camera_initialized"],
                    "machine_state": device["machine_state"],
                },
                flush_now=False,
            )
            return self._compute_device_status_unlocked(device_id)

    def record_communication_error(self, device_id: str, message: str) -> None:
        with self._lock:
            device = self._ensure_device(device_id)
            device["last_error"] = message
            self._record_event(
                device_id,
                "communication_error",
                message,
                severity="error",
                flush_now=True,
            )

    def get_device_status(self, device_id: str) -> dict[str, Any]:
        with self._lock:
            self._expire_timed_out_commands_unlocked(device_id)
            return self._compute_device_status_unlocked(device_id)

    def list_devices(self) -> list[dict[str, Any]]:
        with self._lock:
            self._expire_timed_out_commands_unlocked()
            return [
                self._compute_device_status_unlocked(dev_id)
                for dev_id in sorted(self.devices.keys())
            ]

    def has_any_online_device(self) -> bool:
        with self._lock:
            return any(
                self._compute_device_status_unlocked(dev_id)["is_online"]
                for dev_id in self.devices
            )

    def save_image(
        self,
        device_id: str,
        cycle_id: str,
        image_bytes: bytes,
        content_type: str,
        sha256: str,
        source_endpoint: str,
    ) -> dict[str, Any]:
        with self._lock:
            if (device_id, cycle_id) in self._image_cycle_keys:
                raise DuplicateImageError(
                    f"Duplicate image upload for device '{device_id}' and cycle '{cycle_id}'"
                )
            if (device_id, sha256) in self._image_hash_keys:
                raise DuplicateImageError(
                    f"Duplicate image content detected for device '{device_id}' (sha256={sha256[:12]}...)"
                )

            now = utc_now()
            image_id = _short_id("IMG", now)
            rel_dir = Path(now.strftime("%Y")) / now.strftime("%m")
            target_dir = self.settings.images_dir / rel_dir
            target_dir.mkdir(parents=True, exist_ok=True)
            rel_path = (rel_dir / f"{image_id}.jpg").as_posix()
            abs_path = self.settings.images_dir / rel_path

            with abs_path.open("wb") as fh:
                fh.write(image_bytes)

            record = {
                "image_id": image_id,
                "device_id": device_id,
                "cycle_id": cycle_id,
                "relative_path": rel_path,
                "content_type": content_type,
                "size_bytes": len(image_bytes),
                "sha256": sha256,
                "source_endpoint": source_endpoint,
                "received_at": utc_iso(now),
            }

            self.images_by_id[image_id] = record
            self._image_cycle_keys.add((device_id, cycle_id))
            self._image_hash_keys.add((device_id, sha256))

            device = self._ensure_device(device_id)
            device["last_image_upload"] = record["received_at"]
            device["last_captured_image"] = dict(record)
            device["current_cycle_id"] = cycle_id
            device["last_error"] = None

            self.csv.append_image_metadata(record)
            self._record_event(
                device_id,
                "image_uploaded",
                f"Received JPEG image {image_id} ({len(image_bytes)} bytes) for cycle {cycle_id}",
                metadata={
                    "image_id": image_id,
                    "cycle_id": cycle_id,
                    "size_bytes": len(image_bytes),
                },
                flush_now=True,
            )
            return dict(record)

    def record_classification(
        self,
        device_id: str,
        result: dict[str, Any],
    ) -> dict[str, Any]:
        with self._lock:
            now = utc_now()
            record = {
                "classification_id": _short_id("CLS", now),
                "device_id": device_id,
                "cycle_id": result.get("cycle_id") or "",
                "image_id": result.get("image_id") or "",
                "classification": result["classification"],
                "confidence_note": result["confidence_note"],
                "classification_status": result["classification_status"],
                "destination_bin": result["destination_bin"],
                "processing_time": result["processing_time"],
                "method": result.get("method", ""),
                "total_detected": result.get("total_detected", 0),
                "counts": result.get("counts") or {},
                "classified_at": utc_iso(now),
            }
            self.classifications_by_id[record["classification_id"]] = record
            device = self._ensure_device(device_id)
            device["current_classification"] = dict(record)
            if record["cycle_id"]:
                device["current_cycle_id"] = record["cycle_id"]

            self.csv.append_classification(record)
            self._record_sorting_event_unlocked(
                device_id=device_id,
                cycle_id=record["cycle_id"] or None,
                image_id=record["image_id"] or None,
                classification=record["classification"],
                destination_bin=record["destination_bin"],
                outcome="CLASSIFIED",
                reported_by_firmware=False,
                notes=record["confidence_note"],
            )
            self._record_event(
                device_id,
                "image_classified",
                f"Classified {record['image_id']} as {record['classification']} -> {record['destination_bin']}",
                metadata={
                    "classification_id": record["classification_id"],
                    "cycle_id": record["cycle_id"],
                    "classification": record["classification"],
                    "destination_bin": record["destination_bin"],
                },
                flush_now=True,
            )
            return dict(record)

    def list_classifications(
        self, device_id: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        with self._lock:
            items = [
                dict(rec)
                for rec in self.classifications_by_id.values()
                if device_id is None or rec.get("device_id") == device_id
            ]
            items.sort(key=lambda r: r["classified_at"], reverse=True)
            return items[:limit]

    def list_sorting_events(
        self, device_id: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        with self._lock:
            items = [
                dict(evt)
                for evt in self.sorting_events
                if device_id is None or evt["device_id"] == device_id
            ]
            items.reverse()
            return items[:limit]

    def get_image_metadata(self, image_id: str) -> dict[str, Any] | None:
        with self._lock:
            record = self.images_by_id.get(image_id)
            return dict(record) if record else None

    def get_image_file_path(self, image_id: str) -> Path | None:
        with self._lock:
            record = self.images_by_id.get(image_id)
            if not record:
                return None
            return self.settings.images_dir / record["relative_path"]

    def list_images(self, device_id: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            items = [
                dict(img)
                for img in self.images_by_id.values()
                if device_id is None or img["device_id"] == device_id
            ]
            items.sort(key=lambda r: r["received_at"], reverse=True)
            return items[:limit]

    def _has_incomplete_dispense_cycle_unlocked(self, device_id: str) -> str | None:
        for cmd in self.commands_by_id.values():
            if cmd["device_id"] != device_id:
                continue
            if cmd["command_type"] in DISPENSING_COMMAND_TYPES and not cmd.get("cycle_completed"):
                if cmd["status"] in ("PENDING", "DELIVERED", "ACKNOWLEDGED"):
                    return cmd.get("cycle_id") or cmd["command_id"]
        return None

    def create_command(
        self,
        device_id: str,
        command_type: str,
        payload: dict[str, Any] | None = None,
        cycle_id: str | None = None,
        classification: str | None = None,
        destination_bin: str | None = None,
    ) -> dict[str, Any]:
        normalized_type = command_type.strip().upper()
        if normalized_type not in ALLOWED_COMMAND_TYPES:
            raise ValueError(
                f"Unsupported command_type '{command_type}'. Allowed: {sorted(ALLOWED_COMMAND_TYPES)}"
            )
        with self._lock:
            self._expire_timed_out_commands_unlocked(device_id)
            device = self._ensure_device(device_id)

            # Safety interlock: never issue a new dispensing permission until previous cycle is physically completed
            if normalized_type in DISPENSING_COMMAND_TYPES:
                blocking_cycle = self._has_incomplete_dispense_cycle_unlocked(device_id)
                if blocking_cycle:
                    raise CommandConflictError(
                        f"Cannot issue {normalized_type}: previous cycle '{blocking_cycle}' "
                        "has not been reported as physically completed by ESP32 firmware."
                    )
                if not cycle_id:
                    raise ValueError(f"{normalized_type} requires a cycle_id")

            # Prevent duplicate DISPENSE_PERMISSION for the same cycle
            if normalized_type in DISPENSING_COMMAND_TYPES and cycle_id:
                for existing in self.commands_by_id.values():
                    if (
                        existing["device_id"] == device_id
                        and existing["command_type"] == normalized_type
                        and existing.get("cycle_id") == cycle_id
                    ):
                        raise CommandConflictError(
                            f"Duplicate {normalized_type} command for cycle '{cycle_id}' already exists"
                        )

            command_id = _short_id("CMD")
            cmd = {
                "command_id": command_id,
                "device_id": device_id,
                "cycle_id": cycle_id,
                "command_type": normalized_type,
                "classification": classification,
                "destination_bin": destination_bin,
                "payload": payload or {},
                "status": "PENDING",
                "delivery_attempts": 0,
                "created_at": utc_iso(),
                "delivered_at": None,
                "acknowledged_at": None,
                "ack_message": None,
                "result_image_id": None,
                "cycle_completed": False,
            }
            self.commands_by_id[command_id] = cmd
            self.command_queues[device_id].append(command_id)
            device["last_command"] = dict(cmd)
            if normalized_type in DISPENSING_COMMAND_TYPES:
                device["cycle_completion_status"] = "AWAITING_COMPLETION"
            self.csv.save_command_history(list(self.commands_by_id.values()))
            self._record_event(
                device_id,
                "command_created",
                f"Queued command {normalized_type} ({command_id})",
                metadata={
                    "command_id": command_id,
                    "command_type": normalized_type,
                    "cycle_id": cycle_id,
                },
                flush_now=True,
            )
            return dict(cmd)

    def get_next_command(self, device_id: str) -> dict[str, Any] | None:
        with self._lock:
            self._expire_timed_out_commands_unlocked(device_id)
            device = self._ensure_device(device_id)

            for existing in self.commands_by_id.values():
                if (
                    existing["device_id"] == device_id
                    and existing["status"] == "DELIVERED"
                ):
                    return None

            queue = self.command_queues.get(device_id)
            if not queue:
                return None

            while queue:
                command_id = queue.popleft()
                cmd = self.commands_by_id.get(command_id)
                if not cmd or cmd["status"] != "PENDING":
                    continue
                cmd["status"] = "DELIVERED"
                cmd["delivery_attempts"] = int(cmd.get("delivery_attempts", 0)) + 1
                cmd["delivered_at"] = utc_iso()
                device["last_command"] = dict(cmd)
                self.csv.save_command_history(list(self.commands_by_id.values()))
                self._record_event(
                    device_id,
                    "command_delivered",
                    f"Delivered command {cmd['command_type']} ({command_id}) to device",
                    metadata={"command_id": command_id},
                    flush_now=True,
                )
                return dict(cmd)
            return None

    def acknowledge_command(
        self,
        device_id: str,
        command_id: str,
        status: str,
        message: str | None = None,
        result_image_id: str | None = None,
        cycle_completed: bool = False,
        machine_state: str | None = None,
        bo_motor_state: str | None = None,
        inspection_shutter_state: str | None = None,
        chute_destination: str | None = None,
    ) -> dict[str, Any]:
        normalized_status = status.strip().upper()
        if normalized_status not in ("ACKNOWLEDGED", "FAILED"):
            raise ValueError("status must be ACKNOWLEDGED or FAILED")

        with self._lock:
            self._expire_timed_out_commands_unlocked(device_id)
            cmd = self.commands_by_id.get(command_id)
            if not cmd or cmd["device_id"] != device_id:
                raise CommandNotFoundError(
                    f"Command '{command_id}' not found for device '{device_id}'"
                )

            if cmd["status"] in ("ACKNOWLEDGED", "FAILED"):
                raise CommandConflictError(
                    f"Command '{command_id}' is already finalized with status '{cmd['status']}'"
                )

            if cmd["status"] == "PENDING":
                raise CommandConflictError(
                    f"Command '{command_id}' has not been delivered yet"
                )

            cmd["status"] = normalized_status
            cmd["acknowledged_at"] = utc_iso()
            cmd["ack_message"] = message
            cmd["result_image_id"] = result_image_id
            cmd["cycle_completed"] = bool(cycle_completed)

            device = self._ensure_device(device_id)
            device["last_command"] = dict(cmd)
            device["last_acknowledgement"] = dict(cmd)
            if machine_state is not None:
                device["machine_state"] = machine_state
            if bo_motor_state is not None:
                device["bo_motor_state"] = bo_motor_state
            if inspection_shutter_state is not None:
                device["inspection_shutter_state"] = inspection_shutter_state
            if chute_destination is not None:
                device["chute_destination"] = chute_destination

            # Persist critical acknowledgement immediately
            self.csv.save_command_history(list(self.commands_by_id.values()))

            if cycle_completed and cmd.get("cycle_id"):
                if cmd["cycle_id"] not in self.completed_cycles[device_id]:
                    self.completed_cycles[device_id].add(cmd["cycle_id"])
                    device["cycle_completion_status"] = "COMPLETED"
                    self._record_sorting_event_unlocked(
                        device_id=device_id,
                        cycle_id=cmd["cycle_id"],
                        image_id=result_image_id,
                        command_id=command_id,
                        classification=cmd.get("classification"),
                        destination_bin=chute_destination or cmd.get("destination_bin"),
                        outcome="CYCLE_COMPLETED",
                        reported_by_firmware=True,
                        notes=message or "Physical cycle completion reported by firmware",
                    )

            self._record_event(
                device_id,
                f"command_{normalized_status.lower()}",
                f"Command {cmd['command_type']} ({command_id}) {normalized_status}"
                + (f": {message}" if message else ""),
                severity="info" if normalized_status == "ACKNOWLEDGED" else "warning",
                metadata={
                    "command_id": command_id,
                    "result_image_id": result_image_id,
                    "cycle_completed": bool(cycle_completed),
                },
                flush_now=True,
            )
            return dict(cmd)

    def list_commands(self, device_id: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            self._expire_timed_out_commands_unlocked(device_id)
            items = [
                dict(cmd)
                for cmd in self.commands_by_id.values()
                if device_id is None or cmd["device_id"] == device_id
            ]
            items.sort(key=lambda r: r["created_at"], reverse=True)
            return items[:limit]

    def list_events(self, device_id: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            items = [
                dict(evt)
                for evt in self.events
                if device_id is None or evt["device_id"] == device_id
            ]
            items.reverse()
            return items[:limit]

    def shutdown_flush(self) -> None:
        self.csv.flush_all()


state_manager = CentralStateManager(settings)
