# DutyGuard AI — Backend

AI-driven platform to prevent doctor burnout and optimize hospital workforce scheduling.

## Tech Stack

- Python 3.12+ / FastAPI
- PostgreSQL 16 / SQLAlchemy 2.x / Alembic
- LightGBM / SHAP / OR-Tools CP-SAT
- Redis 7

## Development

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
uvicorn src.main:app --reload
```
