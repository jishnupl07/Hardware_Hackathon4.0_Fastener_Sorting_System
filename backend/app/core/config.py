import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BACKEND_DIR = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv(
        "APP_NAME",
        "Intelligent Fastener Sorting and Kitting System",
    )
    api_version: str = os.getenv("API_VERSION", "0.3.0")
    environment: str = os.getenv("ENVIRONMENT", "development")
    development_phase: str = "INTEGRATION — CAMERA, CLASSIFIER & COMMANDS"
    host: str = os.getenv("APP_HOST", "127.0.0.1")
    port: int = int(os.getenv("APP_PORT", "8000"))
    storage_backend: str = "csv"
    cors_origins_raw: str = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    )
    default_device_id: str = os.getenv("DEFAULT_DEVICE_ID", "esp32-cam-01")
    heartbeat_timeout_seconds: int = int(os.getenv("HEARTBEAT_TIMEOUT_SECONDS", "15"))
    command_timeout_seconds: int = int(os.getenv("COMMAND_TIMEOUT_SECONDS", "30"))
    min_image_size_bytes: int = int(os.getenv("MIN_IMAGE_SIZE_BYTES", "100"))
    max_image_size_bytes: int = int(os.getenv("MAX_IMAGE_SIZE_BYTES", str(5 * 1024 * 1024)))
    bin_m3: str = os.getenv("BIN_M3", "BIN_M3")
    bin_m4: str = os.getenv("BIN_M4", "BIN_M4")
    bin_reject: str = os.getenv("BIN_REJECT", "BIN_REJECT")
    images_dir: Path = Path(
        os.getenv("IMAGES_DIR", str(BACKEND_DIR / "data" / "images"))
    )
    csv_dir: Path = Path(
        os.getenv("CSV_DIR", str(BACKEND_DIR / "app" / "storage" / "csv_files"))
    )

    @property
    def cors_origins(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_origins_raw.split(",")
            if origin.strip()
        ]


settings = Settings()
