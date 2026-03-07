"""Compliance engine & alert lifecycle management (T048 + T049).

Responsibilities:
  - Evaluate a schedule against all active ComplianceRules for the hospital.
  - Cross-department strictest-rule resolution (when a doctor works across
    departments, the most restrictive applicable rule wins).
  - Per-doctor violation detection.
  - Proactive violation prediction (flag assignments that will breach rules
    if the schedule is published).
  - Generate Alert records for each violation found.
  - Alert lifecycle: create, acknowledge, resolve, dismiss (immutable audit).
"""

from __future__ import annotations

import logging
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.metrics import metrics
from src.models.alert import Alert, AlertStatus, AlertType
from src.models.audit import AuditActionType, AuditActorType, AuditLog
from src.models.compliance import ComplianceRule, RuleType, Severity, ThresholdUnit
from src.models.doctor import Doctor
from src.models.doctor_join_tables import doctor_departments
from src.models.schedule import ComplianceStatus, Schedule
from src.models.shift import Shift, ShiftAssignment

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class AlertNotFoundError(Exception):
    pass


class InvalidAlertTransitionError(Exception):
    pass


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass
class Violation:
    """Single rule violation for a specific doctor."""

    rule_id: uuid.UUID
    rule_type: str
    severity: str
    doctor_id: uuid.UUID
    doctor_name: str
    actual_value: float
    threshold_value: float
    threshold_unit: str
    description: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": str(self.rule_id),
            "rule_type": self.rule_type,
            "severity": self.severity,
            "doctor_id": str(self.doctor_id),
            "doctor_name": self.doctor_name,
            "actual_value": self.actual_value,
            "threshold_value": self.threshold_value,
            "threshold_unit": self.threshold_unit,
            "description": self.description,
        }


@dataclass
class ComplianceCheckResult:
    """Outcome of a full compliance check on a schedule."""

    schedule_id: uuid.UUID
    compliance_status: str
    violations: list[Violation] = field(default_factory=list)
    passed_rules: int = 0
    failed_rules: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "schedule_id": str(self.schedule_id),
            "compliance_status": self.compliance_status,
            "violations": [v.to_dict() for v in self.violations],
            "passed_rules": self.passed_rules,
            "failed_rules": self.failed_rules,
        }


# ---------------------------------------------------------------------------
# Helper: load doctor data
# ---------------------------------------------------------------------------


@dataclass
class _DoctorInfo:
    id: uuid.UUID
    name: str
    department_ids: set[uuid.UUID]


async def _load_doctors_for_schedule(
    session: AsyncSession,
    hospital_id: uuid.UUID,
) -> dict[uuid.UUID, _DoctorInfo]:
    """Load all active doctors for the hospital with their department links."""
    stmt = select(Doctor).where(
        Doctor.hospital_id == hospital_id,
        Doctor.is_active.is_(True),
    )
    result = await session.execute(stmt)
    doctors = result.scalars().all()

    # Load department mappings
    dept_stmt = select(doctor_departments)
    dept_result = await session.execute(dept_stmt)
    dept_rows = dept_result.all()

    doctor_depts: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for row in dept_rows:
        doctor_depts[row.doctor_id].add(row.department_id)

    info_map: dict[uuid.UUID, _DoctorInfo] = {}
    for doc in doctors:
        info_map[doc.id] = _DoctorInfo(
            id=doc.id,
            name=f"Dr. {doc.first_name} {doc.last_name}",
            department_ids=doctor_depts.get(doc.id, set()),
        )
    return info_map


# ---------------------------------------------------------------------------
# Helper: build doctor-shift timeline
# ---------------------------------------------------------------------------


@dataclass
class _AssignedShift:
    shift_id: uuid.UUID
    department_id: uuid.UUID
    start_time: datetime
    end_time: datetime


async def _build_doctor_timelines(
    session: AsyncSession,
    schedule_id: uuid.UUID,
) -> dict[uuid.UUID, list[_AssignedShift]]:
    """Build a sorted timeline of assigned shifts per doctor."""
    shifts_stmt = select(Shift).where(Shift.schedule_id == schedule_id).order_by(Shift.start_time)
    shifts_result = await session.execute(shifts_stmt)
    shifts = shifts_result.scalars().all()

    shift_map: dict[uuid.UUID, Shift] = {s.id: s for s in shifts}
    shift_ids = list(shift_map.keys())

    if not shift_ids:
        return {}

    assignments_stmt = select(ShiftAssignment).where(
        ShiftAssignment.shift_id.in_(shift_ids),
    )
    assignments_result = await session.execute(assignments_stmt)
    assignments = assignments_result.scalars().all()

    timelines: dict[uuid.UUID, list[_AssignedShift]] = defaultdict(list)
    for sa in assignments:
        shift = shift_map[sa.shift_id]
        timelines[sa.doctor_id].append(
            _AssignedShift(
                shift_id=shift.id,
                department_id=shift.department_id,
                start_time=shift.start_time,
                end_time=shift.end_time,
            )
        )

    # Sort each timeline by start_time
    for doctor_id in timelines:
        timelines[doctor_id].sort(key=lambda s: s.start_time)

    return dict(timelines)


# ---------------------------------------------------------------------------
# Rule evaluation functions
# ---------------------------------------------------------------------------


def _check_max_consecutive_hours(
    shifts: list[_AssignedShift],
    threshold: float,
) -> tuple[bool, float]:
    """Check maximum consecutive working hours.

    Merges overlapping/adjacent shifts and finds the longest continuous
    work period.
    """
    if not shifts:
        return True, 0.0

    # Merge overlapping/adjacent shifts (gap < 30 min counts as continuous)
    merged: list[tuple[datetime, datetime]] = []
    for s in shifts:
        if merged and s.start_time <= merged[-1][1] + timedelta(minutes=30):
            merged[-1] = (merged[-1][0], max(merged[-1][1], s.end_time))
        else:
            merged.append((s.start_time, s.end_time))

    max_hours = max(
        (end - start).total_seconds() / 3600 for start, end in merged
    )
    return max_hours <= threshold, round(max_hours, 1)


def _check_min_rest_between_shifts(
    shifts: list[_AssignedShift],
    threshold: float,
) -> tuple[bool, float]:
    """Check minimum rest hours between consecutive shifts."""
    if len(shifts) < 2:
        return True, float("inf")

    min_rest = float("inf")
    for i in range(len(shifts) - 1):
        gap_hours = (shifts[i + 1].start_time - shifts[i].end_time).total_seconds() / 3600
        min_rest = min(min_rest, gap_hours)

    return min_rest >= threshold, round(min_rest, 1)


def _check_max_weekly_hours(
    shifts: list[_AssignedShift],
    threshold: float,
    period_days: int | None,
) -> tuple[bool, float]:
    """Check maximum hours in a rolling period (default 7 days)."""
    if not shifts:
        return True, 0.0

    window_days = period_days or 7
    worst = 0.0

    for anchor in shifts:
        window_end = anchor.start_time + timedelta(days=window_days)
        total_hours = sum(
            (s.end_time - s.start_time).total_seconds() / 3600
            for s in shifts
            if s.start_time >= anchor.start_time and s.start_time < window_end
        )
        worst = max(worst, total_hours)

    return worst <= threshold, round(worst, 1)


def _check_max_consecutive_days(
    shifts: list[_AssignedShift],
    threshold: float,
) -> tuple[bool, float]:
    """Check maximum consecutive calendar days with shifts."""
    if not shifts:
        return True, 0.0

    # Collect unique dates
    work_dates = sorted({s.start_time.date() for s in shifts})
    if not work_dates:
        return True, 0.0

    max_streak = 1
    current_streak = 1
    for i in range(1, len(work_dates)):
        if (work_dates[i] - work_dates[i - 1]).days == 1:
            current_streak += 1
            max_streak = max(max_streak, current_streak)
        else:
            current_streak = 1

    return max_streak <= threshold, float(max_streak)


def _check_min_days_off_per_period(
    shifts: list[_AssignedShift],
    threshold: float,
    period_days: int | None,
) -> tuple[bool, float]:
    """Check minimum days off in a rolling period."""
    if not shifts:
        return True, float(period_days or 7)

    window_days = period_days or 7
    work_dates = {s.start_time.date() for s in shifts}

    if not work_dates:
        return True, float(window_days)

    all_dates = sorted(work_dates)
    first_date = all_dates[0]
    last_date = all_dates[-1]

    # Worst case: find the window with fewest days off
    min_days_off = float("inf")
    current = first_date
    while current + timedelta(days=window_days - 1) <= last_date:
        days_in_window = {
            current + timedelta(days=d) for d in range(window_days)
        }
        days_off = len(days_in_window - work_dates)
        min_days_off = min(min_days_off, days_off)
        current += timedelta(days=1)

    if min_days_off == float("inf"):
        min_days_off = float(window_days)

    return min_days_off >= threshold, float(min_days_off)


# ---------------------------------------------------------------------------
# Resolve strictest rules across departments
# ---------------------------------------------------------------------------


def _resolve_strictest_rules(
    rules: list[ComplianceRule],
    doctor_dept_ids: set[uuid.UUID],
) -> dict[RuleType, ComplianceRule]:
    """For a doctor working across departments, pick the most restrictive
    applicable rule per rule_type.

    Hospital-wide rules (department_id=None) apply to all doctors.
    Department-specific rules apply only if the doctor works in that dept.
    The strictest (lowest threshold for max rules, highest for min rules) wins.
    """
    applicable: dict[RuleType, list[ComplianceRule]] = defaultdict(list)

    for rule in rules:
        if not rule.is_active:
            continue
        # Hospital-wide or matching department
        if rule.department_id is None or rule.department_id in doctor_dept_ids:
            applicable[rule.rule_type].append(rule)

    resolved: dict[RuleType, ComplianceRule] = {}
    for rule_type, candidates in applicable.items():
        if rule_type in (
            RuleType.MAX_CONSECUTIVE_HOURS,
            RuleType.MAX_WEEKLY_HOURS,
            RuleType.MAX_CONSECUTIVE_DAYS,
        ):
            # Lower threshold = stricter for max rules
            resolved[rule_type] = min(candidates, key=lambda r: r.threshold_value)
        elif rule_type in (
            RuleType.MIN_REST_BETWEEN_SHIFTS,
            RuleType.MIN_DAYS_OFF_PER_PERIOD,
        ):
            # Higher threshold = stricter for min rules
            resolved[rule_type] = max(candidates, key=lambda r: r.threshold_value)
        else:
            resolved[rule_type] = candidates[0]

    return resolved


# ---------------------------------------------------------------------------
# Evaluate a single doctor against resolved rules
# ---------------------------------------------------------------------------


_RULE_CHECKERS = {
    RuleType.MAX_CONSECUTIVE_HOURS: lambda shifts, rule: _check_max_consecutive_hours(
        shifts, rule.threshold_value
    ),
    RuleType.MIN_REST_BETWEEN_SHIFTS: lambda shifts, rule: _check_min_rest_between_shifts(
        shifts, rule.threshold_value
    ),
    RuleType.MAX_WEEKLY_HOURS: lambda shifts, rule: _check_max_weekly_hours(
        shifts, rule.threshold_value, rule.period_days
    ),
    RuleType.MAX_CONSECUTIVE_DAYS: lambda shifts, rule: _check_max_consecutive_days(
        shifts, rule.threshold_value
    ),
    RuleType.MIN_DAYS_OFF_PER_PERIOD: lambda shifts, rule: _check_min_days_off_per_period(
        shifts, rule.threshold_value, rule.period_days
    ),
}


def _evaluate_doctor(
    doctor: _DoctorInfo,
    shifts: list[_AssignedShift],
    resolved_rules: dict[RuleType, ComplianceRule],
) -> tuple[list[Violation], int]:
    """Evaluate one doctor against their resolved rules.

    Returns (violations, passed_count).
    """
    violations: list[Violation] = []
    passed = 0

    for rule_type, rule in resolved_rules.items():
        checker = _RULE_CHECKERS.get(rule_type)
        if not checker:
            logger.warning("No checker for rule_type=%s", rule_type)
            continue

        is_ok, actual_value = checker(shifts, rule)
        if is_ok:
            passed += 1
        else:
            description = _build_violation_description(
                doctor.name, rule, actual_value
            )
            violations.append(
                Violation(
                    rule_id=rule.id,
                    rule_type=rule.rule_type.value,
                    severity=rule.severity.value,
                    doctor_id=doctor.id,
                    doctor_name=doctor.name,
                    actual_value=actual_value,
                    threshold_value=rule.threshold_value,
                    threshold_unit=rule.threshold_unit.value,
                    description=description,
                )
            )

    return violations, passed


def _build_violation_description(
    doctor_name: str,
    rule: ComplianceRule,
    actual_value: float,
) -> str:
    """Generate a human-readable violation description."""
    templates = {
        RuleType.MAX_CONSECUTIVE_HOURS: (
            f"{doctor_name} scheduled for {actual_value} consecutive hours, "
            f"exceeding the {rule.threshold_value}-hour maximum"
        ),
        RuleType.MIN_REST_BETWEEN_SHIFTS: (
            f"{doctor_name} has only {actual_value} hours of rest between shifts, "
            f"below the {rule.threshold_value}-hour minimum"
        ),
        RuleType.MAX_WEEKLY_HOURS: (
            f"{doctor_name} scheduled for {actual_value} hours in a "
            f"{rule.period_days or 7}-day period, exceeding the "
            f"{rule.threshold_value}-hour maximum"
        ),
        RuleType.MAX_CONSECUTIVE_DAYS: (
            f"{doctor_name} scheduled for {int(actual_value)} consecutive days, "
            f"exceeding the {int(rule.threshold_value)}-day maximum"
        ),
        RuleType.MIN_DAYS_OFF_PER_PERIOD: (
            f"{doctor_name} has only {int(actual_value)} days off in a "
            f"{rule.period_days or 7}-day period, below the "
            f"{int(rule.threshold_value)}-day minimum"
        ),
    }
    return templates.get(
        rule.rule_type,
        f"{doctor_name} violates {rule.rule_type.value}: "
        f"actual={actual_value}, threshold={rule.threshold_value}",
    )


# ---------------------------------------------------------------------------
# Public API: run compliance check
# ---------------------------------------------------------------------------


async def check_schedule_compliance(
    session: AsyncSession,
    schedule_id: uuid.UUID,
    *,
    create_alerts: bool = True,
) -> ComplianceCheckResult:
    """Evaluate a schedule against all active compliance rules.

    Steps:
      1. Load the schedule and its hospital's active compliance rules.
      2. Build per-doctor shift timelines.
      3. Resolve the strictest applicable rule per rule-type per doctor
         (cross-department resolution).
      4. Evaluate each doctor against their resolved rules.
      5. Optionally create Alert records for violations found.
      6. Update the schedule's compliance_status.

    Returns a ComplianceCheckResult with the outcome.
    """
    # 1. Load schedule
    schedule = await session.get(Schedule, schedule_id)
    if not schedule:
        msg = f"Schedule {schedule_id} not found"
        raise ValueError(msg)

    # 2. Load active rules for the hospital
    rules_stmt = select(ComplianceRule).where(
        ComplianceRule.hospital_id == schedule.hospital_id,
        ComplianceRule.is_active.is_(True),
    )
    rules_result = await session.execute(rules_stmt)
    rules: list[ComplianceRule] = list(rules_result.scalars().all())

    if not rules:
        # No rules configured — mark compliant
        schedule.compliance_status = ComplianceStatus.COMPLIANT
        await session.commit()
        return ComplianceCheckResult(
            schedule_id=schedule_id,
            compliance_status=ComplianceStatus.COMPLIANT.value,
            passed_rules=0,
            failed_rules=0,
        )

    # 3. Load doctors and timelines
    doctors = await _load_doctors_for_schedule(session, schedule.hospital_id)
    timelines = await _build_doctor_timelines(session, schedule_id)

    # 4. Evaluate each doctor
    all_violations: list[Violation] = []
    total_passed = 0

    for doctor_id, shifts in timelines.items():
        doctor = doctors.get(doctor_id)
        if not doctor:
            continue

        resolved_rules = _resolve_strictest_rules(rules, doctor.department_ids)
        violations, passed = _evaluate_doctor(doctor, shifts, resolved_rules)
        all_violations.extend(violations)
        total_passed += passed

    # 5. Determine compliance status
    failed_rule_ids = {v.rule_id for v in all_violations}
    compliance_status = (
        ComplianceStatus.VIOLATIONS_FOUND
        if all_violations
        else ComplianceStatus.COMPLIANT
    )

    # 6. Update schedule
    schedule.compliance_status = compliance_status
    await session.flush()

    # 7. Create alert records (if requested)
    if create_alerts and all_violations:
        await _create_alerts_for_violations(
            session, schedule, all_violations
        )

    await session.commit()

    # Metrics
    metrics.inc_counter("compliance_check_total")
    if all_violations:
        metrics.inc_counter("compliance_violations_total", len(all_violations))

    return ComplianceCheckResult(
        schedule_id=schedule_id,
        compliance_status=compliance_status.value,
        violations=all_violations,
        passed_rules=total_passed,
        failed_rules=len(failed_rule_ids),
    )


# ---------------------------------------------------------------------------
# Alert creation from violations
# ---------------------------------------------------------------------------


async def _create_alerts_for_violations(
    session: AsyncSession,
    schedule: Schedule,
    violations: list[Violation],
) -> list[Alert]:
    """Create Alert records for each violation found.

    Deduplicates: if an ACTIVE alert already exists for the same schedule +
    rule + doctor, skip creating a duplicate.
    """
    # Check for existing active alerts to avoid duplicates
    existing_stmt = select(Alert).where(
        Alert.schedule_id == schedule.id,
        Alert.status == AlertStatus.ACTIVE,
        Alert.alert_type == AlertType.COMPLIANCE_VIOLATION,
    )
    existing_result = await session.execute(existing_stmt)
    existing_alerts = existing_result.scalars().all()

    existing_keys: set[tuple[str, str]] = set()
    for ea in existing_alerts:
        if ea.doctor_id and ea.compliance_rule_id:
            existing_keys.add((str(ea.doctor_id), str(ea.compliance_rule_id)))

    created: list[Alert] = []
    for v in violations:
        key = (str(v.doctor_id), str(v.rule_id))
        if key in existing_keys:
            continue

        alert = Alert(
            hospital_id=schedule.hospital_id,
            alert_type=AlertType.COMPLIANCE_VIOLATION,
            severity=Severity(v.severity),
            status=AlertStatus.ACTIVE,
            title=f"Duty-hour violation: {v.doctor_name}",
            description=v.description,
            recommended_action=_suggest_action(v),
            doctor_id=v.doctor_id,
            schedule_id=schedule.id,
            compliance_rule_id=v.rule_id,
            violation_details={
                "actual_value": v.actual_value,
                "threshold_value": v.threshold_value,
                "threshold_unit": v.threshold_unit,
                "rule_type": v.rule_type,
            },
        )
        session.add(alert)
        created.append(alert)

    return created


def _suggest_action(violation: Violation) -> str:
    """Generate a recommended action for a violation."""
    suggestions = {
        RuleType.MAX_CONSECUTIVE_HOURS.value: (
            f"Reassign or split shifts to reduce {violation.doctor_name}'s "
            f"consecutive hours below {violation.threshold_value}."
        ),
        RuleType.MIN_REST_BETWEEN_SHIFTS.value: (
            f"Add a gap between {violation.doctor_name}'s back-to-back shifts "
            f"to ensure at least {violation.threshold_value} hours of rest."
        ),
        RuleType.MAX_WEEKLY_HOURS.value: (
            f"Redistribute {violation.doctor_name}'s shifts across the period "
            f"to keep weekly hours below {violation.threshold_value}."
        ),
        RuleType.MAX_CONSECUTIVE_DAYS.value: (
            f"Schedule a day off for {violation.doctor_name} to break the "
            f"streak of {int(violation.actual_value)} consecutive days."
        ),
        RuleType.MIN_DAYS_OFF_PER_PERIOD.value: (
            f"Add rest days for {violation.doctor_name} to meet the minimum "
            f"of {int(violation.threshold_value)} days off per period."
        ),
    }
    return suggestions.get(
        violation.rule_type,
        f"Review and adjust schedule for {violation.doctor_name}.",
    )


# ===========================================================================
# Alert lifecycle management  (T049)
# ===========================================================================

# Valid state transitions for alerts:
#   ACTIVE → ACKNOWLEDGED
#   ACTIVE → DISMISSED (mandatory reason)
#   ACKNOWLEDGED → RESOLVED
#   ACKNOWLEDGED → DISMISSED (mandatory reason)
_VALID_TRANSITIONS: dict[AlertStatus, set[AlertStatus]] = {
    AlertStatus.ACTIVE: {AlertStatus.ACKNOWLEDGED, AlertStatus.DISMISSED},
    AlertStatus.ACKNOWLEDGED: {AlertStatus.RESOLVED, AlertStatus.DISMISSED},
    # terminal states — no further transitions
    AlertStatus.RESOLVED: set(),
    AlertStatus.DISMISSED: set(),
}


async def get_alert(session: AsyncSession, alert_id: uuid.UUID) -> Alert:
    """Fetch an alert by ID or raise AlertNotFoundError."""
    alert = await session.get(Alert, alert_id)
    if not alert:
        raise AlertNotFoundError(f"Alert {alert_id} not found")
    return alert


async def list_alerts(
    session: AsyncSession,
    hospital_id: uuid.UUID,
    *,
    status_filter: AlertStatus | None = None,
    severity_filter: Severity | None = None,
    alert_type_filter: AlertType | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Alert], int]:
    """List alerts for a hospital with optional filters and pagination.

    Returns (alerts, total_count).
    """
    base = select(Alert).where(Alert.hospital_id == hospital_id)

    if status_filter is not None:
        base = base.where(Alert.status == status_filter)
    if severity_filter is not None:
        base = base.where(Alert.severity == severity_filter)
    if alert_type_filter is not None:
        base = base.where(Alert.alert_type == alert_type_filter)

    # Total count
    count_stmt = select(func.count()).select_from(base.subquery())
    total_count = (await session.execute(count_stmt)).scalar() or 0

    # Paginated results (newest first)
    offset = (page - 1) * page_size
    data_stmt = base.order_by(Alert.created_at.desc()).offset(offset).limit(page_size)
    result = await session.execute(data_stmt)
    alerts = list(result.scalars().all())

    return alerts, total_count


async def acknowledge_alert(
    session: AsyncSession,
    alert_id: uuid.UUID,
    *,
    acknowledged_by: str,
    note: str | None = None,
) -> Alert:
    """Transition an alert from ACTIVE → ACKNOWLEDGED."""
    alert = await get_alert(session, alert_id)
    _validate_transition(alert, AlertStatus.ACKNOWLEDGED)

    alert.status = AlertStatus.ACKNOWLEDGED
    alert.acknowledged_by = acknowledged_by
    alert.acknowledged_at = datetime.now(UTC)

    # Audit trail
    _log = AuditLog(
        action_type=AuditActionType.ALERT_ACKNOWLEDGED,
        actor_id=acknowledged_by,
        actor_type=AuditActorType.ADMIN,
        resource_type="alert",
        resource_id=alert.id,
        details={
            "previous_status": AlertStatus.ACTIVE.value,
            "new_status": AlertStatus.ACKNOWLEDGED.value,
            "note": note,
        },
    )
    session.add(_log)

    await session.commit()
    await session.refresh(alert)
    return alert


async def resolve_alert(
    session: AsyncSession,
    alert_id: uuid.UUID,
    *,
    resolved_by: str,
    note: str | None = None,
) -> Alert:
    """Transition an alert from ACKNOWLEDGED → RESOLVED."""
    alert = await get_alert(session, alert_id)
    _validate_transition(alert, AlertStatus.RESOLVED)

    previous = alert.status.value
    alert.status = AlertStatus.RESOLVED
    alert.resolved_at = datetime.now(UTC)

    _log = AuditLog(
        action_type=AuditActionType.ALERT_ACKNOWLEDGED,
        actor_id=resolved_by,
        actor_type=AuditActorType.ADMIN,
        resource_type="alert",
        resource_id=alert.id,
        details={
            "previous_status": previous,
            "new_status": AlertStatus.RESOLVED.value,
            "note": note,
        },
    )
    session.add(_log)

    await session.commit()
    await session.refresh(alert)
    return alert


async def dismiss_alert(
    session: AsyncSession,
    alert_id: uuid.UUID,
    *,
    dismissed_by: str,
    reason: str,
) -> Alert:
    """Dismiss an alert (ACTIVE or ACKNOWLEDGED → DISMISSED).

    Requires a mandatory reason for audit compliance.
    """
    if not reason or not reason.strip():
        msg = "A reason is required when dismissing an alert"
        raise ValueError(msg)

    alert = await get_alert(session, alert_id)
    _validate_transition(alert, AlertStatus.DISMISSED)

    previous = alert.status.value
    alert.status = AlertStatus.DISMISSED
    alert.resolved_at = datetime.now(UTC)

    _log = AuditLog(
        action_type=AuditActionType.ALERT_ACKNOWLEDGED,
        actor_id=dismissed_by,
        actor_type=AuditActorType.ADMIN,
        resource_type="alert",
        resource_id=alert.id,
        details={
            "previous_status": previous,
            "new_status": AlertStatus.DISMISSED.value,
            "reason": reason,
        },
    )
    session.add(_log)

    await session.commit()
    await session.refresh(alert)
    return alert


async def update_alert_status(
    session: AsyncSession,
    alert_id: uuid.UUID,
    new_status: AlertStatus,
    *,
    actor: str = "system",
    note: str | None = None,
) -> Alert:
    """Unified alert status update — dispatches to the right lifecycle method."""
    if new_status == AlertStatus.ACKNOWLEDGED:
        return await acknowledge_alert(
            session, alert_id, acknowledged_by=actor, note=note
        )
    if new_status == AlertStatus.RESOLVED:
        return await resolve_alert(
            session, alert_id, resolved_by=actor, note=note
        )
    if new_status == AlertStatus.DISMISSED:
        if not note:
            msg = "A reason (note) is required when dismissing an alert"
            raise ValueError(msg)
        return await dismiss_alert(
            session, alert_id, dismissed_by=actor, reason=note
        )
    msg = f"Cannot transition to {new_status.value}"
    raise InvalidAlertTransitionError(msg)


def _validate_transition(alert: Alert, target: AlertStatus) -> None:
    """Validate that the state transition is allowed."""
    allowed = _VALID_TRANSITIONS.get(alert.status, set())
    if target not in allowed:
        msg = (
            f"Cannot transition alert from {alert.status.value} "
            f"to {target.value}. Allowed: "
            f"{', '.join(s.value for s in allowed) or 'none'}"
        )
        raise InvalidAlertTransitionError(msg)


# ---------------------------------------------------------------------------
# Compliance gate for schedule publishing (T050 helper)
# ---------------------------------------------------------------------------


async def get_active_violations_for_schedule(
    session: AsyncSession,
    schedule_id: uuid.UUID,
) -> list[Alert]:
    """Return all ACTIVE compliance-violation alerts for a schedule."""
    stmt = select(Alert).where(
        Alert.schedule_id == schedule_id,
        Alert.status == AlertStatus.ACTIVE,
        Alert.alert_type == AlertType.COMPLIANCE_VIOLATION,
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


# ===========================================================================
# Compliance-rule CRUD  (T052)
# ===========================================================================


async def list_compliance_rules(
    session: AsyncSession,
    hospital_id: uuid.UUID,
) -> list[ComplianceRule]:
    """Return all compliance rules for a hospital."""
    stmt = (
        select(ComplianceRule)
        .where(ComplianceRule.hospital_id == hospital_id)
        .order_by(ComplianceRule.created_at)
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def create_compliance_rule(
    session: AsyncSession,
    hospital_id: uuid.UUID,
    *,
    rule_type: RuleType,
    threshold_value: float,
    threshold_unit: ThresholdUnit,
    severity: Severity,
    description: str,
    department_id: uuid.UUID | None = None,
    period_days: int | None = None,
    is_active: bool = True,
) -> ComplianceRule:
    """Create a new compliance rule for a hospital."""
    rule = ComplianceRule(
        hospital_id=hospital_id,
        department_id=department_id,
        rule_type=rule_type,
        threshold_value=threshold_value,
        threshold_unit=threshold_unit,
        severity=severity,
        description=description,
        period_days=period_days,
        is_active=is_active,
    )
    session.add(rule)
    await session.commit()
    await session.refresh(rule)
    return rule


async def update_compliance_rule(
    session: AsyncSession,
    rule_id: uuid.UUID,
    *,
    threshold_value: float | None = None,
    threshold_unit: ThresholdUnit | None = None,
    severity: Severity | None = None,
    description: str | None = None,
    department_id: uuid.UUID | None = ...,  # type: ignore[assignment]
    period_days: int | None = ...,  # type: ignore[assignment]
    is_active: bool | None = None,
) -> ComplianceRule:
    """Update an existing compliance rule."""
    rule = await session.get(ComplianceRule, rule_id)
    if not rule:
        msg = f"ComplianceRule {rule_id} not found"
        raise ValueError(msg)

    if threshold_value is not None:
        rule.threshold_value = threshold_value
    if threshold_unit is not None:
        rule.threshold_unit = threshold_unit
    if severity is not None:
        rule.severity = severity
    if description is not None:
        rule.description = description
    if department_id is not ...:
        rule.department_id = department_id
    if period_days is not ...:
        rule.period_days = period_days
    if is_active is not None:
        rule.is_active = is_active

    await session.commit()
    await session.refresh(rule)
    return rule


# ===========================================================================
# Emergency override management  (T053a)
# ===========================================================================

# Soft constraints that are RELAXED during an emergency override
RELAXED_CONSTRAINTS = [
    "MAX_WEEKLY_HOURS",
    "FAIRNESS_WEIGHT",
    "PREFERENCE_WEIGHT",
]

# Hard constraints that are NEVER relaxed
PRESERVED_CONSTRAINTS = [
    "MAX_CONSECUTIVE_HOURS (24h)",
    "MIN_REST_BETWEEN_SHIFTS (8h)",
]


async def activate_emergency_override(
    session: AsyncSession,
    hospital_id: uuid.UUID,
    *,
    reason: str,
    estimated_duration_hours: int,
    activated_by: str,
) -> dict:
    """Activate emergency override mode for a hospital.

    Relaxes soft constraints while keeping core safety thresholds
    (MAX_CONSECUTIVE_HOURS ≤ 24 h, MIN_REST_BETWEEN_SHIFTS ≥ 8 h).
    """
    from src.models.emergency_override import EmergencyOverride

    # Check for existing active override
    stmt = select(EmergencyOverride).where(
        EmergencyOverride.hospital_id == hospital_id,
        EmergencyOverride.is_active.is_(True),
    )
    existing = (await session.execute(stmt)).scalars().first()
    if existing:
        msg = "An emergency override is already active for this hospital"
        raise ValueError(msg)

    now = datetime.now(UTC)
    estimated_end = now + timedelta(hours=estimated_duration_hours)

    override = EmergencyOverride(
        hospital_id=hospital_id,
        is_active=True,
        activated_at=now,
        estimated_end=estimated_end,
        reason=reason,
        activated_by=activated_by,
    )
    session.add(override)

    # Audit log
    _log = AuditLog(
        action_type=AuditActionType.CONFIG_CHANGED,
        actor_id=activated_by,
        actor_type=AuditActorType.ADMIN,
        resource_type="emergency_override",
        resource_id=override.id,
        details={
            "action": "EMERGENCY_OVERRIDE_ACTIVATED",
            "hospital_id": str(hospital_id),
            "reason": reason,
            "estimated_duration_hours": estimated_duration_hours,
            "estimated_end": estimated_end.isoformat(),
        },
    )
    session.add(_log)

    await session.commit()
    await session.refresh(override)

    return {
        "hospital_id": str(hospital_id),
        "is_active": True,
        "activated_at": override.activated_at.isoformat(),
        "estimated_end": override.estimated_end.isoformat(),
        "reason": override.reason,
        "relaxed_constraints": RELAXED_CONSTRAINTS,
        "preserved_constraints": PRESERVED_CONSTRAINTS,
        "activated_by": override.activated_by,
    }


async def deactivate_emergency_override(
    session: AsyncSession,
    hospital_id: uuid.UUID,
    *,
    deactivated_by: str,
) -> dict:
    """Deactivate emergency override mode for a hospital."""
    from src.models.emergency_override import EmergencyOverride

    stmt = select(EmergencyOverride).where(
        EmergencyOverride.hospital_id == hospital_id,
        EmergencyOverride.is_active.is_(True),
    )
    override = (await session.execute(stmt)).scalars().first()
    if not override:
        msg = "No active emergency override for this hospital"
        raise ValueError(msg)

    now = datetime.now(UTC)
    duration_hours = round(
        (now - override.activated_at).total_seconds() / 3600, 1
    )

    override.is_active = False
    override.deactivated_at = now

    # Audit log
    _log = AuditLog(
        action_type=AuditActionType.CONFIG_CHANGED,
        actor_id=deactivated_by,
        actor_type=AuditActorType.ADMIN,
        resource_type="emergency_override",
        resource_id=override.id,
        details={
            "action": "EMERGENCY_OVERRIDE_DEACTIVATED",
            "hospital_id": str(hospital_id),
            "duration_hours": duration_hours,
        },
    )
    session.add(_log)

    await session.commit()

    return {
        "hospital_id": str(hospital_id),
        "is_active": False,
        "deactivated_at": now.isoformat(),
        "duration_hours": duration_hours,
        "message": (
            "Emergency override deactivated. "
            "Normal constraint enforcement resumed."
        ),
    }


async def get_emergency_override_status(
    session: AsyncSession,
    hospital_id: uuid.UUID,
) -> dict:
    """Get current emergency override status for a hospital."""
    from src.models.emergency_override import EmergencyOverride

    stmt = select(EmergencyOverride).where(
        EmergencyOverride.hospital_id == hospital_id,
        EmergencyOverride.is_active.is_(True),
    )
    override = (await session.execute(stmt)).scalars().first()

    if not override:
        return {
            "is_active": False,
            "activated_at": None,
            "estimated_end": None,
            "elapsed_hours": None,
            "reason": None,
        }

    now = datetime.now(UTC)
    elapsed_hours = round(
        (now - override.activated_at).total_seconds() / 3600, 1
    )

    return {
        "is_active": True,
        "activated_at": override.activated_at.isoformat(),
        "estimated_end": override.estimated_end.isoformat(),
        "elapsed_hours": elapsed_hours,
        "reason": override.reason,
    }
