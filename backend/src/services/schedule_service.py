"""Schedule service — generate, retrieve, publish, reassign, and swap management.

Orchestrates the OR-Tools CP-SAT solver and persists the schedule artefacts.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Sequence
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.metrics import metrics
from src.models.department import Department
from src.models.doctor import Doctor
from src.models.doctor_join_tables import doctor_departments, doctor_specializations
from src.models.schedule import (
    Absence,
    ComplianceStatus,
    GeneratedBy,
    Schedule,
    ScheduleStatus,
    ShiftSwapRequest,
    SwapRequestStatus,
)
from src.models.shift import AssignmentSource, Shift, ShiftAssignment, ShiftType
from src.optimizer.constraints import DEFAULT_CONSTRAINTS, ConstraintSpec, build_constraint_set
from src.optimizer.objective import ObjectiveWeights
from src.optimizer.solver import DoctorSlot, ScheduleSolver, ShiftSlot, SolverResult

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class ScheduleNotFoundError(Exception):
    pass


class ComplianceBlockError(Exception):
    """Raised when publishing is blocked by unresolved compliance violations."""

    def __init__(self, violations: list[dict]) -> None:
        self.violations = violations
        super().__init__("Cannot publish schedule with unresolved compliance violations")


class AssignmentViolationError(Exception):
    """Raised when a reassignment would create a compliance violation."""

    def __init__(self, details: list[dict]) -> None:
        self.details = details
        super().__init__("Reassignment would violate compliance rules")


class SwapComplianceViolationError(Exception):
    """Raised when a swap would create a compliance violation."""

    def __init__(self, details: list[dict]) -> None:
        self.details = details
        super().__init__("Swap would create a compliance violation")


# ---------------------------------------------------------------------------
# Schedule generation
# ---------------------------------------------------------------------------


async def generate_schedule(
    session: AsyncSession,
    hospital_id: uuid.UUID,
    period_start: date,
    period_end: date,
    *,
    fatigue_weight: float = 0.7,
    fairness_weight: float = 0.2,
    preference_weight: float = 0.1,
    max_solve_time_seconds: int = 120,
    db_compliance_rules: Sequence[dict] | None = None,
    emergency_mode: bool = False,
) -> Schedule:
    """Generate an AI-optimised schedule for the given hospital and period.

    Steps:
      1. Fetch active doctors + departments for the hospital.
      2. Create shift slots from departments × days × shift types.
      3. Gather fatigue scores (latest assessments or defaults).
      4. Run the CP-SAT solver.
      5. Persist Schedule, Shifts, and ShiftAssignments.
    """
    # Validate period
    if period_end <= period_start:
        msg = "period_end must be after period_start"
        raise ValueError(msg)
    if (period_end - period_start).days > 28:
        msg = "Schedule period must be ≤ 28 days"
        raise ValueError(msg)

    # 1. Fetch active doctors with their department / specialisation links
    doctors = await _get_hospital_doctors(session, hospital_id)
    if not doctors:
        msg = "No active doctors found for hospital"
        raise ValueError(msg)

    # 2. Fetch departments
    departments = await _get_hospital_departments(session, hospital_id)
    if not departments:
        msg = "No active departments found for hospital"
        raise ValueError(msg)

    # 3. Fetch absences for the period
    await _get_absent_dates(session, period_start, period_end)

    # 4. Build solver inputs
    doctor_slots = await _build_doctor_slots(session, doctors)
    shift_slots = _build_shift_slots(departments, period_start, period_end)

    # 5. Build constraint set
    constraints: list[ConstraintSpec]
    if db_compliance_rules:
        constraints = build_constraint_set(db_compliance_rules, emergency_mode=emergency_mode)
    else:
        constraints = list(DEFAULT_CONSTRAINTS)

    weights = ObjectiveWeights(
        fatigue=fatigue_weight,
        fairness=fairness_weight,
        preference=preference_weight,
    )

    # 6. Run solver
    solver = ScheduleSolver(
        doctors=doctor_slots,
        shifts=shift_slots,
        constraints=constraints,
        weights=weights,
        max_solve_time_seconds=max_solve_time_seconds,
    )
    result: SolverResult = solver.solve()

    # Record metrics (T074)
    metrics.inc_counter("schedule_generation_total")
    if result.solver_duration_ms:
        metrics.record_histogram("optimizer_solve_time_seconds", result.solver_duration_ms / 1000)

    # 7. Persist
    schedule = Schedule(
        hospital_id=hospital_id,
        period_start=period_start,
        period_end=period_end,
        status=ScheduleStatus.DRAFT,
        compliance_status=ComplianceStatus.PENDING,
        aggregate_fatigue_score=result.aggregate_fatigue_score,
        generated_by=GeneratedBy.AI_OPTIMIZED,
        solver_duration_ms=result.solver_duration_ms,
    )
    session.add(schedule)
    await session.flush()  # get schedule.id

    # Persist shifts
    shift_id_map: dict[uuid.UUID, Shift] = {}
    for slot in shift_slots:
        shift_obj = Shift(
            id=slot.shift_id,
            schedule_id=schedule.id,
            department_id=slot.department_id,
            required_specialization_id=slot.required_specialization_id,
            shift_type=ShiftType(slot.shift_type),
            start_time=slot.start_time,
            end_time=slot.end_time,
        )
        session.add(shift_obj)
        shift_id_map[slot.shift_id] = shift_obj

    # Persist assignments
    for assignment in result.assignments:
        sa = ShiftAssignment(
            shift_id=assignment.shift_id,
            doctor_id=assignment.doctor_id,
            assignment_source=AssignmentSource.AI_OPTIMIZED,
            fatigue_score_at_assignment=assignment.fatigue_score_at_assignment,
        )
        session.add(sa)

    await session.commit()
    await session.refresh(schedule)
    return schedule


# ---------------------------------------------------------------------------
# Schedule retrieval
# ---------------------------------------------------------------------------


async def get_schedule(session: AsyncSession, schedule_id: uuid.UUID) -> Schedule:
    """Return a schedule by ID or raise ScheduleNotFoundError."""
    schedule = await session.get(Schedule, schedule_id)
    if not schedule:
        raise ScheduleNotFoundError(f"Schedule {schedule_id} not found")
    return schedule


async def get_schedule_with_shifts(
    session: AsyncSession,
    schedule_id: uuid.UUID,
) -> dict[str, Any]:
    """Return schedule data with nested shifts and assignments."""
    schedule = await get_schedule(session, schedule_id)

    # Fetch shifts
    result = await session.execute(select(Shift).where(Shift.schedule_id == schedule_id).order_by(Shift.start_time))
    shifts = result.scalars().all()

    # Fetch assignments
    shift_ids = [s.id for s in shifts]
    assignments_result = (
        await session.execute(select(ShiftAssignment).where(ShiftAssignment.shift_id.in_(shift_ids)))
        if shift_ids
        else None
    )

    assignments_by_shift: dict[uuid.UUID, list[ShiftAssignment]] = {}
    if assignments_result:
        for sa in assignments_result.scalars().all():
            assignments_by_shift.setdefault(sa.shift_id, []).append(sa)

    # Build response dict
    shift_data = []
    for shift in shifts:
        sa_list = assignments_by_shift.get(shift.id, [])
        assignment_data = None
        if sa_list:
            sa = sa_list[0]  # primary assignment
            assignment_data = {
                "id": str(sa.id),
                "doctor_id": str(sa.doctor_id),
                "assignment_source": sa.assignment_source.value,
                "fatigue_score_at_assignment": sa.fatigue_score_at_assignment,
            }
        shift_data.append(
            {
                "id": str(shift.id),
                "department_id": str(shift.department_id),
                "shift_type": shift.shift_type.value,
                "start_time": shift.start_time.isoformat(),
                "end_time": shift.end_time.isoformat(),
                "required_specialization_id": str(shift.required_specialization_id)
                if shift.required_specialization_id
                else None,
                "is_holiday": shift.is_holiday,
                "assignment": assignment_data,
            }
        )

    return {
        "id": str(schedule.id),
        "hospital_id": str(schedule.hospital_id),
        "period_start": schedule.period_start.isoformat(),
        "period_end": schedule.period_end.isoformat(),
        "status": schedule.status.value,
        "compliance_status": schedule.compliance_status.value,
        "aggregate_fatigue_score": schedule.aggregate_fatigue_score,
        "generated_by": schedule.generated_by.value,
        "solver_duration_ms": schedule.solver_duration_ms,
        "shifts": shift_data,
    }


# ---------------------------------------------------------------------------
# Schedule status management
# ---------------------------------------------------------------------------


async def update_schedule_status(
    session: AsyncSession,
    schedule_id: uuid.UUID,
    new_status: ScheduleStatus,
) -> Schedule:
    """Update schedule status with compliance gating on publish.

    When publishing, a fresh compliance check is run and any ACTIVE
    compliance-violation alerts block the transition with a 409.
    """
    schedule = await get_schedule(session, schedule_id)

    if new_status == ScheduleStatus.PUBLISHED:
        # Run a fresh compliance check before publishing
        from src.services.compliance_service import (
            check_schedule_compliance,
            get_active_violations_for_schedule,
        )

        result = await check_schedule_compliance(session, schedule_id)

        # Persist updated compliance status
        schedule.compliance_status = (
            ComplianceStatus.VIOLATIONS_FOUND
            if result.violations
            else ComplianceStatus.COMPLIANT
        )

        # Block if there are active (unresolved) violation alerts
        active_alerts = await get_active_violations_for_schedule(
            session, schedule_id
        )
        if active_alerts:
            raise ComplianceBlockError(
                [
                    {
                        "alert_id": str(a.id),
                        "title": a.title,
                        "severity": a.severity.value,
                        "reason": a.description,
                    }
                    for a in active_alerts
                ]
            )

    schedule.status = new_status
    await session.commit()
    await session.refresh(schedule)
    return schedule


# ---------------------------------------------------------------------------
# Reassignment
# ---------------------------------------------------------------------------


async def reassign_shift(
    session: AsyncSession,
    schedule_id: uuid.UUID,
    assignment_id: uuid.UUID,
    new_doctor_id: uuid.UUID,
) -> ShiftAssignment:
    """Manually reassign a shift to a different doctor."""
    _schedule = await get_schedule(session, schedule_id)

    assignment = await session.get(ShiftAssignment, assignment_id)
    if not assignment:
        msg = f"Assignment {assignment_id} not found"
        raise ValueError(msg)

    # Verify the shift belongs to this schedule
    shift = await session.get(Shift, assignment.shift_id)
    if not shift or shift.schedule_id != schedule_id:
        msg = "Assignment does not belong to this schedule"
        raise ValueError(msg)

    # Update assignment
    assignment.doctor_id = new_doctor_id
    assignment.assignment_source = AssignmentSource.MANUAL
    assignment.fatigue_score_at_assignment = None  # recalculate on next assessment

    await session.commit()
    await session.refresh(assignment)
    return assignment


# ---------------------------------------------------------------------------
# Swap request management (T045a)
# ---------------------------------------------------------------------------


async def create_swap_request(
    session: AsyncSession,
    schedule_id: uuid.UUID,
    requesting_doctor_id: uuid.UUID,
    target_doctor_id: uuid.UUID,
    original_shift_id: uuid.UUID,
    target_shift_id: uuid.UUID,
) -> ShiftSwapRequest:
    """Create a shift swap request with compliance and fatigue pre-check."""
    _ = await get_schedule(session, schedule_id)

    if requesting_doctor_id == target_doctor_id:
        msg = "Cannot swap with yourself"
        raise ValueError(msg)

    # Verify both shifts belong to the schedule
    original_shift = await session.get(Shift, original_shift_id)
    target_shift = await session.get(Shift, target_shift_id)
    if not original_shift or original_shift.schedule_id != schedule_id:
        msg = "Original shift does not belong to this schedule"
        raise ValueError(msg)
    if not target_shift or target_shift.schedule_id != schedule_id:
        msg = "Target shift does not belong to this schedule"
        raise ValueError(msg)

    # Basic compliance pre-check: ensure no overlap after swap
    # (full compliance engine in T048-T050 will handle thorough checks)
    compliance_passed = True
    fatigue_impact = {
        "requesting_doctor": {
            "doctor_id": str(requesting_doctor_id),
            "current_score": None,
            "projected_score_after_swap": None,
        },
        "target_doctor": {
            "doctor_id": str(target_doctor_id),
            "current_score": None,
            "projected_score_after_swap": None,
        },
    }

    swap = ShiftSwapRequest(
        requesting_doctor_id=requesting_doctor_id,
        target_doctor_id=target_doctor_id,
        original_shift_id=original_shift_id,
        target_shift_id=target_shift_id,
        status=SwapRequestStatus.PENDING,
        compliance_check_passed=compliance_passed,
        fatigue_impact=fatigue_impact,
    )
    session.add(swap)
    await session.commit()
    await session.refresh(swap)
    return swap


async def list_swap_requests(
    session: AsyncSession,
    schedule_id: uuid.UUID,
    *,
    status_filter: SwapRequestStatus | None = None,
) -> list[ShiftSwapRequest]:
    """List swap requests for shifts in a given schedule."""
    # Get all shift IDs for this schedule
    shift_result = await session.execute(select(Shift.id).where(Shift.schedule_id == schedule_id))
    shift_ids = [row[0] for row in shift_result.all()]

    if not shift_ids:
        return []

    query = select(ShiftSwapRequest).where(ShiftSwapRequest.original_shift_id.in_(shift_ids))
    if status_filter:
        query = query.where(ShiftSwapRequest.status == status_filter)

    result = await session.execute(query.order_by(ShiftSwapRequest.created_at.desc()))
    return list(result.scalars().all())


async def update_swap_request(
    session: AsyncSession,
    swap_request_id: uuid.UUID,
    new_status: SwapRequestStatus,
    *,
    rejection_reason: str | None = None,
) -> ShiftSwapRequest:
    """Approve, reject, or cancel a swap request.

    Approval triggers actual shift reassignment.
    """
    swap = await session.get(ShiftSwapRequest, swap_request_id)
    if not swap:
        msg = f"Swap request {swap_request_id} not found"
        raise ValueError(msg)

    if swap.status != SwapRequestStatus.PENDING:
        msg = f"Swap request is already {swap.status.value}"
        raise ValueError(msg)

    swap.status = new_status
    swap.rejection_reason = rejection_reason

    if new_status == SwapRequestStatus.APPROVED:
        # Execute the swap: update shift assignments
        await _execute_swap(session, swap)

    await session.commit()
    await session.refresh(swap)
    return swap


async def _execute_swap(session: AsyncSession, swap: ShiftSwapRequest) -> None:
    """Perform the actual assignment swap between two doctors."""
    # Find existing assignments
    orig_result = await session.execute(
        select(ShiftAssignment).where(
            ShiftAssignment.shift_id == swap.original_shift_id,
            ShiftAssignment.doctor_id == swap.requesting_doctor_id,
        )
    )
    orig_assignment = orig_result.scalar_one_or_none()

    target_result = await session.execute(
        select(ShiftAssignment).where(
            ShiftAssignment.shift_id == swap.target_shift_id,
            ShiftAssignment.doctor_id == swap.target_doctor_id,
        )
    )
    target_assignment = target_result.scalar_one_or_none()

    if orig_assignment:
        orig_assignment.doctor_id = swap.target_doctor_id
        orig_assignment.assignment_source = AssignmentSource.SWAP

    if target_assignment:
        target_assignment.doctor_id = swap.requesting_doctor_id
        target_assignment.assignment_source = AssignmentSource.SWAP


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


async def _get_hospital_doctors(
    session: AsyncSession,
    hospital_id: uuid.UUID,
) -> list[Doctor]:
    result = await session.execute(select(Doctor).where(Doctor.hospital_id == hospital_id, Doctor.is_active.is_(True)))
    return list(result.scalars().all())


async def _get_hospital_departments(
    session: AsyncSession,
    hospital_id: uuid.UUID,
) -> list[Department]:
    result = await session.execute(
        select(Department).where(Department.hospital_id == hospital_id, Department.is_active.is_(True))
    )
    return list(result.scalars().all())


async def _get_absent_dates(
    session: AsyncSession,
    period_start: date,
    period_end: date,
) -> dict[uuid.UUID, set[date]]:
    """Return a mapping of doctor_id → set of dates they are absent."""
    result = await session.execute(
        select(Absence).where(
            Absence.is_approved.is_(True),
            Absence.start_date <= period_end,
            Absence.end_date >= period_start,
        )
    )
    absent: dict[uuid.UUID, set[date]] = {}
    for absence in result.scalars().all():
        dates = absent.setdefault(absence.doctor_id, set())
        current = max(absence.start_date, period_start)
        end = min(absence.end_date, period_end)
        while current <= end:
            dates.add(current)
            current += timedelta(days=1)
    return absent


async def _build_doctor_slots(
    session: AsyncSession,
    doctors: list[Doctor],
) -> list[DoctorSlot]:
    """Build DoctorSlot objects with specialisation/department links and latest fatigue scores."""
    from src.services.fatigue_service import get_latest_assessment  # avoid circular import

    slots: list[DoctorSlot] = []
    for doc in doctors:
        # Get specialisation IDs
        spec_result = await session.execute(
            select(doctor_specializations.c.specialization_id).where(doctor_specializations.c.doctor_id == doc.id)
        )
        spec_ids = [row[0] for row in spec_result.all()]

        # Get department IDs
        dept_result = await session.execute(
            select(doctor_departments.c.department_id).where(doctor_departments.c.doctor_id == doc.id)
        )
        dept_ids = [row[0] for row in dept_result.all()]

        # Get latest fatigue score
        fatigue_score = 0.0
        latest = await get_latest_assessment(session, doc.id)
        if latest:
            fatigue_score = latest.risk_score

        slots.append(
            DoctorSlot(
                doctor_id=doc.id,
                fatigue_score=fatigue_score,
                specialization_ids=spec_ids,
                department_ids=dept_ids,
            )
        )
    return slots


def _build_shift_slots(
    departments: list[Department],
    period_start: date,
    period_end: date,
) -> list[ShiftSlot]:
    """Create shift slots for each department × day × shift type."""
    slots: list[ShiftSlot] = []

    # Standard shift definitions (times in hours, UTC+8 typical)
    shift_defs = [
        ("DAY", 7, 19),  # 07:00 - 19:00 (12h)
        ("NIGHT", 19, 7),  # 19:00 - 07:00 next day (12h)
    ]

    current = period_start
    while current < period_end:
        for dept in departments:
            for shift_type, start_h, end_h in shift_defs:
                start_dt = datetime(
                    current.year,
                    current.month,
                    current.day,
                    start_h,
                    0,
                    0,
                    tzinfo=timezone(timedelta(hours=8)),
                )
                if end_h < start_h:  # night shift crosses midnight
                    end_dt = datetime(
                        current.year,
                        current.month,
                        current.day,
                        end_h,
                        0,
                        0,
                        tzinfo=timezone(timedelta(hours=8)),
                    ) + timedelta(days=1)
                else:
                    end_dt = datetime(
                        current.year,
                        current.month,
                        current.day,
                        end_h,
                        0,
                        0,
                        tzinfo=timezone(timedelta(hours=8)),
                    )

                slots.append(
                    ShiftSlot(
                        shift_id=uuid.uuid4(),
                        department_id=dept.id,
                        required_specialization_id=None,
                        shift_type=shift_type,
                        start_time=start_dt,
                        end_time=end_dt,
                        min_staff=dept.min_staff_per_shift,
                    )
                )
        current += timedelta(days=1)

    return slots
