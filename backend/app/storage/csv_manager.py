from __future__ import annotations

import csv
import json
import logging
import os
import threading
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

IMAGE_METADATA_FIELDS = [
    "image_id",
    "device_id",
    "cycle_id",
    "relative_path",
    "content_type",
    "size_bytes",
    "sha256",
    "source_endpoint",
    "received_at",
]

CLASSIFICATION_HISTORY_FIELDS = [
    "classification_id",
    "cycle_id",
    "image_id",
    "device_id",
    "classification",
    "confidence_note",
    "classification_status",
    "destination_bin",
    "processing_time_ms",
    "method",
    "total_detected",
    "counts_json",
    "classified_at",
]

COMMAND_HISTORY_FIELDS = [
    "command_id",
    "device_id",
    "cycle_id",
    "command_type",
    "classification",
    "destination_bin",
    "payload_json",
    "status",
    "delivery_attempts",
    "created_at",
    "delivered_at",
    "acknowledged_at",
    "ack_message",
    "result_image_id",
    "cycle_completed",
]

SORTING_EVENTS_FIELDS = [
    "sorting_event_id",
    "cycle_id",
    "device_id",
    "image_id",
    "command_id",
    "classification",
    "destination_bin",
    "outcome",
    "reported_by_firmware",
    "notes",
    "timestamp",
]

DEVICE_EVENTS_FIELDS = [
    "event_id",
    "device_id",
    "event_type",
    "severity",
    "message",
    "metadata_json",
    "timestamp",
]


class CSVPersistenceManager:
    """Thread-safe CSV persistence for all runtime logs and histories."""

    def __init__(self, csv_dir: Path) -> None:
        self.csv_dir = Path(csv_dir)
        self._lock = threading.RLock()
        self.image_metadata_path = self.csv_dir / "image_metadata.csv"
        self.classification_history_path = self.csv_dir / "classification_history.csv"
        self.command_history_path = self.csv_dir / "command_history.csv"
        self.sorting_events_path = self.csv_dir / "sorting_events.csv"
        self.device_events_path = self.csv_dir / "device_events.csv"
        self._event_buffer: list[dict[str, Any]] = []
        self._ensure_files()

    def _ensure_files(self) -> None:
        self.csv_dir.mkdir(parents=True, exist_ok=True)
        for path, fields in (
            (self.image_metadata_path, IMAGE_METADATA_FIELDS),
            (self.classification_history_path, CLASSIFICATION_HISTORY_FIELDS),
            (self.command_history_path, COMMAND_HISTORY_FIELDS),
            (self.sorting_events_path, SORTING_EVENTS_FIELDS),
            (self.device_events_path, DEVICE_EVENTS_FIELDS),
        ):
            if not path.exists() or path.stat().st_size == 0:
                with path.open("w", newline="", encoding="utf-8") as fh:
                    writer = csv.DictWriter(fh, fieldnames=fields)
                    writer.writeheader()

    def _load_rows(self, path: Path, required_field: str) -> list[dict[str, str]]:
        rows: list[dict[str, str]] = []
        if not path.exists():
            return rows
        try:
            with path.open("r", newline="", encoding="utf-8") as fh:
                reader = csv.DictReader(fh)
                for line_no, row in enumerate(reader, start=2):
                    if not row or not row.get(required_field):
                        logger.warning(
                            "Skipping malformed CSV row in %s line %s", path.name, line_no
                        )
                        continue
                    rows.append(dict(row))
        except Exception as exc:  # pragma: no cover - defensive recovery
            logger.error("Failed loading CSV %s: %s", path.name, exc)
        return rows

    def load_image_metadata(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._load_rows(self.image_metadata_path, "image_id")
            parsed: list[dict[str, Any]] = []
            for row in rows:
                try:
                    item: dict[str, Any] = dict(row)
                    item["size_bytes"] = int(row.get("size_bytes", "0"))
                    parsed.append(item)
                except ValueError:
                    logger.warning("Skipping image_metadata row with invalid size: %s", row)
            return parsed

    def load_classification_history(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._load_rows(self.classification_history_path, "classification_id")
            parsed: list[dict[str, Any]] = []
            for row in rows:
                item: dict[str, Any] = dict(row)
                try:
                    item["processing_time"] = float(row.get("processing_time_ms", "0"))
                except ValueError:
                    item["processing_time"] = 0.0
                try:
                    item["total_detected"] = int(row.get("total_detected", "0"))
                except ValueError:
                    item["total_detected"] = 0
                raw_counts = row.get("counts_json") or "{}"
                try:
                    item["counts"] = json.loads(raw_counts)
                except json.JSONDecodeError:
                    item["counts"] = {}
                parsed.append(item)
            return parsed

    def load_command_history(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._load_rows(self.command_history_path, "command_id")
            parsed: list[dict[str, Any]] = []
            for row in rows:
                item: dict[str, Any] = dict(row)
                raw_payload = row.get("payload_json") or "{}"
                try:
                    item["payload"] = json.loads(raw_payload)
                except json.JSONDecodeError:
                    item["payload"] = {}
                try:
                    item["delivery_attempts"] = int(row.get("delivery_attempts", "0"))
                except ValueError:
                    item["delivery_attempts"] = 0
                item["cycle_id"] = row.get("cycle_id") or None
                item["classification"] = row.get("classification") or None
                item["destination_bin"] = row.get("destination_bin") or None
                item["delivered_at"] = row.get("delivered_at") or None
                item["acknowledged_at"] = row.get("acknowledged_at") or None
                item["ack_message"] = row.get("ack_message") or None
                item["result_image_id"] = row.get("result_image_id") or None
                item["status"] = (row.get("status") or "PENDING").upper()
                item["cycle_completed"] = str(row.get("cycle_completed", "")).lower() == "true"
                parsed.append(item)
            return parsed

    def load_sorting_events(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._load_rows(self.sorting_events_path, "sorting_event_id")
            parsed: list[dict[str, Any]] = []
            for row in rows:
                item: dict[str, Any] = dict(row)
                item["reported_by_firmware"] = (
                    str(row.get("reported_by_firmware", "")).lower() == "true"
                )
                parsed.append(item)
            return parsed

    def load_device_events(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._load_rows(self.device_events_path, "event_id")
            parsed: list[dict[str, Any]] = []
            for row in rows:
                item: dict[str, Any] = dict(row)
                raw_meta = row.get("metadata_json") or "{}"
                try:
                    item["metadata"] = json.loads(raw_meta)
                except json.JSONDecodeError:
                    item["metadata"] = {}
                parsed.append(item)
            return parsed

    def _append_row(self, path: Path, fields: list[str], row: dict[str, Any]) -> None:
        self._ensure_files()
        with path.open("a", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
            writer.writerow(row)
            fh.flush()
            os.fsync(fh.fileno())

    def _write_snapshot(
        self, path: Path, fields: list[str], rows: list[dict[str, Any]]
    ) -> None:
        self._ensure_files()
        tmp_path = path.with_suffix(".csv.tmp")
        with tmp_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            for row in rows:
                writer.writerow(row)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)

    def append_image_metadata(self, record: dict[str, Any]) -> None:
        with self._lock:
            self._append_row(self.image_metadata_path, IMAGE_METADATA_FIELDS, record)

    def append_classification(self, record: dict[str, Any]) -> None:
        row = {
            "classification_id": record["classification_id"],
            "cycle_id": record.get("cycle_id") or "",
            "image_id": record.get("image_id") or "",
            "device_id": record.get("device_id") or "",
            "classification": record["classification"],
            "confidence_note": record["confidence_note"],
            "classification_status": record["classification_status"],
            "destination_bin": record["destination_bin"],
            "processing_time_ms": record["processing_time"],
            "method": record.get("method", ""),
            "total_detected": record.get("total_detected", 0),
            "counts_json": json.dumps(record.get("counts") or {}),
            "classified_at": record["classified_at"],
        }
        with self._lock:
            self._append_row(
                self.classification_history_path, CLASSIFICATION_HISTORY_FIELDS, row
            )

    def append_sorting_event(self, event: dict[str, Any]) -> None:
        row = {
            "sorting_event_id": event["sorting_event_id"],
            "cycle_id": event.get("cycle_id") or "",
            "device_id": event["device_id"],
            "image_id": event.get("image_id") or "",
            "command_id": event.get("command_id") or "",
            "classification": event.get("classification") or "",
            "destination_bin": event.get("destination_bin") or "",
            "outcome": event["outcome"],
            "reported_by_firmware": "true" if event.get("reported_by_firmware") else "false",
            "notes": event.get("notes") or "",
            "timestamp": event["timestamp"],
        }
        with self._lock:
            self._append_row(self.sorting_events_path, SORTING_EVENTS_FIELDS, row)

    def buffer_event(self, event: dict[str, Any], flush_now: bool = True) -> None:
        row = {
            "event_id": event["event_id"],
            "device_id": event["device_id"],
            "event_type": event["event_type"],
            "severity": event["severity"],
            "message": event["message"],
            "metadata_json": json.dumps(event.get("metadata") or {}),
            "timestamp": event["timestamp"],
        }
        with self._lock:
            self._event_buffer.append(row)
            if flush_now or len(self._event_buffer) >= 10:
                self.flush_events()

    def flush_events(self) -> None:
        with self._lock:
            if not self._event_buffer:
                return
            self._ensure_files()
            with self.device_events_path.open("a", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=DEVICE_EVENTS_FIELDS)
                for row in self._event_buffer:
                    writer.writerow(row)
                fh.flush()
                os.fsync(fh.fileno())
            self._event_buffer.clear()

    def save_command_history(self, commands: list[dict[str, Any]]) -> None:
        rows = [
            {
                "command_id": cmd["command_id"],
                "device_id": cmd["device_id"],
                "cycle_id": cmd.get("cycle_id") or "",
                "command_type": cmd["command_type"],
                "classification": cmd.get("classification") or "",
                "destination_bin": cmd.get("destination_bin") or "",
                "payload_json": json.dumps(cmd.get("payload") or {}),
                "status": cmd["status"],
                "delivery_attempts": cmd.get("delivery_attempts", 0),
                "created_at": cmd["created_at"],
                "delivered_at": cmd.get("delivered_at") or "",
                "acknowledged_at": cmd.get("acknowledged_at") or "",
                "ack_message": cmd.get("ack_message") or "",
                "result_image_id": cmd.get("result_image_id") or "",
                "cycle_completed": "true" if cmd.get("cycle_completed") else "false",
            }
            for cmd in commands
        ]
        with self._lock:
            self._write_snapshot(
                self.command_history_path, COMMAND_HISTORY_FIELDS, rows
            )

    def flush_all(self) -> None:
        self.flush_events()
