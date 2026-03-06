# duty-guard-ai Development Guidelines

Auto-generated from all feature plans. Last updated: 2026-03-07

## Active Technologies
- Python 3.12 (backend), TypeScript 5.x (frontend) + FastAPI (REST API), LightGBM (fatigue prediction), OR-Tools 9.x CP-SAT (schedule optimization), SHAP 0.44+ (explainability), React 18 (dashboard), SQLAlchemy 2.x (ORM), Alembic (migrations) (001-dutyguard-platform)
- PostgreSQL 16 (relational), Redis 7 (caching, pub/sub for alerts, session management) (001-dutyguard-platform)

- Python 3.12 (backend/ML), TypeScript 5.x (frontend) + FastAPI (REST API), scikit-learn + XGBoost (fatigue model), OR-Tools (schedule optimization), React 18 (dashboard frontend) (001-dutyguard-platform)

## Project Structure

```text
backend/
frontend/
tests/
```

## Commands

cd src [ONLY COMMANDS FOR ACTIVE TECHNOLOGIES][ONLY COMMANDS FOR ACTIVE TECHNOLOGIES] pytest [ONLY COMMANDS FOR ACTIVE TECHNOLOGIES][ONLY COMMANDS FOR ACTIVE TECHNOLOGIES] ruff check .

## Code Style

Python 3.12 (backend/ML), TypeScript 5.x (frontend): Follow standard conventions

## Recent Changes
- 001-dutyguard-platform: Added Python 3.12 (backend), TypeScript 5.x (frontend) + FastAPI (REST API), LightGBM (fatigue prediction), OR-Tools 9.x CP-SAT (schedule optimization), SHAP 0.44+ (explainability), React 18 (dashboard), SQLAlchemy 2.x (ORM), Alembic (migrations)

- 001-dutyguard-platform: Added Python 3.12 (backend/ML), TypeScript 5.x (frontend) + FastAPI (REST API), scikit-learn + XGBoost (fatigue model), OR-Tools (schedule optimization), React 18 (dashboard frontend)

<!-- MANUAL ADDITIONS START -->
<!-- MANUAL ADDITIONS END -->
