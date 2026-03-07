# Implementation Plan: DutyGuard AI Platform

**Branch**: `001-dutyguard-platform` | **Date**: 2026-03-07 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/001-dutyguard-platform/spec.md`

## Summary

AI-driven platform to prevent doctor burnout and optimize hospital workforce scheduling for Philippine hospitals. Uses LightGBM for fatigue risk prediction, OR-Tools CP-SAT for constraint-based schedule optimization, and SHAP for explainable AI outputs. React 18 dashboard for administrators. Targets 2–5 pilot hospitals with 50–200 doctors each.

## Technical Context

**Language/Version**: Python 3.12 (backend), TypeScript 5.x (frontend)
**Primary Dependencies**: FastAPI (REST API), LightGBM (fatigue prediction), OR-Tools 9.x CP-SAT (schedule optimization), SHAP 0.44+ (explainability), React 18 (dashboard), SQLAlchemy 2.x (ORM), Alembic (migrations)
**Storage**: PostgreSQL 16 (relational), Redis 7 (caching, pub/sub for alerts, session management)
**Testing**: pytest (backend), Vitest (frontend) — tests after implementation for safety-critical modules only
**Target Platform**: Linux server (Docker), single-region deployment
**Project Type**: web-service (backend API + frontend SPA)
**Performance Goals**: Dashboard load <3s for 200 doctors (SC-004); fatigue assessment batch for 200 doctors <30s; schedule generation <120s for 200 doctors over 7 days; compliance alerts <60s (SC-003)
**Constraints**: 99.5% uptime (SC-008), <1hr RTO, DPA RA 10173 compliance, no individual patient data stored
**Scale/Scope**: Initial pilot: 2–5 hospitals, 50–200 doctors per hospital; rollout target: 100+ hospitals nationwide

## Constitution Check

_GATE: Must pass before Phase 0 research. Re-check after Phase 1 design._

| #   | Principle                     | Status  | Evidence                                                                                                                                                                  |
| --- | ----------------------------- | ------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| I   | Patient Safety First          | ✅ PASS | Fatigue thresholds are hard constraints in the optimizer (FR-001, FR-002). System flags understaffing rather than compromising rest hours (Edge Case 1).                  |
| II  | Data-Driven Decisions         | ✅ PASS | All predictions backed by historical/real-time data (FR-001, FR-005). Model accuracy tracked (FR-009, SC-001). No hard-coded heuristics for final scoring.                |
| III | Compliance by Design          | ✅ PASS | Duty-hour rules enforced as hard constraints (FR-003). Violations logged immutably (FR-007). Alerts generated proactively (FR-010).                                       |
| IV  | Transparency & Explainability | ✅ PASS | All predictions include human-readable explanations (FR-006, SC-007). Dashboard surfaces contributing factors alongside heatmaps (US4).                                   |
| V   | Proactive Over Reactive       | ✅ PASS | Forward-looking fatigue projections in schedule generation (US2). Alerts fire before fatigued doctor's next shift (FR-010). Demand forecasting from patient inflow (US1). |

**Gate Result**: ALL PASS — proceed to Phase 0.

### Post-Design Re-evaluation (after Phase 1)

| #   | Principle                     | Status  | Post-Design Evidence                                                                                                                                                  |
| --- | ----------------------------- | ------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| I   | Patient Safety First          | ✅ PASS | Shift.duration ≤ 24h hard validation (data-model); ComplianceRule enforces MAX_CONSECUTIVE_HOURS as CRITICAL; API returns 409 on publish with unresolved violations   |
| II  | Data-Driven Decisions         | ✅ PASS | LightGBM on real institutional data (research.md); GET /model/metrics tracks precision, recall, calibration, brier score; cold-start via population prior             |
| III | Compliance by Design          | ✅ PASS | ComplianceRule entity with hard enforcement; AuditLog append-only table; POST /compliance/check returns violations; schedule publish blocked on violations            |
| IV  | Transparency & Explainability | ✅ PASS | FatigueAssessment.contributing_factors JSONB ≥3 items; SHAP factor breakdowns in API with human_label; dashboard hierarchy: heatmap → summary → detail → audit        |
| V   | Proactive Over Reactive       | ✅ PASS | POST /fatigue/assess generates predictions before shifts; optimizer uses forward-looking projections; doctor detail shows projected_fatigue_after for upcoming shifts |

**Post-Design Gate Result**: ALL PASS — design is constitution-compliant.

## Project Structure

### Documentation (this feature)

```text
specs/001-dutyguard-platform/
├── plan.md              # This file (/speckit.plan command output)
├── research.md          # Phase 0 output (/speckit.plan command)
├── data-model.md        # Phase 1 output (/speckit.plan command)
├── quickstart.md        # Phase 1 output (/speckit.plan command)
├── contracts/           # Phase 1 output (/speckit.plan command)
│   └── rest-api.md      # REST API contracts
└── tasks.md             # Phase 2 output (/speckit.tasks command - NOT created by /speckit.plan)
```

### Source Code (repository root)

```text
backend/
├── src/
│   ├── main.py              # FastAPI application entry point
│   ├── config.py            # Settings and environment config
│   ├── models/              # SQLAlchemy ORM models
│   │   ├── hospital.py
│   │   ├── doctor.py
│   │   ├── schedule.py
│   │   ├── shift.py
│   │   ├── fatigue.py
│   │   ├── compliance.py
│   │   ├── alert.py
│   │   ├── ingestion.py
│   │   ├── user.py
│   │   └── audit.py
│   ├── api/                 # FastAPI routers
│   │   ├── v1/
│   │   │   ├── fatigue.py
│   │   │   ├── schedules.py
│   │   │   ├── compliance.py
│   │   │   ├── dashboard.py
│   │   │   ├── ingestion.py
│   │   │   ├── auth.py
│   │   │   └── health.py
│   │   └── dependencies.py
│   ├── services/            # Business logic
│   │   ├── fatigue_service.py
│   │   ├── schedule_service.py
│   │   ├── compliance_service.py
│   │   ├── ingestion_service.py
│   │   └── auth_service.py
│   ├── ml/                  # Machine learning
│   │   ├── fatigue_model.py
│   │   ├── feature_engineering.py
│   │   ├── explainability.py
│   │   └── training.py
│   ├── optimizer/           # Schedule optimization
│   │   ├── solver.py
│   │   ├── constraints.py
│   │   └── objective.py
│   └── cli/                 # CLI utilities
│       └── seed.py
├── alembic/                 # Database migrations
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── contract/
│   └── model_validation/
├── pyproject.toml
└── Dockerfile

frontend/
├── src/
│   ├── App.tsx
│   ├── main.tsx
│   ├── components/
│   │   ├── FatigueHeatmap.tsx
│   │   ├── AlertPanel.tsx
│   │   ├── ScheduleView.tsx
│   │   ├── DoctorDetail.tsx
│   │   └── DataIngestion.tsx
│   ├── pages/
│   │   ├── Dashboard.tsx
│   │   ├── ScheduleManager.tsx
│   │   ├── ComplianceMonitor.tsx
│   │   ├── DataUpload.tsx
│   │   └── Login.tsx
│   ├── services/
│   │   ├── api.ts
│   │   └── auth.ts
│   └── types/
│       └── index.ts
├── tests/
├── package.json
├── vite.config.ts
└── Dockerfile

docker-compose.yml
```

**Structure Decision**: Web application with separate `backend/` (Python/FastAPI) and `frontend/` (TypeScript/React) directories. Backend contains ML model, optimizer, and REST API. Frontend is a standalone SPA communicating via REST API. Infrastructure via Docker Compose.
