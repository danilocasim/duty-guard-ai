export type UUID = string;

export type UserRole = "ADMIN" | "IT_STAFF" | "DOCTOR";

export interface Hospital {
  id: UUID;
  name: string;
  location: string;
  timezone: string;
  is_active: boolean;
}

export interface Department {
  id: UUID;
  hospital_id: UUID;
  name: string;
  min_staff_per_shift: number;
  is_active: boolean;
}

export interface Doctor {
  id: UUID;
  hospital_id: UUID;
  employee_id: string;
  first_name: string;
  last_name: string;
  email?: string | null;
  employment_type: "FULL_TIME" | "PART_TIME" | "CONSULTANT";
  seniority_level: "RESIDENT" | "FELLOW" | "ATTENDING" | "SENIOR_ATTENDING";
  is_active: boolean;
  hire_date: string;
  consent_given: boolean;
  consent_date?: string | null;
}

export interface Schedule {
  id: UUID;
  hospital_id: UUID;
  period_start: string;
  period_end: string;
  status: "DRAFT" | "PUBLISHED" | "ACTIVE" | "ARCHIVED";
  compliance_status: "PENDING" | "COMPLIANT" | "VIOLATIONS_FOUND";
  aggregate_fatigue_score?: number | null;
}

export interface Shift {
  id: UUID;
  schedule_id: UUID;
  department_id: UUID;
  required_specialization_id?: UUID | null;
  shift_type: "DAY" | "EVENING" | "NIGHT" | "EXTENDED";
  start_time: string;
  end_time: string;
}

export interface FatigueAssessment {
  id: UUID;
  doctor_id: UUID;
  risk_score: number;
  risk_level: "LOW" | "MODERATE" | "HIGH";
  assessment_timestamp: string;
  model_version: string;
}

export interface Alert {
  id: UUID;
  hospital_id: UUID;
  alert_type: "COMPLIANCE_VIOLATION" | "FATIGUE_HIGH_RISK" | "UNDERSTAFFING" | "SCHEDULE_CONFLICT";
  severity: "CRITICAL" | "WARNING" | "INFO";
  status: "ACTIVE" | "ACKNOWLEDGED" | "RESOLVED" | "DISMISSED";
  title: string;
  description: string;
  recommended_action?: string | null;
  doctor_id?: UUID | null;
  schedule_id?: UUID | null;
  compliance_rule_id?: UUID | null;
  created_at?: string;
}

export interface ShiftAssignment {
  id: UUID;
  shift_id: UUID;
  doctor_id: UUID;
  doctor_name?: string;
  assignment_source: "AI_OPTIMIZED" | "MANUAL" | "SWAP";
  fatigue_score_at_assignment?: number | null;
}

export interface ShiftSwapRequest {
  id: UUID;
  requesting_doctor_id: UUID;
  target_doctor_id: UUID;
  original_shift_id: UUID;
  target_shift_id: UUID;
  status: "PENDING" | "APPROVED" | "REJECTED" | "CANCELLED";
  compliance_check_passed?: boolean | null;
  fatigue_impact?: {
    requesting_doctor: {
      current_score?: number | null;
      projected_score_after_swap?: number | null;
      change?: number | null;
    };
    target_doctor: {
      current_score?: number | null;
      projected_score_after_swap?: number | null;
      change?: number | null;
    };
  } | null;
  created_at?: string;
}
