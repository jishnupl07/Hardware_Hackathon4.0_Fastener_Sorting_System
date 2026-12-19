"""Classify M3/M4 nuts in one image, count each class, and send counts to ESP32.

Usage:
    py classifier.py path\\to\\image.jpg
    py classifier.py path\\to\\image.jpg --ip 10.225.134.50
    py classifier.py path\\to\\image.jpg --no-send
    py classifier.py path\\to\\image.jpg --save-overlay annotated.jpg

The ESP32 must be listening for UDP packets on port 4210 (as in the supplied
CameraWebServer_Test.ino). Set ESP32_IP in sender.py or pass --ip.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from sender import send_result

# Calibrated provisionally from the supplied sample images (320x240).
# M3 observed: 1554-1690 px; M4 observed: 2047-2161 px.
M3_M4_AREA_THRESHOLD = 1868
MIN_BLOB_AREA = 700
MAX_BLOB_AREA = 4500
MIN_BLOB_WIDTH = 25
MIN_BLOB_HEIGHT = 25
MIN_VALUE = 125
MAX_SATURATION = 125


def _segment_metal(bgr: np.ndarray) -> np.ndarray:
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    _, saturation, value = cv2.split(hsv)
    # Bright, relatively neutral pixels correspond to the reflective metal.
    mask = cv2.inRange(
        cv2.merge((value, saturation, value)),
        np.array([MIN_VALUE, 0, MIN_VALUE], dtype=np.uint8),
        np.array([255, MAX_SATURATION, 255], dtype=np.uint8),
    )
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    return cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=1)


def _find_nut_blobs(mask: np.ndarray) -> list[dict[str, Any]]:
    count, labels, stats, centroids = cv2.connectedComponentsWithStats(mask, 8)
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


def classify_image(image_path: str | Path) -> dict[str, Any]:
    image_path = Path(image_path)
    image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"Could not read image: {image_path}")

    blobs = _find_nut_blobs(_segment_metal(image))
    objects: list[dict[str, Any]] = []
    counts = {"M3": 0, "M4": 0, "UNCERTAIN": 0}

    for blob in blobs:
        if blob["clipped"]:
            label = "UNCERTAIN"
            confidence_note = "object touches image boundary; area may be incomplete"
        else:
            area = blob["metal_area_px"]
            label = "M3" if area < M3_M4_AREA_THRESHOLD else "M4"
            confidence_note = (
                "near area threshold; treat cautiously"
                if 1750 <= area <= 1980
                else "provisional match to supplied calibration samples"
            )
        counts[label] += 1
        objects.append({
            **blob,
            "classification": label,
            "confidence_note": confidence_note,
        })

    if not objects:
        status = "NO_NUT_DETECTED"
    elif counts["UNCERTAIN"]:
        status = "PARTIAL_OR_CLIPPED_OBJECT"
    else:
        status = "OK"

    return {
        "status": status,
        "image": image_path.name,
        "image_width": int(image.shape[1]),
        "image_height": int(image.shape[0]),
        "method": "HSV metal segmentation + connected-component area",
        "area_threshold_px": M3_M4_AREA_THRESHOLD,
        "counts": counts,
        "total_detected": len(objects),
        "objects": objects,
    }


def save_overlay(image_path: str | Path, result: dict[str, Any], output_path: str | Path) -> None:
    image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"Could not read image: {image_path}")

    colors = {"M3": (40, 200, 40), "M4": (220, 120, 20), "UNCERTAIN": (0, 165, 255)}
    for index, obj in enumerate(result["objects"], start=1):
        x, y, w, h = obj["bbox"]
        label = obj["classification"]
        color = colors[label]
        cv2.rectangle(image, (x, y), (x + w, y + h), color, 2)
        text = f'{label} area={obj["metal_area_px"]}px'
        cv2.putText(image, text, (max(2, x - 4), max(16, y - 7)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.42, color, 1, cv2.LINE_AA)

    counts = result["counts"]
    summary = f'M3: {counts["M3"]}   M4: {counts["M4"]}   Uncertain: {counts["UNCERTAIN"]}'
    cv2.rectangle(image, (0, 0), (image.shape[1], 24), (25, 25, 25), -1)
    cv2.putText(image, summary, (5, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.48,
                (255, 255, 255), 1, cv2.LINE_AA)
    if not cv2.imwrite(str(output_path), image):
        raise OSError(f"Could not save overlay to: {output_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Count M3/M4 nuts in an image and send counts to ESP32")
    parser.add_argument("image", help="Path to input image")
    parser.add_argument("--ip", help="ESP32 IP address; overrides ESP32_IP in sender.py")
    parser.add_argument("--no-send", action="store_true", help="Classify and print only; do not send UDP")
    parser.add_argument("--save-overlay", metavar="FILE", help="Save an annotated copy of the image")
    args = parser.parse_args()

    result = classify_image(args.image)
    counts = result["counts"]

    print("\n========== NUT CLASSIFICATION ==========")
    print(f'Image      : {result["image"]}')
    print(f'Status     : {result["status"]}')
    print(f'M3 count   : {counts["M3"]}')
    print(f'M4 count   : {counts["M4"]}')
    print(f'Uncertain  : {counts["UNCERTAIN"]}')
    print(f'Total      : {result["total_detected"]}')
    for i, obj in enumerate(result["objects"], start=1):
        print(f'Object {i}: {obj["classification"]}, area={obj["metal_area_px"]} px, bbox={obj["bbox"]}')
    print("========================================\n")

    # Send a compact packet that fits the ESP32's 512-byte receive buffer.
    packet = {
        "type": "nut_count_result",
        "status": result["status"],
        "m3_count": counts["M3"],
        "m4_count": counts["M4"],
        "uncertain_count": counts["UNCERTAIN"],
        "total": result["total_detected"],
        "image": result["image"],
    }

    if not args.no_send:
        send_result(packet, esp32_ip=args.ip)

    if args.save_overlay:
        save_overlay(args.image, result, args.save_overlay)
        print(f"Annotated image saved: {args.save_overlay}")


if __name__ == "__main__":
    main()
