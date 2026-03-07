# Tasks: DutyGuard AI Platform

**Input**: Design documents from `/specs/001-dutyguard-platform/`
**Prerequisites**: plan.md (required), spec.md (required for user stories), research.md, data-model.md, contracts/

**Tests**: Tests are OPTIONAL. Not included per clarification Q6 — tests written after implementation for safety-critical modules only, outside this task list.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)
- Include exact file paths in descriptions

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project initialization, tooling, and containerized infrastructure

- [x] T001 Create project directory structure per plan.md (`backend/src/`, `backend/tests/`, `frontend/src/`, `alembic/`)
- [x] T002 Initialize backend Python project with dependencies in `backend/pyproject.toml` (FastAPI, SQLAlchemy, Alembic, LightGBM, OR-Tools, SHAP, scikit-learn, uvicorn, redis, python-jose, passlib, python-multipart, ruff)
- [x] T003 [P] Initialize frontend React/TypeScript project with Vite in `frontend/package.json` (React 18, TypeScript 5.x, Vite, Recharts, Axios, React Router)
- [x] T004 [P] Configure `docker-compose.yml` with PostgreSQL 16, Redis 7, backend, and frontend services
- [x] T005 [P] Configure linting: ruff in `backend/pyproject.toml`, ESLint + Prettier in `frontend/.eslintrc.cjs`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core infrastructure that MUST be complete before ANY user story can be implemented

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [x] T006 Implement backend settings and environment config (DATABASE_URL, REDIS_URL, SECRET_KEY, thresholds) in `backend/src/config.py`
- [x] T007 Set up SQLAlchemy 2.x async engine, session factory, and Base declarative model in `backend/src/models/__init__.py`
- [x] T008 Initialize Alembic migrations framework with async support in `backend/alembic/env.py` and `backend/alembic.ini`
- [x] T009 Create Hospital model in `backend/src/models/hospital.py` (id, name, location, timezone, is_active, timestamps)
- [x] T010 [P] Create Department model in `backend/src/models/department.py` (id, hospital_id FK, name, min_staff_per_shift, is_active, timestamps; unique: hospital_id+name)
- [x] T011 [P] Create Specialization model in `backend/src/models/specialization.py` (id, name unique, description)
- [x] T012 Create Doctor model with join tables (doctor_specializations, doctor_departments) in `backend/src/models/doctor.py` (all fields per data-model.md including consent fields for DPA)
- [x] T013 [P] Create User model in `backend/src/models/user.py` (id, email unique, hashed_password, role enum ADMIN/IT_STAFF/DOCTOR, hospital_id FK, doctor_id FK nullable, is_active, timestamps)
- [x] T014 [P] Create AuditLog model (append-only, no UPDATE/DELETE) in `backend/src/models/audit.py` (action_type enum, actor_id, actor_type, resource_type, resource_id, details JSONB, ip_address, created_at immutable)
- [x] T015 Implement auth service (JWT token creation/validation, password hashing with passlib, user registration, login) in `backend/src/services/auth_service.py`
- [x] T016 Implement auth API endpoints (POST /auth/login, POST /auth/register) in `backend/src/api/v1/auth.py`
- [x] T017 [P] Implement RBAC dependency injection (get_current_user, require_role) and request correlation ID middleware in `backend/src/api/dependencies.py`
- [x] T018 [P] Implement health endpoint (GET /api/v1/health — database + Redis connectivity check) in `backend/src/api/v1/health.py`
- [x] T019 [P] Configure structured JSON logging with correlation IDs and application metrics middleware in `backend/src/logging_config.py`
- [x] T020 Create FastAPI application entry point with CORS, router registration, and middleware in `backend/src/main.py`
- [x] T021 Generate initial Alembic migration for foundational models (Hospital, Department, Specialization, Doctor, User, AuditLog, join tables) in `backend/alembic/versions/`
- [x] T022 [P] Create CLI seed command for sample hospitals, departments, specializations, and doctors in `backend/src/cli/seed.py`
- [x] T023 [P] Set up frontend Axios API client with JWT interceptor in `frontend/src/services/api.ts` and auth service in `frontend/src/services/auth.ts`
- [x] T024 [P] Define shared TypeScript types (Doctor, Shift, Schedule, FatigueAssessment, Alert, etc.) in `frontend/src/types/index.ts`
- [x] T025 [P] Create Login page with email/password form in `frontend/src/pages/Login.tsx`
- [x] T026 Set up React Router, auth guard, and App shell with sidebar navigation in `frontend/src/App.tsx` and `frontend/src/main.tsx`
- [x] T026a [US1] Implement doctor self-service endpoints (GET /me — own profile + fatigue scores + schedule, PUT /me/consent — update AI monitoring consent with timestamp, POST /me/data-request — submit data access/correction/objection request per DPA RA 10173, all requiring DOCTOR role) in `backend/src/api/v1/auth.py`
- [x] T026b [P] [US4] Create doctor self-service page (MyDashboard.tsx — own fatigue scores, upcoming shifts, consent management toggle, data request form) in `frontend/src/pages/MyDashboard.tsx`
- [x] T026c Integrate doctor consent check into fatigue assessment (skip AI-based assessment for doctors with consent_given=false, return "consent required" status) in `backend/src/services/fatigue_service.py`

**Checkpoint**: Foundation ready — user story implementation can now begin in parallel

---

## Phase 3: User Story 1 — Fatigue Risk Prediction (Priority: P1) 🎯 MVP

**Goal**: Predict fatigue risk scores (0–100) for each doctor with SHAP-powered explainable factor breakdowns

**Independent Test**: Ingest sample historical roster, run prediction model, verify scores generated with ≥3 contributing factors per doctor

### Implementation for User Story 1

- [x] T027 [P] [US1] Create FatigueAssessment model in `backend/src/models/fatigue.py` (risk_score 0–100, risk_level enum, model_version, contributing_factors JSONB ≥3 items, feature_values JSONB, schedule_id FK nullable; index on doctor_id+assessment_timestamp DESC)
- [x] T028 [US1] Implement feature engineering pipeline (rolling window calculations: 7/14/28-day hours, consecutive shifts, rest gaps, circadian disruption, patient acuity proxy, seniority factors) in `backend/src/ml/feature_engineering.py`
- [x] T029 [US1] Implement LightGBM fatigue model with Platt scaling calibration, cold-start population prior, and model versioning in `backend/src/ml/fatigue_model.py`
- [x] T030 [US1] Implement SHAP TreeExplainer with human-label mapping (feature_name → human_label + contextual detail) in `backend/src/ml/explainability.py`
- [x] T031 [US1] Implement model training pipeline with evaluation metrics (precision, recall, AUC-ROC, Brier score, calibration error) in `backend/src/ml/training.py`
- [x] T032 [US1] Implement fatigue service (assess single doctor, batch assessment, get latest, get summary for heatmap, get model metrics) in `backend/src/services/fatigue_service.py`
- [x] T033 [US1] Implement fatigue API endpoints (GET /doctors/{id}/fatigue, GET /hospitals/{id}/fatigue/summary, POST /hospitals/{id}/fatigue/assess, GET /hospitals/{id}/model/metrics) in `backend/src/api/v1/fatigue.py`
- [x] T034 [US1] Generate Alembic migration for FatigueAssessment table in `backend/alembic/versions/`

**Checkpoint**: Fatigue prediction fully functional — doctors get risk scores with explainable factors

---

## Phase 4: User Story 2 — AI-Optimized Schedule Generation (Priority: P2)

**Goal**: Generate constraint-optimized shift schedules that minimize aggregate fatigue while satisfying all duty-hour and staffing requirements

**Independent Test**: Provide staffing requirements, doctor pool, and fatigue scores; verify generated schedule covers all shifts with qualified doctors, no duty-hour violations, and minimized fatigue

### Implementation for User Story 2

- [x] T035 [P] [US2] Create Schedule model in `backend/src/models/schedule.py` (status enum DRAFT/PUBLISHED/ACTIVE/ARCHIVED, compliance_status, aggregate_fatigue_score, generated_by enum, solver_duration_ms; validation: period_end > period_start, ≤28 days)
- [x] T036 [P] [US2] Create Shift model in `backend/src/models/shift.py` (schedule_id FK, department_id FK, required_specialization_id FK nullable, shift_type enum DAY/EVENING/NIGHT/EXTENDED, start_time, end_time; validation: duration ≤ 24h)
- [x] T037 [P] [US2] Create ShiftAssignment model in `backend/src/models/shift.py` (shift_id FK, doctor_id FK, assignment_source enum, fatigue_score_at_assignment; unique: shift_id+doctor_id)
- [x] T038 [P] [US2] Create ShiftSwapRequest model in `backend/src/models/schedule.py` (requesting_doctor_id, target_doctor_id, original_shift_id, target_shift_id, status enum, rejection_reason, compliance_check_passed, fatigue_impact JSONB)
- [x] T039 [P] [US2] Create Absence model in `backend/src/models/schedule.py` (doctor_id FK, absence_type enum, start_date, end_date, is_approved, notes; validation: end_date ≥ start_date)
- [x] T040 [US2] Implement hard and soft constraint definitions (MAX_CONSECUTIVE_HOURS, MIN_REST_BETWEEN_SHIFTS, MAX_WEEKLY_HOURS, specialization coverage, minimum staff per shift) in `backend/src/optimizer/constraints.py`
- [x] T041 [US2] Implement fatigue-weighted objective function (minimize weighted sum of fatigue across assignments, fairness weight, preference weight) in `backend/src/optimizer/objective.py`
- [x] T042 [US2] Implement OR-Tools CP-SAT solver with two-stage predict-then-optimize, infeasibility handling (relax soft constraints, flag understaffing), and configurable solve time limit in `backend/src/optimizer/solver.py`
- [x] T043 [US2] Implement schedule service (generate async, get with shifts/assignments, publish with compliance gate, reassign with compliance re-check, incorporate swap requests) in `backend/src/services/schedule_service.py`
- [x] T044 [US2] Implement schedule API endpoints (POST /hospitals/{id}/schedules/generate, GET /schedules/{id}, PUT /schedules/{id}/status, PUT /schedules/{id}/assignments/{id}) in `backend/src/api/v1/schedules.py`
- [x] T045 [US2] Generate Alembic migration for Schedule, Shift, ShiftAssignment, ShiftSwapRequest, Absence tables in `backend/alembic/versions/`
- [x] T045a [US2] Implement swap request service (validate both doctors qualify for swapped shifts, run compliance check on hypothetical swap, compute fatigue_impact JSONB for both doctors, auto-reject if compliance fails) in `backend/src/services/schedule_service.py`
- [x] T045b [US2] Implement shift swap API endpoints (POST /schedules/{id}/swap-requests — create swap request with compliance+fatigue pre-check, GET /schedules/{id}/swap-requests — list requests with status filter, PATCH /swap-requests/{id} — approve/reject with compliance gate, requiring ADMIN or DOCTOR role) in `backend/src/api/v1/schedules.py`
- [x] T045c [P] [US4] Add swap request panel (request list, approve/reject actions, fatigue impact preview) in `frontend/src/pages/ScheduleManager.tsx`

**Checkpoint**: Schedule optimization fully functional — admins can generate, review, and publish AI-optimized schedules

---

## Phase 5: User Story 3 — Compliance Monitoring & Alerts (Priority: P3)

**Goal**: Enforce duty-hour policies as hard constraints, generate real-time alerts on violations, block non-compliant schedule publishing

**Independent Test**: Feed schedules with known violations into compliance engine, verify correct alerts generated with violation details, 409 on publish attempt

### Implementation for User Story 3

- [x] T046 [P] [US3] Create ComplianceRule model in `backend/src/models/compliance.py` (hospital_id FK, department_id FK nullable, rule_type enum, threshold_value, threshold_unit enum, period_days, severity enum CRITICAL/WARNING/INFO, is_active, description)
- [x] T047 [P] [US3] Create Alert model in `backend/src/models/alert.py` (hospital_id FK, alert_type enum, severity enum, status enum ACTIVE/ACKNOWLEDGED/RESOLVED/DISMISSED, title, description, recommended_action, doctor_id FK, schedule_id FK, compliance_rule_id FK, violation_details JSONB; created_at immutable; index: hospital_id+status+created_at DESC)
- [x] T048 [US3] Implement compliance engine (evaluate schedule against all active rules, cross-department strictest-rule resolution, per-doctor violation detection, proactive violation prediction) in `backend/src/services/compliance_service.py`
- [x] T049 [US3] Implement alert lifecycle management (create from violations, acknowledge, resolve, dismiss with mandatory reason; immutable audit trail) in `backend/src/services/compliance_service.py`
- [x] T050 [US3] Integrate compliance check into schedule publish flow (block publish with 409 when unresolved violations exist) in `backend/src/services/schedule_service.py`
- [x] T051 [US3] Implement compliance & alert API endpoints (POST /schedules/{id}/compliance/check, GET /hospitals/{id}/alerts with pagination/filtering, PATCH /alerts/{id}) in `backend/src/api/v1/compliance.py`
- [x] T052 [US3] Implement compliance rule CRUD endpoints (GET/POST /hospitals/{id}/compliance-rules, PUT /compliance-rules/{id}) in `backend/src/api/v1/compliance.py`
- [x] T053 [US3] Generate Alembic migration for ComplianceRule and Alert tables in `backend/alembic/versions/`
- [x] T053a [US3] Implement emergency override service (activate/deactivate override mode per hospital, relax soft constraints while keeping MAX_CONSECUTIVE_HOURS ≤ 24h and MIN_REST_BETWEEN_SHIFTS ≥ 8h as hard, audit log all override activations with reason and duration) in `backend/src/services/compliance_service.py`
- [x] T053b [US3] Implement emergency override API endpoints (POST /hospitals/{id}/emergency-override with activation reason and estimated duration, DELETE /hospitals/{id}/emergency-override to deactivate, GET /hospitals/{id}/emergency-override/status) in `backend/src/api/v1/compliance.py`
- [x] T053c [P] [US4] Add emergency override toggle with confirmation dialog, active override banner, and automatic expiry countdown in `frontend/src/pages/ComplianceMonitor.tsx`

**Checkpoint**: Compliance engine fully functional — violations detected, alerts generated, non-compliant schedules blocked

---

## Phase 6: User Story 4 — Admin Dashboard & Visualization (Priority: P4)

**Goal**: Web dashboard with fatigue heatmap, staffing gap views, compliance status, alert management, and doctor drill-down

**Independent Test**: Provide mock data for fatigue scores, schedules, and alerts; verify heatmap renders with color-coded risk levels, alerts display correctly, drill-down shows doctor detail

### Implementation for User Story 4

- [x] T054 [P] [US4] Implement dashboard overview aggregation endpoint (fatigue summary, compliance summary, staffing summary, active schedule) in `backend/src/api/v1/dashboard.py`
- [x] T055 [P] [US4] Implement heatmap data endpoint (doctor × date grid with scores, levels, on-shift status, color legend) in `backend/src/api/v1/dashboard.py`
- [x] T056 [P] [US4] Implement doctor detail drill-down endpoint (current fatigue, trend, upcoming shifts with projected_fatigue_after, compliance status) in `backend/src/api/v1/dashboard.py`
- [x] T057 [US4] Create Dashboard page with overview summary cards (fatigue distribution, compliance rate, staffing gaps, active schedule) in `frontend/src/pages/Dashboard.tsx`
- [x] T058 [P] [US4] Create FatigueHeatmap component (doctor × date color-coded grid: green/yellow/red, department filter, period selector) in `frontend/src/components/FatigueHeatmap.tsx`
- [x] T059 [P] [US4] Create AlertPanel component (alert list with severity icons, status badges, acknowledge/resolve/dismiss actions) in `frontend/src/components/AlertPanel.tsx`
- [x] T060 [P] [US4] Create DoctorDetail component (fatigue trend chart, shift history, upcoming schedule with projected fatigue, compliance status) in `frontend/src/components/DoctorDetail.tsx`
- [x] T061 [P] [US4] Create ScheduleView component (weekly shift grid with assignments, fatigue scores, compliance indicators) in `frontend/src/components/ScheduleView.tsx`
- [x] T062 [US4] Create ScheduleManager page (generate schedule form, schedule list, publish/archive actions, manual reassignment) in `frontend/src/pages/ScheduleManager.tsx`
- [x] T063 [US4] Create ComplianceMonitor page (compliance rule list, violation history, alert management dashboard) in `frontend/src/pages/ComplianceMonitor.tsx`
- [x] T064 [US4] Implement real-time alert notifications via polling or WebSocket in `frontend/src/services/api.ts`

**Checkpoint**: Full admin dashboard operational — heatmaps, alerts, schedule management, and doctor drill-down all functional

---

## Phase 7: User Story 5 — Data Ingestion Pipeline (Priority: P5)

**Goal**: Upload, validate, and store historical duty rosters, patient inflow, rest-compliance logs, and shift-swap data via batch file upload

**Independent Test**: Upload sample CSV/XLSX with valid and invalid records; verify accepted records stored, invalid records quarantined with specific errors, unsupported formats rejected

### Implementation for User Story 5

- [x] T065 [P] [US5] Create DataIngestionJob model in `backend/src/models/ingestion.py` (hospital_id FK, data_type enum, source_filename, file_format enum CSV/XLSX/JSON, status enum, record counts, error_summary JSONB, timestamps)
- [x] T066 [P] [US5] Create PatientInflow model in `backend/src/models/ingestion.py` (department_id FK, period_start, period_end, admission_count, emergency_count, average_acuity, source enum; aggregated counts only per DPA)
- [x] T067 [US5] Implement file parsing (CSV via csv, XLSX via openpyxl, JSON) with schema validation per data_type and field-level error collection in `backend/src/services/ingestion_service.py`
- [x] T068 [US5] Implement record quarantine logic (missing required fields, invalid formats, referential integrity) with error aggregation and summary reporting in `backend/src/services/ingestion_service.py`
- [x] T069 [US5] Implement ingestion API endpoints (POST /hospitals/{id}/ingestion/upload multipart, GET /ingestion/jobs/{id} with validation error details) in `backend/src/api/v1/ingestion.py`
- [x] T070 [US5] Create DataUpload page (file upload form with data_type selector, supported format guidance, upload progress, job status polling) in `frontend/src/pages/DataUpload.tsx`
- [x] T071 [P] [US5] Create DataIngestion status component (job history list, record counts, error drill-down) in `frontend/src/components/DataIngestion.tsx`
- [x] T072 [US5] Generate Alembic migration for DataIngestionJob and PatientInflow tables in `backend/alembic/versions/`

**Checkpoint**: Data ingestion pipeline fully functional — IT staff can upload and validate historical data for model training

---

## Phase 8: Polish & Cross-Cutting Concerns

**Purpose**: Performance, deployment, and production-readiness improvements

- [x] T073 [P] Add Redis caching for dashboard overview and fatigue summary queries in `backend/src/services/fatigue_service.py` and `backend/src/api/v1/dashboard.py`
- [x] T074 [P] Implement application metrics collection (model inference latency, optimizer solve time, compliance check counts) in `backend/src/main.py`
- [x] T075 [P] Create backend Dockerfile with multi-stage build in `backend/Dockerfile`
- [x] T076 [P] Create frontend Dockerfile with nginx serving in `frontend/Dockerfile`
- [x] T077 Extend CLI seed command with default compliance rules and comprehensive sample data (20 doctors, 6 months roster) in `backend/src/cli/seed.py`
- [x] T078 Run quickstart.md end-to-end validation (docker-compose up, seed data, verify health, generate schedule, check dashboard)
- [x] T079 Code cleanup, docstrings, and final linting pass across all modules

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — can start immediately
- **Foundational (Phase 2)**: Depends on Setup completion — BLOCKS all user stories
- **User Stories (Phase 3–7)**: All depend on Foundational phase completion
  - US1 (P1): Can start immediately after Foundational
  - US2 (P2): Can start independently after Foundational (uses fatigue scores from US1 for optimization, but solver works with zero/default scores)
  - US3 (P3): Depends on US2 models (Schedule, Shift) — start after T045 migration. Emergency override (T053a–T053c) after compliance engine
  - US4 (P4): Backend endpoints (T054–T056) can start after US1+US2+US3 backends complete; frontend components can start with mock data
  - US5 (P5): Can start independently after Foundational (no dependency on other stories)
- **Polish (Phase 8)**: Depends on all user stories being complete

### User Story Dependencies

- **US1 (P1)**: After Foundational — no dependencies on other stories
- **US2 (P2)**: After Foundational — independently testable; integrates with US1 fatigue scores as optimization weights
- **US3 (P3)**: After US2 models exist (Schedule, Shift needed for compliance checks against schedules)
- **US4 (P4)**: After US1 + US2 + US3 backends — dashboard consumes data from all three
- **US5 (P5)**: After Foundational — independently testable; populates data for US1 model training

### Within Each User Story

- Models before services
- Services before API endpoints
- Backend endpoints before frontend pages that consume them
- Migrations after all models in that story are defined

### Parallel Opportunities

- **Phase 1**: T003, T004, T005 all run in parallel
- **Phase 2**: T010+T011 in parallel; T013+T014 in parallel; T017+T018+T019 in parallel; T022+T023+T024+T025 in parallel
- **Phase 3**: T027 starts immediately (model), then T028→T029→T030→T031 sequentially (ML pipeline), T032→T033 (service→API)
- **Phase 4**: T035+T036+T037+T038+T039 all models in parallel, then T040→T041→T042 (optimizer pipeline), then T045a→T045b (swap service→API), T045c in parallel
- **Phase 5**: T046+T047 models in parallel, then T048→T049→T050→T051+T052, then T053a→T053b (override service→API), T053c in parallel
- **Phase 6**: T054+T055+T056 backend endpoints in parallel; T058+T059+T060+T061 frontend components in parallel
- **Phase 7**: T065+T066 models in parallel, then T067→T068→T069
- **Cross-story**: US1 and US5 can run in parallel after Foundational; US2 can overlap with late US1

---

## Parallel Example: Phase 2 (Foundational)

```
# Batch 1: Core infrastructure (sequential)
T006 → T007 → T008

# Batch 2: Models (parallel where possible)
T009 (Hospital) → T010 + T011 (Dept + Spec, parallel) → T012 (Doctor, depends on Hospital+Spec)
                   T013 + T014 (User + AuditLog, parallel after T009)

# Batch 3: Auth + middleware (after models)
T015 → T016      (auth service → auth endpoints)
T017 + T018 + T019 (RBAC + health + logging, all parallel)

# Batch 4: App assembly
T020 (main.py, after all routers)
T021 (migration, after all models)

# Batch 5: Frontend foundation (parallel, independent of backend batches 2-4)
T023 + T024 + T025 + T026 (api client + types + login + app shell)
T022 (seed CLI, independent)

# Batch 6: DPA self-service (after auth endpoints T016)
T026a (doctor self-service endpoints, after T016)
T026b (MyDashboard.tsx, parallel with T026a)
T026c (consent integration, after T026a)
```

## Parallel Example: User Story 1

```
# All US1 models first:
T027: FatigueAssessment model

# ML pipeline (sequential — each step depends on previous):
T028 → T029 → T030 → T031

# Service + API (sequential):
T032 → T033

# Migration (after model):
T034 (can run in parallel with T032)
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup
2. Complete Phase 2: Foundational (CRITICAL — blocks all stories)
3. Complete Phase 3: User Story 1 (Fatigue Prediction)
4. **STOP and VALIDATE**: Ingest sample data, run batch assessment, verify scores + explanations
5. Deploy/demo if ready — core value proposition proven

### Incremental Delivery

1. Setup + Foundational → Foundation ready
2. **US1** (Fatigue Prediction) → Test independently → **Deploy/Demo (MVP!)**
3. **US5** (Data Ingestion) → Test independently → Enables real hospital data loading
4. **US2** (Schedule Optimization) → Test independently → Core automation value
5. **US3** (Compliance) → Test independently → Safety net complete
6. **US4** (Dashboard) → Test independently → Full admin experience
7. Polish → Production-ready

### Parallel Team Strategy

With multiple developers after Foundational completes:

- **Developer A**: US1 (Fatigue) → then US3 (Compliance, after US2 models ready)
- **Developer B**: US2 (Scheduling) → then US4 backend endpoints
- **Developer C**: US5 (Ingestion) → then US4 frontend components

---

## Notes

- [P] tasks = different files, no dependencies on incomplete tasks
- [Story] label maps task to specific user story for traceability
- Each user story is independently completable and testable
- Commit after each task or logical group
- Stop at any checkpoint to validate story independently
- Tests are OPTIONAL per constitution v2.0.0 — add post-implementation for safety-critical modules (fatigue model, compliance engine) when ready
- All file paths use the `backend/` + `frontend/` web-app structure from plan.md
- **Total tasks: 88** (79 original + 3 DPA self-service + 3 swap request CRUD + 3 emergency override)
