# Intelligent Fastener Sorting and Kitting System

Software foundation for an automated fastener sorting and kitting machine operated via a single **ESP32-CAM** over local Wi-Fi, with a **FastAPI** backend running on a laptop and a **React + TypeScript** frontend (later packaged for Android via Capacitor).

## Current Status

- **Phase:** `INITIAL SETUP`
- **Machine Connection:** `NOT CONNECTED`
- See [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md) for details.

## Repository Structure

```text
FSS-Software/
├── AGENTS.md                 # Permanent architectural rules
├── README.md                 # Project overview and startup guide
├── docs/                     # Architecture, hardware, API, and workflow docs
├── backend/                  # FastAPI + Uvicorn backend
│   ├── app/
│   │   ├── main.py
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   └── storage/csv_files/
│   ├── tests/
│   └── requirements.txt
├── frontend/                 # React + TypeScript + Vite + Plain CSS
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── layouts/
│   │   ├── services/
│   │   ├── hooks/
│   │   ├── types/
│   │   └── styles/
│   ├── public/
│   ├── package.json
│   └── vite.config.ts
├── hardware/                 # Future ESP32-CAM firmware notes
└── data/images/              # Future captured fastener images
```

## Getting Started

Run the backend and frontend in separate terminals.

### 1. Start the Backend (FastAPI + Uvicorn)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

To allow other devices on the local Wi-Fi network (such as an ESP32-CAM or mobile device) to reach the backend later, pass `--host 0.0.0.0` or set `APP_HOST=0.0.0.0` in `backend/.env`.

Verify the backend:
- Health: `http://localhost:8000/api/v1/health`
- System Info: `http://localhost:8000/api/v1/system/info`
- API Docs: `http://localhost:8000/docs`

### 2. Start the Frontend (React + Vite)

```powershell
cd frontend
npm install
npm run dev
```

Open the URL printed by Vite (typically `http://localhost:5173`).

Configure the backend URL via `frontend/.env`:

```env
VITE_API_BASE_URL=http://localhost:8000
```

## Running Tests

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
pytest
```

## Documentation

- [AGENTS.md](AGENTS.md) — Architectural rules and constraints
- [docs/SOFTWARE_ARCHITECTURE.md](docs/SOFTWARE_ARCHITECTURE.md)
- [docs/HARDWARE_INTERFACE.md](docs/HARDWARE_INTERFACE.md)
- [docs/API_CONTRACT.md](docs/API_CONTRACT.md)
- [docs/DATA_STRUCTURE.md](docs/DATA_STRUCTURE.md)
- [docs/CSV_STORAGE_DESIGN.md](docs/CSV_STORAGE_DESIGN.md)
- [docs/PRODUCTION_WORKFLOWS.md](docs/PRODUCTION_WORKFLOWS.md)
- [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md)
- [docs/TESTING_STRATEGY.md](docs/TESTING_STRATEGY.md)
