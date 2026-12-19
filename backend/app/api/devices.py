from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query, Request, Response, status
from fastapi.responses import FileResponse

from app.core.config import settings
from app.core.state_manager import (
    CommandConflictError,
    CommandNotFoundError,
    DuplicateImageError,
    state_manager,
)
from app.schemas.device import (
    ClassificationListResponse,
    ClassificationResultResponse,
    CommandAckRequest,
    CommandCreateRequest,
    CommandListResponse,
    CommandResponse,
    DeviceEventListResponse,
    DeviceEventResponse,
    DeviceListResponse,
    DeviceStatusResponse,
    HeartbeatRequest,
    ImageListResponse,
    ImageMetadataResponse,
    MachineStateResponse,
    SortingEventListResponse,
    SortingEventResponse,
)
from app.services.classifier_service import BinMapping, classify_fastener_image

router = APIRouter(prefix="/api/v1", tags=["devices"])
compat_router = APIRouter(tags=["compatibility"])

_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_JPEG_SOI = b"\xff\xd8"
_JPEG_EOI = b"\xff\xd9"
_ALLOWED_JPEG_TYPES = {"image/jpeg", "image/jpg"}


def _validate_identifier(value: str | None, field_name: str) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Missing required {field_name}",
        )
    if not _ID_PATTERN.match(cleaned):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {field_name}: must be 1-64 characters (alphanumeric, '.', '_', '-')",
        )
    return cleaned


def _format_image_response(record: dict) -> ImageMetadataResponse:
    return ImageMetadataResponse(
        image_id=record["image_id"],
        device_id=record["device_id"],
        cycle_id=record["cycle_id"],
        relative_path=record["relative_path"],
        image_url=f"/api/v1/images/{record['image_id']}",
        content_type=record["content_type"],
        size_bytes=record["size_bytes"],
        sha256=record["sha256"],
        source_endpoint=record["source_endpoint"],
        received_at=record["received_at"],
    )


async def _handle_jpeg_upload(
    request: Request,
    device_id_raw: str,
    cycle_id_raw: str | None,
    source_endpoint: str,
) -> ImageMetadataResponse:
    device_id = _validate_identifier(device_id_raw, "device_id")
    cycle_id = _validate_identifier(cycle_id_raw, "cycle_id (X-Cycle-ID header)")

    content_type_header = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
    if content_type_header not in _ALLOWED_JPEG_TYPES:
        state_manager.record_communication_error(
            device_id,
            f"Rejected image upload: unsupported content type '{content_type_header or 'missing'}'",
        )
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Content-Type must be image/jpeg",
        )

    body = await request.body()
    size_bytes = len(body)

    if size_bytes == 0:
        state_manager.record_communication_error(
            device_id, "Rejected image upload: empty request body"
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Empty JPEG payload",
        )

    if size_bytes < settings.min_image_size_bytes:
        state_manager.record_communication_error(
            device_id,
            f"Rejected image upload: payload too small ({size_bytes} bytes)",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"JPEG payload too small (minimum {settings.min_image_size_bytes} bytes)",
        )

    if size_bytes > settings.max_image_size_bytes:
        state_manager.record_communication_error(
            device_id,
            f"Rejected image upload: payload exceeds limit ({size_bytes} bytes)",
        )
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"JPEG payload exceeds maximum size of {settings.max_image_size_bytes} bytes",
        )

    if not body.startswith(_JPEG_SOI) or not body.endswith(_JPEG_EOI):
        state_manager.record_communication_error(
            device_id, "Rejected image upload: invalid or incomplete JPEG markers"
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or incomplete JPEG image (missing SOI/EOI markers)",
        )

    sha256 = hashlib.sha256(body).hexdigest()

    try:
        record = state_manager.save_image(
            device_id=device_id,
            cycle_id=cycle_id,
            image_bytes=body,
            content_type=content_type_header,
            sha256=sha256,
            source_endpoint=source_endpoint,
        )
    except DuplicateImageError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    return _format_image_response(record)


@router.get("/devices", response_model=DeviceListResponse)
def list_devices() -> DeviceListResponse:
    return DeviceListResponse(
        devices=[DeviceStatusResponse(**d) for d in state_manager.list_devices()]
    )


@router.post("/devices/{device_id}/heartbeat", response_model=DeviceStatusResponse)
def post_heartbeat(device_id: str, payload: HeartbeatRequest) -> DeviceStatusResponse:
    valid_device_id = _validate_identifier(device_id, "device_id")
    status_data = state_manager.record_heartbeat(
        device_id=valid_device_id,
        firmware_version=payload.firmware_version,
        wifi_rssi=payload.wifi_rssi,
        camera_initialized=payload.camera_initialized,
        last_error=payload.last_error,
        machine_state=payload.machine_state,
        bo_motor_state=payload.bo_motor_state,
        inspection_shutter_state=payload.inspection_shutter_state,
        chute_destination=payload.chute_destination,
        faults=payload.faults,
        cycle_id=payload.cycle_id,
        cycle_completed=payload.cycle_completed,
    )
    return DeviceStatusResponse(**status_data)


@router.get("/devices/{device_id}/status", response_model=DeviceStatusResponse)
def get_device_status(device_id: str) -> DeviceStatusResponse:
    valid_device_id = _validate_identifier(device_id, "device_id")
    return DeviceStatusResponse(**state_manager.get_device_status(valid_device_id))


@router.get("/devices/{device_id}/machine-state", response_model=MachineStateResponse)
def get_machine_state(device_id: str) -> MachineStateResponse:
    valid_device_id = _validate_identifier(device_id, "device_id")
    return MachineStateResponse(**state_manager.get_machine_state(valid_device_id))


@router.post(
    "/devices/esp32-cam/images",
    response_model=ImageMetadataResponse,
    status_code=status.HTTP_201_CREATED,
    summary="ESP32-CAM image upload using X-Cycle-ID and X-Device-ID headers",
)
async def upload_esp32_cam_image(request: Request) -> ImageMetadataResponse:
    device_id = request.headers.get("x-device-id") or settings.default_device_id
    cycle_id = request.headers.get("x-cycle-id")
    return await _handle_jpeg_upload(
        request=request,
        device_id_raw=device_id,
        cycle_id_raw=cycle_id,
        source_endpoint="/api/v1/devices/esp32-cam/images",
    )


@router.post(
    "/devices/{device_id}/images",
    response_model=ImageMetadataResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_device_image(
    device_id: str,
    request: Request,
) -> ImageMetadataResponse:
    cycle_id = request.headers.get("x-cycle-id")
    return await _handle_jpeg_upload(
        request=request,
        device_id_raw=device_id,
        cycle_id_raw=cycle_id,
        source_endpoint=f"/api/v1/devices/{device_id.strip()}/images",
    )


@router.post(
    "/devices/{device_id}/images/{image_id}/classify",
    response_model=ClassificationResultResponse,
)
def classify_device_image(
    device_id: str,
    image_id: str,
) -> ClassificationResultResponse:
    valid_device_id = _validate_identifier(device_id, "device_id")
    valid_image_id = _validate_identifier(image_id, "image_id")

    meta = state_manager.get_image_metadata(valid_image_id)
    file_path = state_manager.get_image_file_path(valid_image_id)
    if not meta or meta["device_id"] != valid_device_id or not file_path or not file_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Image '{valid_image_id}' not found for device '{valid_device_id}'",
        )

    bin_mapping = BinMapping(
        m3_bin=settings.bin_m3,
        m4_bin=settings.bin_m4,
        reject_bin=settings.bin_reject,
    )
    try:
        raw_result = classify_fastener_image(
            image_path=file_path,
            cycle_id=meta["cycle_id"],
            image_id=valid_image_id,
            bin_mapping=bin_mapping,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except ModuleNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Classifier dependency missing: {exc}",
        ) from exc

    stored = state_manager.record_classification(valid_device_id, raw_result)
    return ClassificationResultResponse(**stored)


@router.get(
    "/devices/{device_id}/classifications",
    response_model=ClassificationListResponse,
)
def list_device_classifications(
    device_id: str,
    limit: int = Query(default=25, ge=1, le=200),
) -> ClassificationListResponse:
    valid_device_id = _validate_identifier(device_id, "device_id")
    records = state_manager.list_classifications(device_id=valid_device_id, limit=limit)
    return ClassificationListResponse(
        device_id=valid_device_id,
        total=len(records),
        classifications=[ClassificationResultResponse(**rec) for rec in records],
    )


@router.get(
    "/devices/{device_id}/sorting-events",
    response_model=SortingEventListResponse,
)
def list_device_sorting_events(
    device_id: str,
    limit: int = Query(default=25, ge=1, le=200),
) -> SortingEventListResponse:
    valid_device_id = _validate_identifier(device_id, "device_id")
    events = state_manager.list_sorting_events(device_id=valid_device_id, limit=limit)
    return SortingEventListResponse(
        device_id=valid_device_id,
        total=len(events),
        events=[SortingEventResponse(**evt) for evt in events],
    )


@router.get("/devices/{device_id}/images", response_model=ImageListResponse)
def list_device_images(
    device_id: str,
    limit: int = Query(default=25, ge=1, le=200),
) -> ImageListResponse:
    valid_device_id = _validate_identifier(device_id, "device_id")
    images = state_manager.list_images(device_id=valid_device_id, limit=limit)
    return ImageListResponse(
        device_id=valid_device_id,
        total=len(images),
        images=[_format_image_response(img) for img in images],
    )


@router.get("/images/{image_id}")
def get_image_file(image_id: str) -> FileResponse:
    valid_image_id = _validate_identifier(image_id, "image_id")
    meta = state_manager.get_image_metadata(valid_image_id)
    file_path = state_manager.get_image_file_path(valid_image_id)
    if not meta or not file_path or not file_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Image '{valid_image_id}' not found",
        )
    return FileResponse(
        path=file_path,
        media_type=meta.get("content_type", "image/jpeg"),
        filename=f"{valid_image_id}.jpg",
    )


@router.post(
    "/devices/{device_id}/commands",
    response_model=CommandResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_device_command(
    device_id: str,
    payload: CommandCreateRequest,
) -> CommandResponse:
    valid_device_id = _validate_identifier(device_id, "device_id")
    try:
        cmd = state_manager.create_command(
            device_id=valid_device_id,
            command_type=payload.command_type,
            payload=payload.payload,
            cycle_id=payload.cycle_id,
            classification=payload.classification,
            destination_bin=payload.destination_bin,
        )
    except CommandConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return CommandResponse(**cmd)


@router.get("/devices/{device_id}/commands", response_model=CommandListResponse)
def list_device_commands(
    device_id: str,
    limit: int = Query(default=25, ge=1, le=200),
) -> CommandListResponse:
    valid_device_id = _validate_identifier(device_id, "device_id")
    commands = state_manager.list_commands(device_id=valid_device_id, limit=limit)
    return CommandListResponse(
        device_id=valid_device_id,
        total=len(commands),
        commands=[CommandResponse(**cmd) for cmd in commands],
    )


@router.get(
    "/devices/{device_id}/commands/next",
    response_model=CommandResponse,
    responses={status.HTTP_204_NO_CONTENT: {"description": "No pending command"}},
)
def get_next_device_command(device_id: str) -> Response | CommandResponse:
    valid_device_id = _validate_identifier(device_id, "device_id")
    cmd = state_manager.get_next_command(valid_device_id)
    if cmd is None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    return CommandResponse(**cmd)


@router.post(
    "/devices/{device_id}/commands/{command_id}/ack",
    response_model=CommandResponse,
)
def acknowledge_device_command(
    device_id: str,
    command_id: str,
    payload: CommandAckRequest,
) -> CommandResponse:
    valid_device_id = _validate_identifier(device_id, "device_id")
    valid_command_id = _validate_identifier(command_id, "command_id")
    try:
        cmd = state_manager.acknowledge_command(
            device_id=valid_device_id,
            command_id=valid_command_id,
            status=payload.status,
            message=payload.message,
            result_image_id=payload.result_image_id,
            cycle_completed=payload.cycle_completed,
            machine_state=payload.machine_state,
            bo_motor_state=payload.bo_motor_state,
            inspection_shutter_state=payload.inspection_shutter_state,
            chute_destination=payload.chute_destination,
        )
    except CommandNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except CommandConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return CommandResponse(**cmd)


@router.get("/devices/{device_id}/events", response_model=DeviceEventListResponse)
def list_device_events(
    device_id: str,
    limit: int = Query(default=25, ge=1, le=200),
) -> DeviceEventListResponse:
    valid_device_id = _validate_identifier(device_id, "device_id")
    events = state_manager.list_events(device_id=valid_device_id, limit=limit)
    return DeviceEventListResponse(
        device_id=valid_device_id,
        total=len(events),
        events=[DeviceEventResponse(**evt) for evt in events],
    )


@compat_router.post(
    "/capture",
    response_model=ImageMetadataResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Temporary compatibility endpoint for legacy ESP32-CAM test firmware",
)
async def compat_capture(request: Request) -> ImageMetadataResponse:
    device_id = request.headers.get("x-device-id") or settings.default_device_id
    cycle_id = request.headers.get("x-cycle-id")
    if not cycle_id or not cycle_id.strip():
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S%f")
        cycle_id = f"compat-{stamp}"
    return await _handle_jpeg_upload(
        request=request,
        device_id_raw=device_id,
        cycle_id_raw=cycle_id,
        source_endpoint="/capture",
    )
