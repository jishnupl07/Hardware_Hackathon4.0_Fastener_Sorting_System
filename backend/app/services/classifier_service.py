"""Modular experimental M3/M4 fastener classifier service.

Migrated from Board_Schematic_and_source_files/classifier.py.
Independent of FastAPI routes and free of any UDP transport logic.

NOTE: This HSV metal segmentation + connected-component area classifier is
PROVISIONAL and supports M3 and M4 only. Uncertain, clipped, near-threshold,
multi-class, or empty detections are explicitly returned as UNCERTAIN and
routed to the configured reject destination.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Calibrated provisionally from the supplied sample images (320x240).
# M3 observed: 1554-1690 px; M4 observed: 2047-2161 px.
M3_M4_AREA_THRESHOLD = 1868
NEAR_THRESHOLD_MIN = 1750
NEAR_THRESHOLD_MAX = 1980
MIN_BLOB_AREA = 700
MAX_BLOB_AREA = 4500
MIN_BLOB_WIDTH = 25
MIN_BLOB_HEIGHT = 25
MIN_VALUE = 125
MAX_SATURATION = 125


@dataclass(frozen=True)
class BinMapping:
    m3_bin: str = "BIN_M3"
    m4_bin: str = "BIN_M4"
    reject_bin: str = "BIN_REJECT"

    def destination_for(self, classification: str) -> str:
        if classification == "M3":
            return self.m3_bin
        if classification == "M4":
            return self.m4_bin
        return self.reject_bin


DEFAULT_BIN_MAPPING = BinMapping()


def _load_cv2_and_numpy() -> tuple[Any, Any]:
    import cv2  # noqa: PLC0415
    import numpy as np  # noqa: PLC0415

    return cv2, np


def _segment_metal(bgr: Any, cv2: Any, np: Any) -> Any:
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    _, saturation, value = cv2.split(hsv)
    # Bright, relatively neutral pixels correspond to reflective metal.
    mask = cv2.inRange(
        cv2.merge((value, saturation, value)),
        np.array([MIN_VALUE, 0, MIN_VALUE], dtype=np.uint8),
        np.array([255, MAX_SATURATION, 255], dtype=np.uint8),
    )
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    return cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=1)


def _find_nut_blobs(mask: Any, cv2: Any) -> list[dict[str, Any]]:
    count, _labels, stats, centroids = cv2.connectedComponentsWithStats(mask, 8)
    height, width = mask.shape
    blobs: list[dict[str, Any]] = []

    for label_id in range(1, count):
        x, y, w, h, area = (int(v) for v in stats[label_id])
        if not (MIN_BLOB_AREA <= area <= MAX_BLOB_AREA):
            continue
        if w < MIN_BLOB_WIDTH or h < MIN_BLOB_HEIGHT:
            continue
        aspect = w / float(h)
        if not 0.50 <= aspect <= 1.80:
            continue

        clipped = x <= 1 or y <= 1 or (x + w) >= width - 1 or (y + h) >= height - 1
        # Ignore small edge glare; preserve plausible clipped components as uncertain.
        if clipped and (area < 1100 or aspect > 1.50):
            continue

        cx, cy = centroids[label_id]
        blobs.append({
            "bbox": [x, y, w, h],
            "metal_area_px": area,
            "centroid": [round(float(cx), 1), round(float(cy), 1)],
            "aspect_ratio": round(aspect, 3),
            "clipped": bool(clipped),
        })

    blobs.sort(key=lambda item: item["centroid"][0])
    return blobs


def classify_image_raw(image_path: str | Path) -> dict[str, Any]:
    """Run the preserved HSV segmentation + connected-component M3/M4 detector."""
    cv2, np = _load_cv2_and_numpy()
    path = Path(image_path)
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"Could not read image: {path}")

    blobs = _find_nut_blobs(_segment_metal(image, cv2, np), cv2)
    objects: list[dict[str, Any]] = []
    counts = {"M3": 0, "M4": 0, "UNCERTAIN": 0}

    for blob in blobs:
        if blob["clipped"]:
            label = "UNCERTAIN"
            note = "object touches image boundary; area may be incomplete"
            near_threshold = False
        else:
            area = blob["metal_area_px"]
            near_threshold = NEAR_THRESHOLD_MIN <= area <= NEAR_THRESHOLD_MAX
            label = "M3" if area < M3_M4_AREA_THRESHOLD else "M4"
            note = (
                "near area threshold; treat cautiously"
                if near_threshold
                else "provisional match to supplied calibration samples"
            )
        counts[label] += 1
        objects.append({
            **blob,
            "classification": label,
            "confidence_note": note,
            "near_threshold": near_threshold,
        })

    if not objects:
        status = "NO_NUT_DETECTED"
    elif counts["UNCERTAIN"]:
        status = "PARTIAL_OR_CLIPPED_OBJECT"
    else:
        status = "OK"

    return {
        "status": status,
        "image": path.name,
        "image_width": int(image.shape[1]),
        "image_height": int(image.shape[0]),
        "method": "HSV metal segmentation + connected-component area (experimental M3/M4)",
        "area_threshold_px": M3_M4_AREA_THRESHOLD,
        "counts": counts,
        "total_detected": len(objects),
        "objects": objects,
    }


def classify_fastener_image(
    image_path: str | Path,
    cycle_id: str = "",
    image_id: str = "",
    bin_mapping: BinMapping = DEFAULT_BIN_MAPPING,
) -> dict[str, Any]:
    """Classify an image file and return a structured routing result.

    Guarantees that uncertain, empty, clipped, near-threshold, or conflicting
    multi-object detections are returned as ``UNCERTAIN`` and routed to the
    reject destination bin. Never silently coerces uncertain objects to M3/M4.
    """
    started = time.perf_counter()
    raw = classify_image_raw(image_path)
    elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)

    objects = raw["objects"]
    counts = raw["counts"]
    status = raw["status"]

    if not objects:
        classification = "UNCERTAIN"
        confidence_note = "no fastener detected in frame"
        classification_status = "NO_NUT_DETECTED"
    elif counts["UNCERTAIN"] > 0:
        classification = "UNCERTAIN"
        confidence_note = "partial or clipped object detected near image boundary"
        classification_status = "PARTIAL_OR_CLIPPED_OBJECT"
    elif counts["M3"] > 0 and counts["M4"] > 0:
        classification = "UNCERTAIN"
        confidence_note = "multiple conflicting classes detected in one frame (M3 and M4)"
        classification_status = "AMBIGUOUS_MULTI_OBJECT"
    elif len(objects) == 1 and objects[0].get("near_threshold"):
        classification = "UNCERTAIN"
        confidence_note = (
            f"area {objects[0]['metal_area_px']}px is inside uncertain band "
            f"({NEAR_THRESHOLD_MIN}-{NEAR_THRESHOLD_MAX}px)"
        )
        classification_status = "UNCERTAIN_NEAR_THRESHOLD"
    elif counts["M3"] > 0:
        classification = "M3"
        confidence_note = (
            "provisional M3 match based on HSV metal area calibration"
            if len(objects) == 1
            else f"{counts['M3']} provisional M3 objects detected"
        )
        classification_status = status
    elif counts["M4"] > 0:
        classification = "M4"
        confidence_note = (
            "provisional M4 match based on HSV metal area calibration"
            if len(objects) == 1
            else f"{counts['M4']} provisional M4 objects detected"
        )
        classification_status = status
    else:
        classification = "UNCERTAIN"
        confidence_note = "unable to determine fastener class"
        classification_status = "UNCERTAIN"

    destination_bin = bin_mapping.destination_for(classification)

    return {
        "cycle_id": cycle_id,
        "image_id": image_id,
        "classification": classification,
        "confidence_note": confidence_note,
        "classification_status": classification_status,
        "destination_bin": destination_bin,
        "processing_time": elapsed_ms,
        "method": raw["method"],
        "image_width": raw["image_width"],
        "image_height": raw["image_height"],
        "area_threshold_px": raw["area_threshold_px"],
        "counts": counts,
        "total_detected": raw["total_detected"],
        "objects": objects,
    }
