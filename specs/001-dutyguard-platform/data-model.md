# Data Model: DutyGuard AI Platform

**Feature**: `001-dutyguard-platform` | **Date**: 2026-03-07

## Entity Relationship Overview

```
Hospital 1──* Department 1──* Shift
    │              │
    │              └──* ComplianceRule
    │
    └──* Doctor *──* Specialization
           │
           ├──1──* ShiftAssignment ──1── Shift
           ├──1──* FatigueAssessment
           ├──1──* ShiftSwapRequest
           └──1──* Absence

Schedule 1──* Shift
    │
    └──* ComplianceCheckResult ──* Alert

DataIngestionJob 1──* IngestionRecord
PatientInflow *──1 Department
```

---

## Entities

### Hospital

Represents a healthcare facility using the DutyGuard platform.

| Field      | Type        | Constraints                     | Description                                   |
| ---------- | ----------- | ------------------------------- | --------------------------------------------- |
| id         | UUID        | PK                              | Unique identifier                             |
| name       | string(200) | NOT NULL                        | Hospital name                                 |
| location   | string(300) | NOT NULL                        | Address (city, province, region)              |
| timezone   | string(50)  | NOT NULL, default "Asia/Manila" | Timezone for shift calculations               |
| is_active  | boolean     | NOT NULL, default true          | Whether hospital is actively using the system |
| created_at | timestamp   | NOT NULL                        | Record creation time                          |
| updated_at | timestamp   | NOT NULL                        | Last modification time                        |

---

### Department

A functional unit within a hospital (e.g., Emergency, Pediatrics, Surgery).

| Field               | Type        | Constraints             | Description                        |
| ------------------- | ----------- | ----------------------- | ---------------------------------- |
| id                  | UUID        | PK                      | Unique identifier                  |
| hospital_id         | UUID        | FK → Hospital, NOT NULL | Parent hospital                    |
| name                | string(100) | NOT NULL                | Department name                    |
| min_staff_per_shift | integer     | NOT NULL, ≥1            | Minimum doctors required per shift |
| is_active           | boolean     | NOT NULL, default true  | Whether department is active       |
| created_at          | timestamp   | NOT NULL                | Record creation time               |
| updated_at          | timestamp   | NOT NULL                | Last modification time             |

**Unique constraint**: (hospital_id, name)

---

### Specialization

Medical specialization that a doctor holds (e.g., Emergency Medicine, Pediatrics).

| Field       | Type        | Constraints      | Description         |
| ----------- | ----------- | ---------------- | ------------------- |
| id          | UUID        | PK               | Unique identifier   |
| name        | string(100) | NOT NULL, UNIQUE | Specialization name |
| description | string(500) | nullable         | Additional details  |

---

### Doctor

A medical professional whose schedule and fatigue risk are managed by the system.

| Field           | Type        | Constraints             | Description                                              |
| --------------- | ----------- | ----------------------- | -------------------------------------------------------- |
| id              | UUID        | PK                      | Unique identifier                                        |
| hospital_id     | UUID        | FK → Hospital, NOT NULL | Employing hospital                                       |
| employee_id     | string(50)  | NOT NULL                | Hospital-specific employee identifier                    |
| first_name      | string(100) | NOT NULL                | First name                                               |
| last_name       | string(100) | NOT NULL                | Last name                                                |
| email           | string(254) | nullable, UNIQUE        | Contact email                                            |
| employment_type | enum        | NOT NULL                | FULL_TIME, PART_TIME, CONSULTANT                         |
| seniority_level | enum        | NOT NULL                | RESIDENT, FELLOW, ATTENDING, SENIOR_ATTENDING            |
| is_active       | boolean     | NOT NULL, default true  | Whether currently employed                               |
| hire_date       | date        | NOT NULL                | Employment start date                                    |
| consent_given   | boolean     | NOT NULL, default false | Consent for AI-based fatigue monitoring (DPA compliance) |
| consent_date    | timestamp   | nullable                | When consent was given/updated                           |
| created_at      | timestamp   | NOT NULL                | Record creation time                                     |
| updated_at      | timestamp   | NOT NULL                | Last modification time                                   |

**Unique constraint**: (hospital_id, employee_id)

**Many-to-many**: Doctor ↔ Specialization (via `doctor_specializations` join table)  
**Many-to-many**: Doctor ↔ Department (via `doctor_departments` join table — doctors can work across departments)

---

### Schedule

A collection of shifts for a defined time period, representing one scheduling cycle.

| Field                   | Type      | Constraints               | Description                                    |
| ----------------------- | --------- | ------------------------- | ---------------------------------------------- |
| id                      | UUID      | PK                        | Unique identifier                              |
| hospital_id             | UUID      | FK → Hospital, NOT NULL   | Target hospital                                |
| period_start            | date      | NOT NULL                  | First day of the schedule period               |
| period_end              | date      | NOT NULL                  | Last day of the schedule period                |
| status                  | enum      | NOT NULL, default DRAFT   | DRAFT, PUBLISHED, ACTIVE, ARCHIVED             |
| compliance_status       | enum      | NOT NULL, default PENDING | PENDING, COMPLIANT, VIOLATIONS_FOUND           |
| aggregate_fatigue_score | float     | nullable                  | Mean fatigue score across all assigned doctors |
| generated_by            | enum      | NOT NULL                  | AI_OPTIMIZED, MANUAL, AI_ASSISTED              |
| solver_duration_ms      | integer   | nullable                  | Time taken by optimizer (ms)                   |
| created_at              | timestamp | NOT NULL                  | Record creation time                           |
| updated_at              | timestamp | NOT NULL                  | Last modification time                         |

**Validation**: period_end > period_start; period length ≤ 28 days

---

### Shift

A single work period within a schedule, requiring a doctor of a specific specialization.

| Field                      | Type      | Constraints                   | Description                                    |
| -------------------------- | --------- | ----------------------------- | ---------------------------------------------- |
| id                         | UUID      | PK                            | Unique identifier                              |
| schedule_id                | UUID      | FK → Schedule, NOT NULL       | Parent schedule                                |
| department_id              | UUID      | FK → Department, NOT NULL     | Department for this shift                      |
| required_specialization_id | UUID      | FK → Specialization, nullable | Required specialization (null = any qualified) |
| shift_type                 | enum      | NOT NULL                      | DAY, EVENING, NIGHT, EXTENDED                  |
| start_time                 | timestamp | NOT NULL                      | Shift start (with timezone)                    |
| end_time                   | timestamp | NOT NULL                      | Shift end (with timezone)                      |
| is_holiday                 | boolean   | NOT NULL, default false       | Whether shift falls on a holiday               |
| created_at                 | timestamp | NOT NULL                      | Record creation time                           |

**Validation**: end_time > start_time; duration ≤ 24 hours (hard constraint per Principle I)

---

### ShiftAssignment

Links a doctor to a shift. The core scheduling output.

| Field                       | Type      | Constraints           | Description                          |
| --------------------------- | --------- | --------------------- | ------------------------------------ |
| id                          | UUID      | PK                    | Unique identifier                    |
| shift_id                    | UUID      | FK → Shift, NOT NULL  | Assigned shift                       |
| doctor_id                   | UUID      | FK → Doctor, NOT NULL | Assigned doctor                      |
| assignment_source           | enum      | NOT NULL              | AI_OPTIMIZED, MANUAL, SWAP           |
| fatigue_score_at_assignment | float     | nullable              | Doctor's fatigue score when assigned |
| created_at                  | timestamp | NOT NULL              | Record creation time                 |

**Unique constraint**: (shift_id, doctor_id)

---

### FatigueAssessment

A point-in-time fatigue risk evaluation for a doctor, generated by the AI model.

| Field                | Type       | Constraints             | Description                                             |
| -------------------- | ---------- | ----------------------- | ------------------------------------------------------- |
| id                   | UUID       | PK                      | Unique identifier                                       |
| doctor_id            | UUID       | FK → Doctor, NOT NULL   | Evaluated doctor                                        |
| assessment_timestamp | timestamp  | NOT NULL                | When assessment was computed                            |
| risk_score           | float      | NOT NULL, 0.0–100.0     | Fatigue risk score                                      |
| risk_level           | enum       | NOT NULL                | LOW (<40), MODERATE (40–69), HIGH (≥70)                 |
| model_version        | string(50) | NOT NULL                | ML model version used                                   |
| contributing_factors | JSONB      | NOT NULL                | Array of {factor_name, shap_value, human_label, detail} |
| feature_values       | JSONB      | NOT NULL                | Complete input feature vector (for audit)               |
| schedule_id          | UUID       | FK → Schedule, nullable | Schedule context for this assessment (if applicable)    |
| created_at           | timestamp  | NOT NULL                | Record creation time                                    |

**Validation**: risk_score between 0.0 and 100.0; contributing_factors must contain ≥3 items (per US1 acceptance criteria)

**State transitions for risk_level**:

- LOW → MODERATE → HIGH (escalation path)
- Any level can transition to any other based on new data
- HIGH risk triggers proactive alert (Principle V)

---

### ComplianceRule

A configurable duty-hour or rest-hour policy enforced by the compliance engine.

| Field           | Type        | Constraints               | Description                                                                                                     |
| --------------- | ----------- | ------------------------- | --------------------------------------------------------------------------------------------------------------- |
| id              | UUID        | PK                        | Unique identifier                                                                                               |
| hospital_id     | UUID        | FK → Hospital, NOT NULL   | Hospital this rule applies to                                                                                   |
| department_id   | UUID        | FK → Department, nullable | Department scope (null = hospital-wide)                                                                         |
| rule_type       | enum        | NOT NULL                  | MAX_CONSECUTIVE_HOURS, MIN_REST_BETWEEN_SHIFTS, MAX_WEEKLY_HOURS, MAX_CONSECUTIVE_DAYS, MIN_DAYS_OFF_PER_PERIOD |
| threshold_value | float       | NOT NULL                  | Numeric threshold (e.g., 24 for max 24 consecutive hours)                                                       |
| threshold_unit  | enum        | NOT NULL                  | HOURS, DAYS, COUNT                                                                                              |
| period_days     | integer     | nullable                  | Rolling period for cumulative rules (e.g., 7 for weekly max)                                                    |
| severity        | enum        | NOT NULL                  | CRITICAL, WARNING, INFO                                                                                         |
| is_active       | boolean     | NOT NULL, default true    | Whether this rule is being enforced                                                                             |
| description     | string(500) | NOT NULL                  | Human-readable description of the rule                                                                          |
| created_at      | timestamp   | NOT NULL                  | Record creation time                                                                                            |
| updated_at      | timestamp   | NOT NULL                  | Last modification time                                                                                          |

**Validation**: threshold_value > 0

**Cross-department rule resolution**: When a doctor works across departments, the strictest applicable rule wins (per spec edge case 2).

---

### Alert

A notification generated by the compliance engine or fatigue monitoring.

| Field              | Type        | Constraints                   | Description                                                               |
| ------------------ | ----------- | ----------------------------- | ------------------------------------------------------------------------- |
| id                 | UUID        | PK                            | Unique identifier                                                         |
| hospital_id        | UUID        | FK → Hospital, NOT NULL       | Hospital context                                                          |
| alert_type         | enum        | NOT NULL                      | COMPLIANCE_VIOLATION, FATIGUE_HIGH_RISK, UNDERSTAFFING, SCHEDULE_CONFLICT |
| severity           | enum        | NOT NULL                      | CRITICAL, WARNING, INFO                                                   |
| status             | enum        | NOT NULL, default ACTIVE      | ACTIVE, ACKNOWLEDGED, RESOLVED, DISMISSED                                 |
| title              | string(200) | NOT NULL                      | Alert headline                                                            |
| description        | text        | NOT NULL                      | Detailed description with specific violation details                      |
| recommended_action | text        | nullable                      | Suggested resolution                                                      |
| doctor_id          | UUID        | FK → Doctor, nullable         | Affected doctor (if applicable)                                           |
| schedule_id        | UUID        | FK → Schedule, nullable       | Related schedule                                                          |
| compliance_rule_id | UUID        | FK → ComplianceRule, nullable | Violated rule (for compliance alerts)                                     |
| violation_details  | JSONB       | nullable                      | Structured violation data (actual value, threshold, etc.)                 |
| acknowledged_by    | string(100) | nullable                      | Admin who acknowledged                                                    |
| acknowledged_at    | timestamp   | nullable                      | When acknowledged                                                         |
| resolved_at        | timestamp   | nullable                      | When resolved                                                             |
| created_at         | timestamp   | NOT NULL, immutable           | Alert creation time (immutable for audit — FR-007)                        |

**State transitions**:

```
ACTIVE → ACKNOWLEDGED → RESOLVED
ACTIVE → DISMISSED (with mandatory reason)
```

Alerts are append-only for audit compliance; status changes are tracked but original alert data is immutable.

---

### ShiftSwapRequest

A request to swap shifts between doctors.

| Field                   | Type      | Constraints               | Description                                             |
| ----------------------- | --------- | ------------------------- | ------------------------------------------------------- |
| id                      | UUID      | PK                        | Unique identifier                                       |
| requesting_doctor_id    | UUID      | FK → Doctor, NOT NULL     | Doctor requesting the swap                              |
| target_doctor_id        | UUID      | FK → Doctor, NOT NULL     | Doctor proposed to swap with                            |
| original_shift_id       | UUID      | FK → Shift, NOT NULL      | Requester's current shift                               |
| target_shift_id         | UUID      | FK → Shift, NOT NULL      | Shift being requested                                   |
| status                  | enum      | NOT NULL, default PENDING | PENDING, APPROVED, REJECTED, CANCELLED                  |
| rejection_reason        | text      | nullable                  | Why swap was rejected (often compliance/fatigue reason) |
| compliance_check_passed | boolean   | nullable                  | Whether swap passes compliance validation               |
| fatigue_impact          | JSONB     | nullable                  | Predicted fatigue impact of the swap on both doctors    |
| created_at              | timestamp | NOT NULL                  | Record creation time                                    |
| updated_at              | timestamp | NOT NULL                  | Last modification time                                  |

**Validation**: requesting_doctor_id ≠ target_doctor_id

---

### Absence

Planned or unplanned doctor absence affecting scheduling.

| Field        | Type      | Constraints             | Description                                           |
| ------------ | --------- | ----------------------- | ----------------------------------------------------- |
| id           | UUID      | PK                      | Unique identifier                                     |
| doctor_id    | UUID      | FK → Doctor, NOT NULL   | Absent doctor                                         |
| absence_type | enum      | NOT NULL                | VACATION, SICK_LEAVE, CONFERENCE, PERSONAL, EMERGENCY |
| start_date   | date      | NOT NULL                | First day of absence                                  |
| end_date     | date      | NOT NULL                | Last day of absence (inclusive)                       |
| is_approved  | boolean   | NOT NULL, default false | Administrative approval status                        |
| notes        | text      | nullable                | Additional context (no medical details per DPA)       |
| created_at   | timestamp | NOT NULL                | Record creation time                                  |

**Validation**: end_date ≥ start_date

---

### DataIngestionJob

Represents a batch data upload operation.

| Field               | Type        | Constraints                  | Description                                                               |
| ------------------- | ----------- | ---------------------------- | ------------------------------------------------------------------------- |
| id                  | UUID        | PK                           | Unique identifier                                                         |
| hospital_id         | UUID        | FK → Hospital, NOT NULL      | Target hospital                                                           |
| data_type           | enum        | NOT NULL                     | HISTORICAL_ROSTER, PATIENT_INFLOW, REST_COMPLIANCE, SHIFT_SWAPS, ABSENCES |
| source_filename     | string(255) | NOT NULL                     | Original uploaded filename                                                |
| file_format         | enum        | NOT NULL                     | CSV, XLSX, JSON                                                           |
| status              | enum        | NOT NULL, default PROCESSING | PROCESSING, COMPLETED, FAILED, PARTIAL                                    |
| total_records       | integer     | NOT NULL, default 0          | Total records in file                                                     |
| accepted_records    | integer     | NOT NULL, default 0          | Records successfully ingested                                             |
| rejected_records    | integer     | NOT NULL, default 0          | Records rejected (validation failure)                                     |
| quarantined_records | integer     | NOT NULL, default 0          | Records quarantined for review (per FR-011)                               |
| error_summary       | JSONB       | nullable                     | Aggregated validation errors                                              |
| started_at          | timestamp   | NOT NULL                     | Processing start time                                                     |
| completed_at        | timestamp   | nullable                     | Processing completion time                                                |
| created_at          | timestamp   | NOT NULL                     | Record creation time                                                      |

---

### PatientInflow

Aggregated patient admission data per department per time period, used for demand forecasting.

| Field           | Type      | Constraints               | Description                       |
| --------------- | --------- | ------------------------- | --------------------------------- |
| id              | UUID      | PK                        | Unique identifier                 |
| department_id   | UUID      | FK → Department, NOT NULL | Department                        |
| period_start    | timestamp | NOT NULL                  | Start of measurement period       |
| period_end      | timestamp | NOT NULL                  | End of measurement period         |
| admission_count | integer   | NOT NULL, ≥0              | Number of patient admissions      |
| emergency_count | integer   | NOT NULL, ≥0              | Number of emergency admissions    |
| average_acuity  | float     | nullable, 1.0–5.0         | Average patient acuity level      |
| source          | enum      | NOT NULL                  | HISTORICAL_IMPORT, REAL_TIME_FEED |
| created_at      | timestamp | NOT NULL                  | Record creation time              |

**Note**: Only aggregated counts — no individual patient data stored (DPA compliance, data separation per R4).

---

### AuditLog

Immutable record of all system actions for compliance and accountability.

| Field         | Type        | Constraints         | Description                                                                                                                                                             |
| ------------- | ----------- | ------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| id            | UUID        | PK                  | Unique identifier                                                                                                                                                       |
| action_type   | enum        | NOT NULL            | SCHEDULE_GENERATED, SCHEDULE_PUBLISHED, ALERT_CREATED, ALERT_ACKNOWLEDGED, ASSIGNMENT_CHANGED, DATA_INGESTED, MODEL_PREDICTION, COMPLIANCE_CHECK, LOGIN, CONFIG_CHANGED |
| actor_id      | string(100) | NOT NULL            | User or system identifier that performed the action                                                                                                                     |
| actor_type    | enum        | NOT NULL            | ADMIN, IT_STAFF, SYSTEM, DOCTOR                                                                                                                                         |
| resource_type | string(50)  | NOT NULL            | Type of resource affected                                                                                                                                               |
| resource_id   | UUID        | NOT NULL            | ID of affected resource                                                                                                                                                 |
| details       | JSONB       | NOT NULL            | Action-specific details                                                                                                                                                 |
| ip_address    | string(45)  | nullable            | Client IP address                                                                                                                                                       |
| created_at    | timestamp   | NOT NULL, immutable | Event timestamp                                                                                                                                                         |

**This table is append-only.** No UPDATE or DELETE operations permitted (FR-007, Principle III).

---

## Join Tables

### doctor_specializations

| Field             | Type | Constraints                   |
| ----------------- | ---- | ----------------------------- |
| doctor_id         | UUID | FK → Doctor, NOT NULL         |
| specialization_id | UUID | FK → Specialization, NOT NULL |

**PK**: (doctor_id, specialization_id)

### doctor_departments

| Field         | Type    | Constraints               |
| ------------- | ------- | ------------------------- |
| doctor_id     | UUID    | FK → Doctor, NOT NULL     |
| department_id | UUID    | FK → Department, NOT NULL |
| is_primary    | boolean | NOT NULL, default false   |

**PK**: (doctor_id, department_id)

---

## Indexes (Key Performance Indexes)

| Table             | Index                                    | Purpose                      |
| ----------------- | ---------------------------------------- | ---------------------------- |
| FatigueAssessment | (doctor_id, assessment_timestamp DESC)   | Latest assessment lookup     |
| Alert             | (hospital_id, status, created_at DESC)   | Active alerts dashboard      |
| ShiftAssignment   | (doctor_id, shift_id)                    | Doctor schedule lookup       |
| Shift             | (schedule_id, start_time)                | Schedule timeline view       |
| PatientInflow     | (department_id, period_start)            | Demand forecasting queries   |
| AuditLog          | (resource_type, resource_id, created_at) | Audit trail queries          |
| AuditLog          | (created_at)                             | Retention policy enforcement |
