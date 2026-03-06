# Quickstart: DutyGuard AI Platform

**Feature**: `001-dutyguard-platform` | **Date**: 2026-03-07

## Prerequisites

- Python 3.12+
- Node.js 20+ and npm 10+
- Docker and Docker Compose
- PostgreSQL 16 (provided via Docker)
- Redis 7 (provided via Docker)

## 1. Clone and Setup

```bash
git clone <repo-url> duty-guard-ai
cd duty-guard-ai
git checkout 001-dutyguard-platform
```

## 2. Start Infrastructure

```bash
docker-compose up -d postgres redis
```

This starts PostgreSQL on port 5432 and Redis on port 6379.

## 3. Backend Setup

```bash
cd backend

# Create virtual environment
python -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -e ".[dev]"

# Run database migrations
alembic upgrade head

# Seed default compliance rules (optional)
python -m src.cli.seed --default-rules

# Start backend server
uvicorn src.main:app --reload --port 8000
```

Backend API is now available at `http://localhost:8000`.  
API docs at `http://localhost:8000/docs` (Swagger UI).

## 4. Frontend Setup

```bash
cd frontend

# Install dependencies
npm install

# Start development server
npm run dev
```

Dashboard is now available at `http://localhost:5173`.

## 5. Verify Installation

```bash
# Health check
curl http://localhost:8000/api/v1/health

# Expected response:
# {"status": "healthy", "database": "connected", "redis": "connected"}
```

## 6. Load Sample Data

```bash
cd backend
source .venv/bin/activate

# Load sample hospital, doctors, and historical roster data
python -m src.cli.seed --sample-data

# Trigger fatigue assessment for all doctors
curl -X POST http://localhost:8000/api/v1/hospitals/{hospital_id}/fatigue/assess
```

## 7. Run Tests

```bash
# Backend tests (from backend/)
pytest                                    # All tests
pytest tests/unit/                        # Unit tests only
pytest tests/integration/                 # Integration tests
pytest tests/contract/                    # API contract tests
pytest tests/model_validation/            # ML model validation

# Frontend tests (from frontend/)
npm test                                  # All tests
npm run test:coverage                     # With coverage report
```

## 8. Full Docker Setup (Alternative)

To run everything in Docker without local Python/Node:

```bash
docker-compose up -d
```

This starts all services:

- Backend API: `http://localhost:8000`
- Frontend: `http://localhost:5173`
- PostgreSQL: `localhost:5432`
- Redis: `localhost:6379`

## Key Environment Variables

| Variable                     | Default                                                     | Description                             |
| ---------------------------- | ----------------------------------------------------------- | --------------------------------------- |
| `DATABASE_URL`               | `postgresql://dutyguard:dutyguard@localhost:5432/dutyguard` | PostgreSQL connection string            |
| `REDIS_URL`                  | `redis://localhost:6379/0`                                  | Redis connection string                 |
| `SECRET_KEY`                 | (required)                                                  | JWT signing key                         |
| `FATIGUE_HIGH_THRESHOLD`     | `70`                                                        | Score threshold for HIGH risk level     |
| `FATIGUE_MODERATE_THRESHOLD` | `40`                                                        | Score threshold for MODERATE risk level |
| `MAX_SOLVE_TIME_SECONDS`     | `60`                                                        | Default optimizer time limit            |
| `LOG_LEVEL`                  | `INFO`                                                      | Application log level                   |

## Development Workflow

1. Implement feature
2. Write tests for safety-critical modules (fatigue prediction, compliance engine) after implementation
3. Run tests, verify they pass
4. Run linting: `ruff check .` (backend), `npm run lint` (frontend)
5. Commit with descriptive message referencing the relevant principle for safety-critical changes
