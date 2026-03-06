# Feature Specification: DutyGuard AI Platform

**Feature Branch**: `001-dutyguard-platform`  
**Created**: 2026-03-07  
**Status**: Draft  
**Input**: User description: "AI-driven platform to prevent doctor burnout and optimize hospital workforce scheduling"

## Clarifications

### Session 2026-03-07

- Q: How do users authenticate with the system? → A: Email/password with role-based access control (RBAC) supporting admin, IT staff, and doctor roles.
- Q: What are the system availability and recovery expectations? → A: 99.5% uptime (~3.6 hours/month max downtime), <1 hour RTO, single-region deployment.
- Q: What observability signals should the system provide? → A: Structured JSON logging, application metrics (model inference latency, optimizer solve time, alert counts), and /health endpoint.
- Q: How are compliance/fatigue alerts delivered to administrators? → A: In-app dashboard notifications only for pilot phase; SMS/email delivery deferred to post-pilot.
- Q: How does real-time patient inflow data enter the system? → A: Batch file upload initially (reuses data ingestion pipeline); real-time API feed integration deferred to post-pilot.
- Q: What testing approach replaces TDD for MVP? → A: Tests written after implementation for safety-critical modules only (fatigue prediction model, compliance engine). TDD removed from constitution (v2.0.0).

## User Scenarios & Testing _(mandatory)_

### User Story 1 - Fatigue Risk Prediction (Priority: P1)

A hospital administrator opens the DutyGuard dashboard before finalizing next week's schedule. The system displays a fatigue risk score for each doctor based on historical shift data, recent overtime, consecutive duty days, and rest-hour compliance. The admin can see which doctors are at elevated risk and adjust the schedule before publishing it.

**Why this priority**: Fatigue prediction is the core differentiator and the foundation upon which all other features depend. Without accurate risk scoring, scheduling optimization and compliance alerts have no signal to act on.

**Independent Test**: Can be fully tested by ingesting a sample historical roster dataset, running the prediction model, and verifying that fatigue risk scores are generated for each doctor with explainable factor breakdowns.

**Acceptance Scenarios**:

1. **Given** a dataset of historical duty rosters for 20 doctors over 6 months, **When** the fatigue prediction model runs, **Then** each doctor receives a fatigue risk score (0–100) with at least 3 contributing factors listed.
2. **Given** a doctor who has worked 6 consecutive shifts, **When** the model evaluates their risk, **Then** the score is above the high-risk threshold (≥70) and "consecutive shifts" is listed as the top contributing factor.
3. **Given** a doctor with adequate rest in the prior 2 weeks, **When** the model evaluates their risk, **Then** the score is below the moderate-risk threshold (<40).

---

### User Story 2 - AI-Optimized Schedule Generation (Priority: P2)

A hospital admin requests an optimized schedule for the coming week. The system generates a schedule that minimizes fatigue risk across all doctors while meeting staffing requirements per specialization, respecting duty-hour regulations, and accounting for known absences and shift-swap requests.

**Why this priority**: Automated schedule generation transforms fatigue predictions into actionable outcomes. This is the primary value delivery mechanism for hospital operations.

**Independent Test**: Can be tested by providing staffing requirements, doctor availability, and fatigue scores, then verifying the generated schedule satisfies all hard constraints (duty hours, specialization coverage) and minimizes aggregate fatigue risk.

**Acceptance Scenarios**:

1. **Given** staffing requirements for 5 specializations across 3 shifts and a pool of 30 available doctors, **When** the optimizer generates a schedule, **Then** all shifts are covered with qualified doctors and no doctor exceeds the maximum duty-hour limit.
2. **Given** a doctor flagged as high fatigue risk, **When** the optimizer runs, **Then** that doctor is not assigned to the next available shift and is given a minimum rest period.
3. **Given** 2 pending shift-swap requests, **When** the optimizer generates a schedule, **Then** the swaps are incorporated if they do not violate duty-hour or fatigue constraints, otherwise the admin is notified with the reason.

---

### User Story 3 - Compliance Monitoring & Alerts (Priority: P3)

The system continuously monitors active and proposed schedules against duty-hour policies (e.g., maximum consecutive hours, minimum rest between shifts). When a violation is detected or predicted, the system generates a real-time alert to the hospital admin with the specific rule violated and affected doctors.

**Why this priority**: Compliance enforcement is legally and clinically critical but depends on having scheduling data (US1/US2) to monitor. It adds a critical safety net on top of the optimization layer.

**Independent Test**: Can be tested by feeding schedules with known violations into the compliance engine and verifying that correct alerts are generated with violation details.

**Acceptance Scenarios**:

1. **Given** a schedule where a doctor is assigned 28 consecutive hours, **When** the compliance engine evaluates the schedule, **Then** an alert is generated citing the specific duty-hour rule violated and the doctor affected.
2. **Given** a schedule that passes all compliance rules, **When** the compliance engine evaluates it, **Then** no alerts are generated and the schedule is marked as compliant.
3. **Given** a proposed schedule change that would create a violation, **When** an admin attempts to apply it, **Then** the system blocks the change and displays the violation details before the change takes effect.

---

### User Story 4 - Admin Dashboard & Visualization (Priority: P4)

Hospital administrators access a web dashboard showing a fatigue heatmap across doctors and time periods, staffing gap visualizations, compliance status, and alert history. The dashboard provides drill-down views per doctor and per department.

**Why this priority**: The dashboard is the primary user interface but depends on all backend systems (prediction, scheduling, compliance) providing data. It can be incrementally built as backend features mature.

**Independent Test**: Can be tested by providing mock data for fatigue scores, schedules, and compliance alerts, and verifying the dashboard renders correct visualizations and allows drill-down navigation.

**Acceptance Scenarios**:

1. **Given** fatigue scores for 30 doctors across a 7-day period, **When** the admin opens the dashboard, **Then** a heatmap is displayed with color-coded risk levels (green/yellow/red) for each doctor-day cell.
2. **Given** 3 active compliance alerts, **When** the admin views the alert panel, **Then** all 3 alerts are displayed with severity, affected doctor, violated rule, and recommended action.
3. **Given** an admin clicks on a specific doctor in the heatmap, **When** the detail view loads, **Then** the doctor's shift history, fatigue trend, and upcoming schedule are displayed.

---

### User Story 5 - Data Ingestion Pipeline (Priority: P5)

Hospital IT staff upload historical duty rosters, patient inflow records, rest-hour compliance logs, and shift-swap data through a data ingestion interface. The system validates, transforms, and stores the data for use by the prediction model and scheduling engine.

**Why this priority**: Data ingestion is a prerequisite for model training but is a one-time/periodic operation rather than a continuous user-facing feature. Can use simpler interfaces initially.

**Independent Test**: Can be tested by uploading sample CSV/Excel files with valid and invalid records and verifying that valid records are ingested, invalid records are quarantined with error details, and data schemas are enforced.

**Acceptance Scenarios**:

1. **Given** a CSV file with 1000 historical roster records, **When** uploaded through the ingestion interface, **Then** valid records are stored and a summary report shows records accepted, rejected, and quarantined.
2. **Given** a file with 5 records containing missing required fields, **When** processed by the pipeline, **Then** those 5 records are quarantined with specific validation errors and remaining records are processed normally.
3. **Given** a file in an unsupported format, **When** upload is attempted, **Then** the system returns a clear error message listing supported formats.

---

### Edge Cases

- What happens when there are not enough doctors to cover all shifts even without fatigue constraints? → System generates the best possible schedule and flags understaffed shifts to admin with severity levels.
- How does the system handle conflicting duty-hour regulations across hospital departments? → Each department's policies are configured independently; the strictest applicable rule wins when a doctor crosses departments.
- What happens when the AI model receives no historical data for a new doctor? → System assigns a default moderate risk score and flags the doctor for manual review until sufficient data accumulates (minimum 2 weeks).
- How does the system handle sudden spikes in patient inflow (e.g., mass casualty)? → Emergency override mode allows admins to temporarily relax non-safety-critical constraints while maintaining core safety thresholds.

## Requirements _(mandatory)_

### Functional Requirements

- **FR-001**: System MUST predict fatigue risk scores (0–100) for each doctor based on historical and real-time scheduling data.
- **FR-002**: System MUST generate optimized shift schedules that satisfy staffing requirements, specialization needs, duty-hour limits, and fatigue minimization.
- **FR-003**: System MUST enforce duty-hour policies and rest-hour regulations as hard constraints, generating real-time alerts on violations.
- **FR-004**: System MUST provide a web-based admin dashboard with fatigue heatmaps, staffing gap visualizations, compliance status, and alert management.
- **FR-005**: System MUST ingest, validate, and store historical duty rosters, patient inflow data, rest-hour compliance records, and shift-swap data.
- **FR-006**: System MUST provide human-readable explanations for all AI-generated predictions and schedule recommendations.
- **FR-007**: System MUST log all compliance violations immutably for audit purposes.
- **FR-008**: System MUST support configurable duty-hour policies per hospital and department.
- **FR-009**: System MUST track and report model accuracy metrics (precision, recall, calibration).
- **FR-010**: System MUST alert administrators with sufficient lead time before a fatigued doctor's next shift.
- **FR-011**: System MUST quarantine corrupt or incomplete data records rather than silently dropping them.
- **FR-012**: System MUST support emergency override mode for mass-casualty scenarios while maintaining core safety thresholds. Core safety thresholds that MUST NOT be relaxed in emergency mode: MAX_CONSECUTIVE_HOURS (24h) and MIN_REST_BETWEEN_SHIFTS (8h minimum). All other soft constraints (fairness weighting, preference matching, MAX_WEEKLY_HOURS) MAY be temporarily relaxed. Override activations MUST be audit-logged with reason and duration.
- **FR-013**: System MUST authenticate users via email/password and enforce role-based access control (RBAC) with three roles: admin (full access), IT staff (data ingestion, configuration), and doctor (view own schedule, fatigue scores, and data subject rights per DPA).
- **FR-014**: System MUST provide a /health endpoint and expose structured JSON application logs with correlation IDs, plus application metrics (model inference latency, optimizer solve time, compliance check counts).
- **FR-015**: System MUST deliver compliance and fatigue alerts as in-app dashboard notifications (real-time via WebSocket or polling).
- **FR-016**: Patient inflow data MUST be ingested via the batch file upload pipeline during pilot phase; real-time API feed integration is deferred to post-pilot.
- **FR-017**: System MUST maintain 99.5% uptime with <1 hour recovery time objective (RTO) under single-region deployment.

### Key Entities

- **Doctor**: Represents a medical professional; key attributes include specialization(s), availability, current fatigue score, duty-hour history.
- **Shift**: A scheduled work period; attributes include start/end time, department, required specialization, assigned doctor.
- **Schedule**: A collection of shifts for a time period; attributes include status (draft/published/active), compliance status, aggregate fatigue metrics.
- **FatigueAssessment**: A point-in-time fatigue evaluation for a doctor; includes risk score, contributing factors, assessment timestamp.
- **ComplianceRule**: A configurable duty-hour or rest-hour policy; attributes include rule type, threshold values, applicable departments, severity.
- **Alert**: A notification generated by the compliance engine; includes violation type, affected doctor(s), violated rule, severity, recommended action.
- **DataIngestionJob**: Represents a batch data upload; includes source file, record counts (accepted/rejected/quarantined), validation errors.
- **PatientInflow**: Historical patient admission data per department; ingested via batch file upload during pilot phase (real-time API feed deferred to post-pilot).
- **User**: An authenticated system user; key attributes include email, hashed password, role (admin/IT staff/doctor), associated hospital, linked doctor profile (if role is doctor).

## Success Criteria _(mandatory)_

### Measurable Outcomes

- **SC-001**: Fatigue prediction model achieves ≥80% precision and ≥75% recall against validated fatigue-outcome datasets.
- **SC-002**: Generated schedules satisfy 100% of hard constraints (duty-hour limits, specialization coverage) and reduce aggregate fatigue risk by ≥20% compared to manual scheduling baselines.
- **SC-003**: Compliance alerts are generated within 60 seconds of a violation being detected or predicted.
- **SC-004**: Admin dashboard loads within 3 seconds for hospitals with up to 200 doctors.
- **SC-005**: Data ingestion pipeline processes 10,000 historical records within 5 minutes with <1% false-positive quarantine rate.
- **SC-006**: System passes pilot testing at 2+ hospitals with positive admin feedback on usability and trust in AI recommendations.
- **SC-007**: 100% of AI predictions and schedule recommendations include human-readable explanations (Principle IV compliance).
- **SC-008**: System maintains 99.5% uptime measured monthly, with recovery from unplanned outages within 1 hour.
