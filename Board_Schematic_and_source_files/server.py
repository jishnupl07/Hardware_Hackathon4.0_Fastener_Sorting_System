from fastapi import FastAPI, Request, HTTPException
from pathlib import Path
from datetime import datetime
from threading import Lock
import uvicorn

app = FastAPI(title="ESP32-S-CAM Image Receiver")
SAVE_DIR = Path(__file__).resolve().parent / "captured_images"
SAVE_DIR.mkdir(parents=True, exist_ok=True)
save_lock = Lock()
image_count = 0

@app.get("/")
def status():
    return {
        "status": "running",
        "message": "ESP32-S-CAM receiver ready",
        "saved_directory": str(SAVE_DIR),
        "images_received_this_run": image_count,
    }

@app.post("/capture")
async def receive_image(request: Request):
    global image_count
    cycle_id = request.headers.get("X-Cycle-ID", "")
    if not cycle_id.isdigit():
        raise HTTPException(status_code=400, detail="Missing or invalid X-Cycle-ID")

    image_data = await request.body()
    if len(image_data) < 4 or not image_data.startswith(b"\xff\xd8") or not image_data.endswith(b"\xff\xd9"):
        raise HTTPException(status_code=400, detail="Request body is not a complete JPEG")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    filename = f"capture_{int(cycle_id):08d}_{timestamp}.jpg"

    with save_lock:
        (SAVE_DIR / filename).write_bytes(image_data)
        image_count += 1
        count = image_count

    print(f"[{count}] Saved {filename} ({len(image_data)} bytes)", flush=True)
    return {"status": "success", "cycle_id": int(cycle_id), "filename": filename, "size": len(image_data)}

if __name__ == "__main__":
    print(f"Saving incoming JPEGs to: {SAVE_DIR}")
    uvicorn.run(app, host="0.0.0.0", port=8000)
