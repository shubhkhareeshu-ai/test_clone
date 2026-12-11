# Autonomous AI Media Studio

Self-learning, research-driven, multi-channel AI Media Operating System (built on `PRD.md` v2.3 & `TECH_ARCHITECTURE.md` v1.1).

## Architecture Overview
- **Backend (`backend/`)**: Python / FastAPI modular monolith + split background workers (`general`, `intelligence`, `media`, `analytics`)
- **Frontend (`frontend/`)**: React + TypeScript + Vite + Tailwind CSS + TanStack Query + Zustand
- **Data Layer**: PostgreSQL + `pgvector`, Redis, S3-compatible Object Storage (MinIO locally / R2 or S3 for production)
- **Media Engine**: FFmpeg + `ffprobe` + `faster-whisper`

## Quick Start (Docker Compose)
1. Copy `.env.example` to `.env` and fill in secrets/keys.
2. Run:
   ```bash
   docker compose up --build
   ```

## Local Development (Without Docker)
### Backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

## Documentation
- [PRD.md](PRD.md) — Product Requirements v2.3
- [TECH_ARCHITECTURE.md](TECH_ARCHITECTURE.md) — Technical Architecture Blueprint v1.1
