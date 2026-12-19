"""Classify M3/M4 nuts in one image, count each class, and send counts to ESP32.

Usage:
    py classifier.py path\\to\\image.jpg
    py classifier.py path\\to\\image.jpg --ip 10.225.134.50
    py classifier.py path\\to\\image.jpg --no-send
    py classifier.py path\\to\\image.jpg --save-overlay annotated.jpg

How it works (tuned on 320x240 frames from the current top-down camera):
  1. Find the tan wooden platform disc (Lab b channel high, bright) and keep
     only its interior, so the black rubber ring, the acrylic box and the
     background are ignored.
  2. Inside the disc, the steel nut is the only thing that is *neutral/bluish*
     (Lab b drops to ~118-126 vs ~140 for wood). Threshold on b, not on
     brightness: the wood is just as bright as the nut, so brightness fails.
  3. Take each blob's CONVEX HULL, so the nut's hole and glare gaps do not
     shrink the measured size, then classify on the hull's equivalent diameter.

Measured calibration (hull equivalent diameter, px):
    M3: 38.8 - 39.3     M4: 60.1 - 61.7     threshold: 50
"""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from sender import send_result

# ---- Platform (wood disc) detection ---------------------------------------
WOOD_MIN_B = 133          # Lab b of wood ~139-141
WOOD_MIN_L = 150
DISC_ERODE_PX = 15        # shrink disc so its rim/shadow is never scanned

# ---- Nut (metal) detection -------------------------------------------------
METAL_MAX_B = 131         # Lab b of nut pixels ~118-126
MIN_HULL_AREA = 700       # px^2, rejects specks and grain
MAX_HULL_AREA = 4500
MIN_DIAMETER = 28         # px, bounding box
ASPECT_RANGE = (0.75, 1.33)   # a nut seen from above is ~round; rim glare is not
MIN_FILL = 0.40           # metal pixels / hull area (a nut is a ring, not a speck)

# ---- M3 / M4 decision --------------------------------------------------------
# Hull equivalent diameter: M3 ~39 px, M4 ~61 px. Midpoint = 50 px.
M3_M4_DIAMETER_THRESHOLD = 50.0
UNCERTAIN_BAND = 4.0      # +/- px around threshold flagged as borderline


def _find_platform(lab: np.ndarray) -> np.ndarray:
    """Filled mask of the wooden disc (largest warm bright region)."""
    lightness, b = lab[..., 0], lab[..., 2]
    wood = ((b >= WOOD_MIN_B) & (lightness > WOOD_MIN_L)).astype(np.uint8) * 255
    wood = cv2.morphologyEx(
        wood, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(wood, 8)
    if count <= 1:
        return np.zeros_like(wood)
    best = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    contours, _ = cv2.findContours(
        (labels == best).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    disc = np.zeros_like(wood)
    cv2.drawContours(disc, [cv2.convexHull(max(contours, key=cv2.contourArea))], -1, 255, -1)
    return disc


def _segment_metal(bgr: np.ndarray) -> np.ndarray:
    lab = cv2.cvtColor(cv2.GaussianBlur(bgr, (3, 3), 0), cv2.COLOR_BGR2LAB)
    disc = _find_platform(lab)
    inner = cv2.erode(
        disc, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (DISC_ERODE_PX, DISC_ERODE_PX)))
    mask = ((lab[..., 2] < METAL_MAX_B) & (inner > 0)).astype(np.uint8) * 255
    return cv2.morphologyEx(
        mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))


def _find_nut_blobs(mask: np.ndarray) -> list[dict[str, Any]]:
    count, labels, stats, centroids = cv2.connectedComponentsWithStats(mask, 8)
    blobs: list[dict[str, Any]] = []

    for label_id in range(1, count):
        x, y, w, h, area = (int(v) for v in stats[label_id])
        if w < MIN_DIAMETER or h < MIN_DIAMETER:
            continue
        aspect = w / float(h)
        if not ASPECT_RANGE[0] <= aspect <= ASPECT_RANGE[1]:
            continue

        contours, _ = cv2.findContours(
            (labels == label_id).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        hull = cv2.convexHull(max(contours, key=cv2.contourArea))
        hull_area = float(cv2.contourArea(hull))
        if not MIN_HULL_AREA <= hull_area <= MAX_HULL_AREA:
            continue
        if area / hull_area < MIN_FILL:
            continue

        cx, cy = centroids[label_id]
        blobs.append({
            "bbox": [x, y, w, h],
            "metal_area_px": area,
            "hull_area_px": round(hull_area, 1),
            "diameter_px": round(float(np.sqrt(4.0 * hull_area / np.pi)), 1),
            "centroid": [round(float(cx), 1), round(float(cy), 1)],
            "aspect_ratio": round(aspect, 3),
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
        diameter = blob["diameter_px"]
        label = "M3" if diameter < M3_M4_DIAMETER_THRESHOLD else "M4"
        if abs(diameter - M3_M4_DIAMETER_THRESHOLD) <= UNCERTAIN_BAND:
            label = "UNCERTAIN"
            note = "diameter close to M3/M4 threshold; check lighting/position"
        else:
            note = "clear size match to calibration samples"
        counts[label] += 1
        objects.append({**blob, "classification": label, "confidence_note": note})

    if not objects:
        status = "NO_NUT_DETECTED"
    elif counts["UNCERTAIN"]:
        status = "BORDERLINE_OBJECT"
    else:
        status = "OK"

    return {
        "status": status,
        "image": image_path.name,
        "image_width": int(image.shape[1]),
        "image_height": int(image.shape[0]),
        "method": "Lab-b metal segmentation inside wood disc + convex-hull diameter",
        "diameter_threshold_px": M3_M4_DIAMETER_THRESHOLD,
        "counts": counts,
        "total_detected": len(objects),
        "objects": objects,
    }


def save_overlay(image_path: str | Path, result: dict[str, Any], output_path: str | Path) -> None:
    image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"Could not read image: {image_path}")

    colors = {"M3": (40, 200, 40), "M4": (220, 120, 20), "UNCERTAIN": (0, 165, 255)}
    for obj in result["objects"]:
        x, y, w, h = obj["bbox"]
        label = obj["classification"]
        color = colors[label]
        cv2.rectangle(image, (x, y), (x + w, y + h), color, 2)
        cv2.putText(image, f'{label} d={obj["diameter_px"]}px', (max(2, x - 4), max(30, y - 7)),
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
        print(f'Object {i}: {obj["classification"]}, diameter={obj["diameter_px"]} px, '
              f'metal_area={obj["metal_area_px"]} px, bbox={obj["bbox"]}')
    print("========================================\n")

    # Compact packet that fits the ESP32's 512-byte receive buffer.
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
