from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

AllowedCommandType = Literal["PING", "CAPTURE_TEST", "DISPENSE_PERMISSION"]
CommandStatus = Literal["PENDING", "DELIVERED", "ACKNOWLEDGED", "FAILED"]
CommandAckStatus = Literal["ACKNOWLEDGED", "FAILED"]


class HeartbeatRequest(BaseModel):
    firmware_version: str | None = Field(default=None, max_length=64)
    wifi_rssi: int | None = Field(default=None, ge=-130, le=0)
    camera_initialized: bool | None = None
    last_error: str | None = Field(default=None, max_length=256)
    machine_state: str | None = Field(default=None, max_length=64)
    bo_motor_state: str | None = Field(default=None, max_length=64)
    inspection_shutter_state: str | None = Field(default=None, max_length=64)
    chute_destination: str | None = Field(default=None, max_length=64)
    faults: list[str] | None = None
    cycle_id: str | None = Field(default=None, max_length=64)
    cycle_completed: bool | None = None


class DeviceStatusResponse(BaseModel):
    device_id: str
    connection_state: Literal["online", "offline"]
    is_online: bool
    last_heartbeat: str | None
    heartbeat_timeout_seconds: int
    firmware_version: str | None
    wifi_rssi: int | None
    camera_initialized: bool | None
    last_image_upload: str | None
    last_error: str | None
    images_count: int
    safety_note: str


class DeviceListResponse(BaseModel):
    devices: list[DeviceStatusResponse]


class ImageMetadataResponse(BaseModel):
    image_id: str
    device_id: str
    cycle_id: str
    relative_path: str
    image_url: str
    content_type: str
    size_bytes: int
    sha256: str
    source_endpoint: str
    received_at: str


class ImageListResponse(BaseModel):
    device_id: str
    total: int
    images: list[ImageMetadataResponse]


class ClassificationResultResponse(BaseModel):
    classification_id: str
    cycle_id: str
    image_id: str
    device_id: str
    classification: str
    confidence_note: str
    classification_status: str
    destination_bin: str
    processing_time: float
    method: str
    total_detected: int
    counts: dict[str, int]
    classified_at: str


class ClassificationListResponse(BaseModel):
    device_id: str
    total: int
    classifications: list[ClassificationResultResponse]


class CommandCreateRequest(BaseModel):
    command_type: AllowedCommandType
    cycle_id: str | None = Field(default=None, max_length=64)
    classification: str | None = Field(default=None, max_length=32)
    destination_bin: str | None = Field(default=None, max_length=64)
    payload: dict[str, Any] = Field(default_factory=dict)


class CommandResponse(BaseModel):
    command_id: str
    device_id: str
    cycle_id: str | None = None
    command_type: AllowedCommandType
    classification: str | None = None
    destination_bin: str | None = None
    payload: dict[str, Any]
    status: CommandStatus
    delivery_attempts: int
    created_at: str
    delivered_at: str | None = None
    acknowledged_at: str | None = None
    ack_message: str | None = None
    result_image_id: str | None = None
    cycle_completed: bool = False


class CommandListResponse(BaseModel):
    device_id: str
    total: int
    commands: list[CommandResponse]


class CommandAckRequest(BaseModel):
    status: str = Field(description="ACKNOWLEDGED or FAILED (case-insensitive)")
    message: str | None = Field(default=None, max_length=256)
    result_image_id: str | None = Field(default=None, max_length=64)
    cycle_completed: bool = False
    machine_state: str | None = Field(default=None, max_length=64)
    bo_motor_state: str | None = Field(default=None, max_length=64)
    inspection_shutter_state: str | None = Field(default=None, max_length=64)
    chute_destination: str | None = Field(default=None, max_length=64)


class SortingEventResponse(BaseModel):
    sorting_event_id: str
    cycle_id: str | None = None
    device_id: str
    image_id: str | None = None
    command_id: str | None = None
    classification: str | None = None
    destination_bin: str | None = None
    outcome: str
    reported_by_firmware: bool
    notes: str | None = None
    timestamp: str


class SortingEventListResponse(BaseModel):
    device_id: str
    total: int
    events: list[SortingEventResponse]


class MachineStateResponse(DeviceStatusResponse):
    current_cycle_id: str | None = None
    machine_state: str
    bo_motor_state: str
    inspection_shutter_state: str
    chute_destination: str | None = None
    current_classification: dict[str, Any] | None = None
    last_captured_image: dict[str, Any] | None = None
    last_command: dict[str, Any] | None = None
    last_acknowledgement: dict[str, Any] | None = None
    cycle_completion_status: str
    faults: list[str]


class DeviceEventResponse(BaseModel):
    event_id: str
    device_id: str
    event_type: str
    severity: str
    message: str
    metadata: dict[str, Any]
    timestamp: str


class DeviceEventListResponse(BaseModel):
    device_id: str
    total: int
    events: list[DeviceEventResponse]
