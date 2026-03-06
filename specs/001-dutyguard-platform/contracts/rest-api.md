# REST API Contracts: DutyGuard AI Platform

**Feature**: `001-dutyguard-platform` | **Date**: 2026-03-07  
**Base URL**: `/api/v1`  
**Content-Type**: `application/json`  
**Authentication**: Bearer token (JWT)

---

## Common Response Envelope

All responses use a consistent envelope:

```json
{
  "data": { ... },
  "meta": {
    "timestamp": "2026-03-07T10:00:00Z",
    "request_id": "uuid"
  }
}
```

Error responses:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Human-readable description",
    "details": [{ "field": "name", "reason": "required" }]
  },
  "meta": { "timestamp": "...", "request_id": "..." }
}
```

**HTTP Status Codes**: 200 (OK), 201 (Created), 400 (Bad Request), 401 (Unauthorized), 403 (Forbidden), 404 (Not Found), 409 (Conflict), 422 (Unprocessable Entity), 500 (Internal Server Error)

---

## 1. Fatigue Assessment Endpoints (US1)

### GET /doctors/{doctor_id}/fatigue

Get the latest fatigue assessment for a doctor.

**Response** (200):

```json
{
  "data": {
    "id": "uuid",
    "doctor_id": "uuid",
    "risk_score": 72.5,
    "risk_level": "HIGH",
    "assessment_timestamp": "2026-03-07T08:00:00Z",
    "model_version": "v1.2.0",
    "contributing_factors": [
      {
        "factor_name": "consecutive_shifts",
        "shap_value": 22.1,
        "human_label": "6 consecutive shifts worked",
        "detail": "Maximum recommended: 4"
      },
      {
        "factor_name": "night_shift_count_7d",
        "shap_value": 18.3,
        "human_label": "4 night shifts in last 7 days",
        "detail": "Above average for this role"
      },
      {
        "factor_name": "rest_gap_min_7d",
        "shap_value": 15.0,
        "human_label": "Minimum rest gap: 8 hours (last 7 days)",
        "detail": "Below 10-hour policy threshold"
      }
    ]
  }
}
```

### GET /hospitals/{hospital_id}/fatigue/summary

Get fatigue summary across all doctors for a hospital (dashboard heatmap source).

**Query Parameters**:

- `period_start` (date, required): Start of period
- `period_end` (date, required): End of period
- `department_id` (uuid, optional): Filter by department

**Response** (200):

```json
{
  "data": {
    "period_start": "2026-03-01",
    "period_end": "2026-03-07",
    "doctors": [
      {
        "doctor_id": "uuid",
        "name": "Dr. Garcia",
        "department": "Emergency",
        "daily_scores": [
          {
            "date": "2026-03-01",
            "risk_score": 45.0,
            "risk_level": "MODERATE"
          },
          { "date": "2026-03-02", "risk_score": 52.0, "risk_level": "MODERATE" }
        ]
      }
    ],
    "aggregate": {
      "mean_score": 48.2,
      "high_risk_count": 3,
      "moderate_risk_count": 12,
      "low_risk_count": 15
    }
  }
}
```

### POST /hospitals/{hospital_id}/fatigue/assess

Trigger a batch fatigue assessment for all active doctors.

**Request**:

```json
{
  "schedule_id": "uuid (optional — assess against upcoming schedule)"
}
```

**Response** (202 Accepted):

```json
{
  "data": {
    "job_id": "uuid",
    "status": "PROCESSING",
    "doctors_count": 30
  }
}
```

---

## 2. Schedule Endpoints (US2)

### POST /hospitals/{hospital_id}/schedules/generate

Request AI-optimized schedule generation.

**Request**:

```json
{
  "period_start": "2026-03-10",
  "period_end": "2026-03-16",
  "options": {
    "fatigue_weight": 0.7,
    "fairness_weight": 0.2,
    "preference_weight": 0.1,
    "max_solve_time_seconds": 60
  }
}
```

**Response** (202 Accepted):

```json
{
  "data": {
    "schedule_id": "uuid",
    "status": "GENERATING",
    "estimated_duration_seconds": 15
  }
}
```

### GET /schedules/{schedule_id}

Get a schedule with all shifts and assignments.

**Response** (200):

```json
{
  "data": {
    "id": "uuid",
    "hospital_id": "uuid",
    "period_start": "2026-03-10",
    "period_end": "2026-03-16",
    "status": "DRAFT",
    "compliance_status": "COMPLIANT",
    "aggregate_fatigue_score": 38.5,
    "generated_by": "AI_OPTIMIZED",
    "solver_duration_ms": 12400,
    "shifts": [
      {
        "id": "uuid",
        "department": "Emergency",
        "shift_type": "DAY",
        "start_time": "2026-03-10T07:00:00+08:00",
        "end_time": "2026-03-10T19:00:00+08:00",
        "required_specialization": "Emergency Medicine",
        "assignment": {
          "doctor_id": "uuid",
          "doctor_name": "Dr. Santos",
          "assignment_source": "AI_OPTIMIZED",
          "fatigue_score_at_assignment": 35.2
        }
      }
    ]
  }
}
```

### PUT /schedules/{schedule_id}/status

Publish or archive a schedule.

**Request**:

```json
{
  "status": "PUBLISHED"
}
```

**Response** (200): Updated schedule object.

**Error** (409 — if compliance violations exist):

```json
{
  "error": {
    "code": "COMPLIANCE_VIOLATIONS",
    "message": "Cannot publish schedule with unresolved compliance violations",
    "details": [
      {
        "alert_id": "uuid",
        "rule": "MAX_CONSECUTIVE_HOURS",
        "doctor": "Dr. Reyes",
        "description": "Scheduled for 26 consecutive hours (max: 24)"
      }
    ]
  }
}
```

### PUT /schedules/{schedule_id}/assignments/{assignment_id}

Manually reassign a shift (triggers compliance re-check).

**Request**:

```json
{
  "doctor_id": "uuid"
}
```

**Response** (200): Updated assignment with new fatigue score and compliance check result.

**Error** (422 — if reassignment creates violation):

```json
{
  "error": {
    "code": "ASSIGNMENT_VIOLATION",
    "message": "Reassignment would violate compliance rules",
    "details": [
      {
        "rule": "MIN_REST_BETWEEN_SHIFTS",
        "threshold": "10 hours",
        "actual": "7 hours"
      }
    ]
  }
}
```

---

## 3. Compliance & Alert Endpoints (US3)

### POST /schedules/{schedule_id}/compliance/check

Run compliance check on a schedule.

**Response** (200):

```json
{
  "data": {
    "schedule_id": "uuid",
    "compliance_status": "VIOLATIONS_FOUND",
    "violations": [
      {
        "rule_id": "uuid",
        "rule_type": "MAX_CONSECUTIVE_HOURS",
        "severity": "CRITICAL",
        "doctor_id": "uuid",
        "doctor_name": "Dr. Reyes",
        "actual_value": 26,
        "threshold_value": 24,
        "threshold_unit": "HOURS",
        "description": "Dr. Reyes scheduled for 26 consecutive hours on March 12-13"
      }
    ],
    "passed_rules": 14,
    "failed_rules": 1
  }
}
```

### GET /hospitals/{hospital_id}/alerts

List alerts for a hospital.

**Query Parameters**:

- `status` (enum, optional): ACTIVE, ACKNOWLEDGED, RESOLVED, DISMISSED
- `severity` (enum, optional): CRITICAL, WARNING, INFO
- `alert_type` (enum, optional): COMPLIANCE_VIOLATION, FATIGUE_HIGH_RISK, UNDERSTAFFING
- `page` (integer, default 1)
- `page_size` (integer, default 20, max 100)

**Response** (200):

```json
{
  "data": [
    {
      "id": "uuid",
      "alert_type": "COMPLIANCE_VIOLATION",
      "severity": "CRITICAL",
      "status": "ACTIVE",
      "title": "Duty-hour violation: Dr. Reyes",
      "description": "Dr. Reyes is scheduled for 26 consecutive hours on March 12-13, exceeding the 24-hour maximum.",
      "recommended_action": "Reassign the March 13 night shift to reduce consecutive hours below 24.",
      "doctor_id": "uuid",
      "compliance_rule_id": "uuid",
      "created_at": "2026-03-07T10:30:00Z"
    }
  ],
  "meta": {
    "page": 1,
    "page_size": 20,
    "total_count": 3
  }
}
```

### PATCH /alerts/{alert_id}

Acknowledge, resolve, or dismiss an alert.

**Request**:

```json
{
  "status": "ACKNOWLEDGED",
  "note": "Reviewing schedule adjustment options"
}
```

**Response** (200): Updated alert object.

---

## 4. Dashboard Endpoints (US4)

### GET /hospitals/{hospital_id}/dashboard/overview

Main dashboard data aggregation.

**Response** (200):

```json
{
  "data": {
    "fatigue_summary": {
      "high_risk_count": 3,
      "moderate_risk_count": 12,
      "low_risk_count": 15,
      "mean_score": 42.1
    },
    "compliance_summary": {
      "active_violations": 2,
      "violations_last_7_days": 5,
      "compliance_rate_percent": 94.2
    },
    "staffing_summary": {
      "understaffed_shifts_next_7_days": 1,
      "open_swap_requests": 3,
      "pending_absences": 2
    },
    "active_schedule": {
      "id": "uuid",
      "period": "March 10-16, 2026",
      "status": "ACTIVE"
    }
  }
}
```

### GET /hospitals/{hospital_id}/dashboard/heatmap

Fatigue heatmap data for visualization.

**Query Parameters**:

- `period_start` (date, required)
- `period_end` (date, required)
- `department_id` (uuid, optional)

**Response** (200):

```json
{
  "data": {
    "rows": [
      {
        "doctor_id": "uuid",
        "doctor_name": "Dr. Garcia",
        "department": "Emergency",
        "cells": [
          {
            "date": "2026-03-01",
            "score": 45,
            "level": "MODERATE",
            "on_shift": true
          },
          {
            "date": "2026-03-02",
            "score": null,
            "level": null,
            "on_shift": false
          }
        ]
      }
    ],
    "legend": {
      "LOW": { "range": "0-39", "color": "#4CAF50" },
      "MODERATE": { "range": "40-69", "color": "#FF9800" },
      "HIGH": { "range": "70-100", "color": "#F44336" }
    }
  }
}
```

### GET /doctors/{doctor_id}/dashboard/detail

Doctor detail drill-down view.

**Response** (200):

```json
{
  "data": {
    "doctor": {
      "id": "uuid",
      "name": "Dr. Garcia",
      "specializations": ["Emergency Medicine"],
      "departments": ["Emergency"],
      "employment_type": "FULL_TIME",
      "seniority_level": "ATTENDING"
    },
    "current_fatigue": {
      "risk_score": 72.5,
      "risk_level": "HIGH",
      "contributing_factors": [ ... ]
    },
    "fatigue_trend": [
      { "date": "2026-02-28", "score": 55.0 },
      { "date": "2026-03-01", "score": 60.2 },
      { "date": "2026-03-07", "score": 72.5 }
    ],
    "upcoming_shifts": [
      {
        "shift_id": "uuid",
        "date": "2026-03-10",
        "shift_type": "DAY",
        "department": "Emergency",
        "projected_fatigue_after": 68.0
      }
    ],
    "compliance_status": {
      "active_violations": 0,
      "hours_this_week": 48,
      "max_hours_this_week": 80,
      "consecutive_days": 3,
      "max_consecutive_days": 6
    }
  }
}
```

---

## 5. Data Ingestion Endpoints (US5)

### POST /hospitals/{hospital_id}/ingestion/upload

Upload a data file for ingestion.

**Content-Type**: `multipart/form-data`

**Form Fields**:

- `file` (file, required): CSV, XLSX, or JSON file
- `data_type` (string, required): HISTORICAL_ROSTER | PATIENT_INFLOW | REST_COMPLIANCE | SHIFT_SWAPS | ABSENCES

**Response** (202 Accepted):

```json
{
  "data": {
    "job_id": "uuid",
    "status": "PROCESSING",
    "filename": "roster_2025.csv",
    "data_type": "HISTORICAL_ROSTER"
  }
}
```

### GET /ingestion/jobs/{job_id}

Check the status of an ingestion job.

**Response** (200):

```json
{
  "data": {
    "id": "uuid",
    "status": "COMPLETED",
    "data_type": "HISTORICAL_ROSTER",
    "source_filename": "roster_2025.csv",
    "total_records": 1000,
    "accepted_records": 985,
    "rejected_records": 10,
    "quarantined_records": 5,
    "error_summary": [
      {
        "error_type": "MISSING_REQUIRED_FIELD",
        "field": "doctor_employee_id",
        "affected_rows": [45, 102, 305],
        "count": 3
      },
      {
        "error_type": "INVALID_DATE_FORMAT",
        "field": "shift_start",
        "affected_rows": [88, 99],
        "count": 2
      }
    ],
    "started_at": "2026-03-07T10:00:00Z",
    "completed_at": "2026-03-07T10:02:30Z"
  }
}
```

---

## 6. Configuration Endpoints

### GET /hospitals/{hospital_id}/compliance-rules

List compliance rules for a hospital.

**Response** (200):

```json
{
  "data": [
    {
      "id": "uuid",
      "rule_type": "MAX_CONSECUTIVE_HOURS",
      "threshold_value": 24,
      "threshold_unit": "HOURS",
      "severity": "CRITICAL",
      "department": null,
      "description": "Maximum consecutive duty hours",
      "is_active": true
    }
  ]
}
```

### POST /hospitals/{hospital_id}/compliance-rules

Create a new compliance rule.

### PUT /compliance-rules/{rule_id}

Update a compliance rule.

### GET /hospitals/{hospital_id}/model/metrics

Get AI model performance metrics (FR-009).

**Response** (200):

```json
{
  "data": {
    "model_version": "v1.2.0",
    "trained_at": "2026-03-01T00:00:00Z",
    "training_data_range": {
      "start": "2025-09-01",
      "end": "2026-02-28"
    },
    "metrics": {
      "precision": 0.83,
      "recall": 0.78,
      "f1_score": 0.8,
      "auc_roc": 0.86,
      "brier_score": 0.12,
      "calibration_error": 0.04
    },
    "feature_importance": [
      { "feature": "rolling_7d_hours", "importance": 0.18 },
      { "feature": "consecutive_shifts", "importance": 0.15 },
      { "feature": "min_rest_gap_7d", "importance": 0.13 }
    ]
  }
}
```

---

## 7. Doctor Self-Service Endpoints (DPA RA 10173)

### GET /me

Get the authenticated doctor's own profile, latest fatigue score, and upcoming schedule.

**Requires**: DOCTOR role

**Response** (200):

```json
{
  "data": {
    "doctor": {
      "id": "uuid",
      "name": "Dr. Garcia",
      "email": "garcia@hospital.ph",
      "specializations": ["Emergency Medicine"],
      "departments": ["Emergency"],
      "employment_type": "FULL_TIME",
      "seniority_level": "ATTENDING",
      "consent_given": true,
      "consent_date": "2026-01-15T08:00:00Z"
    },
    "current_fatigue": {
      "risk_score": 45.0,
      "risk_level": "MODERATE",
      "contributing_factors": [ ... ]
    },
    "upcoming_shifts": [
      {
        "shift_id": "uuid",
        "date": "2026-03-10",
        "shift_type": "DAY",
        "department": "Emergency",
        "start_time": "2026-03-10T07:00:00+08:00",
        "end_time": "2026-03-10T19:00:00+08:00"
      }
    ]
  }
}
```

### PUT /me/consent

Update AI monitoring consent status (DPA RA 10173 compliance).

**Requires**: DOCTOR role

**Request**:

```json
{
  "consent_given": true
}
```

**Response** (200):

```json
{
  "data": {
    "consent_given": true,
    "consent_date": "2026-03-07T10:00:00Z",
    "message": "Your consent for AI-based fatigue monitoring has been updated."
  }
}
```

### POST /me/data-request

Submit a data subject rights request per DPA RA 10173 (access, correction, objection).

**Requires**: DOCTOR role

**Request**:

```json
{
  "request_type": "ACCESS",
  "description": "Request copy of all my fatigue assessment data"
}
```

**Allowed `request_type` values**: ACCESS, CORRECTION, OBJECTION, ERASURE

**Response** (201 Created):

```json
{
  "data": {
    "request_id": "uuid",
    "request_type": "ACCESS",
    "status": "PENDING",
    "submitted_at": "2026-03-07T10:00:00Z",
    "message": "Your request has been logged. An administrator will process it within 30 days per DPA RA 10173."
  }
}
```

---

## 8. Shift Swap Endpoints (US2)

### POST /schedules/{schedule_id}/swap-requests

Create a shift swap request with automatic compliance and fatigue pre-check.

**Requires**: ADMIN or DOCTOR role

**Request**:

```json
{
  "requesting_doctor_id": "uuid",
  "target_doctor_id": "uuid",
  "original_shift_id": "uuid",
  "target_shift_id": "uuid"
}
```

**Response** (201 Created):

```json
{
  "data": {
    "id": "uuid",
    "status": "PENDING",
    "compliance_check_passed": true,
    "fatigue_impact": {
      "requesting_doctor": {
        "current_score": 45.0,
        "projected_score_after_swap": 38.0,
        "change": -7.0
      },
      "target_doctor": {
        "current_score": 32.0,
        "projected_score_after_swap": 48.0,
        "change": 16.0
      }
    }
  }
}
```

**Error** (422 — if swap violates compliance):

```json
{
  "error": {
    "code": "SWAP_COMPLIANCE_VIOLATION",
    "message": "Swap would create a compliance violation",
    "details": [
      {
        "doctor": "Dr. Santos",
        "rule": "MIN_REST_BETWEEN_SHIFTS",
        "threshold": "10 hours",
        "actual": "6 hours"
      }
    ]
  }
}
```

### GET /schedules/{schedule_id}/swap-requests

List swap requests for a schedule.

**Query Parameters**:

- `status` (enum, optional): PENDING, APPROVED, REJECTED, CANCELLED

**Response** (200):

```json
{
  "data": [
    {
      "id": "uuid",
      "requesting_doctor": { "id": "uuid", "name": "Dr. Garcia" },
      "target_doctor": { "id": "uuid", "name": "Dr. Santos" },
      "original_shift": {
        "id": "uuid",
        "date": "2026-03-12",
        "shift_type": "DAY"
      },
      "target_shift": {
        "id": "uuid",
        "date": "2026-03-13",
        "shift_type": "NIGHT"
      },
      "status": "PENDING",
      "compliance_check_passed": true,
      "created_at": "2026-03-07T10:00:00Z"
    }
  ]
}
```

### PATCH /swap-requests/{swap_request_id}

Approve, reject, or cancel a swap request.

**Requires**: ADMIN role (for approve/reject), DOCTOR role (for cancel own request)

**Request**:

```json
{
  "status": "APPROVED"
}
```

**Response** (200): Updated swap request object with updated shift assignments.

**Error** (409 — if schedule has changed since pre-check):

```json
{
  "error": {
    "code": "SWAP_STALE",
    "message": "Schedule has changed since swap was requested. Please re-check compliance.",
    "details": []
  }
}
```

---

## 9. Emergency Override Endpoints (US3)

### POST /hospitals/{hospital_id}/emergency-override

Activate emergency override mode for a hospital (relaxes soft constraints, keeps core safety thresholds).

**Requires**: ADMIN role

**Request**:

```json
{
  "reason": "Mass casualty event — bus accident with 30+ patients",
  "estimated_duration_hours": 24
}
```

**Response** (201 Created):

```json
{
  "data": {
    "hospital_id": "uuid",
    "is_active": true,
    "activated_at": "2026-03-07T14:00:00Z",
    "estimated_end": "2026-03-08T14:00:00Z",
    "reason": "Mass casualty event — bus accident with 30+ patients",
    "relaxed_constraints": [
      "MAX_WEEKLY_HOURS",
      "FAIRNESS_WEIGHT",
      "PREFERENCE_WEIGHT"
    ],
    "preserved_constraints": [
      "MAX_CONSECUTIVE_HOURS (24h)",
      "MIN_REST_BETWEEN_SHIFTS (8h)"
    ],
    "activated_by": "admin@hospital.ph"
  }
}
```

### DELETE /hospitals/{hospital_id}/emergency-override

Deactivate emergency override mode.

**Requires**: ADMIN role

**Response** (200):

```json
{
  "data": {
    "hospital_id": "uuid",
    "is_active": false,
    "deactivated_at": "2026-03-08T10:00:00Z",
    "duration_hours": 20,
    "message": "Emergency override deactivated. Normal constraint enforcement resumed."
  }
}
```

### GET /hospitals/{hospital_id}/emergency-override/status

Check current emergency override status.

**Response** (200):

```json
{
  "data": {
    "is_active": true,
    "activated_at": "2026-03-07T14:00:00Z",
    "estimated_end": "2026-03-08T14:00:00Z",
    "elapsed_hours": 4,
    "reason": "Mass casualty event — bus accident with 30+ patients"
  }
}
```
