"""Dashboard API endpoints (T054 + T055 + T056).

Endpoints:
  GET /hospitals/{hospital_id}/dashboard/overview
  GET /hospitals/{hospital_id}/dashboard/heatmap
  GET /doctors/{doctor_id}/dashboard/detail
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import get_session, require_role
from src.cache import cache_get, cache_set
from src.models.alert import Alert, AlertStatus, AlertType
from src.models.department import Department
from src.models.doctor import Doctor
from src.models.doctor_join_tables import doctor_departments, doctor_specializations
from src.models.fatigue import FatigueAssessment, RiskLevel
from src.models.schedule import Absence, Schedule, ScheduleStatus, ShiftSwapRequest, SwapRequestStatus
from src.models.shift import Shift, ShiftAssignment
from src.models.specialization import Specialization

router = APIRouter(prefix="/api/v1", tags=["dashboard"])


# ===========================================================================
# Schemas
# ===========================================================================


class FatigueSummary(BaseModel):
    high_risk_count: int = 0
    moderate_risk_count: int = 0
    low_risk_count: int = 0
    mean_score: float | None = None


class ComplianceSummary(BaseModel):
    active_violations: int = 0
    violations_last_7_days: int = 0
    compliance_rate_percent: float | None = None


class StaffingSummary(BaseModel):
    understaffed_shifts_next_7_days: int = 0
    open_swap_requests: int = 0
    pending_absences: int = 0


class ActiveScheduleInfo(BaseModel):
    id: str | None = None
    period: str | None = None
    status: str | None = None


class OverviewData(BaseModel):
    fatigue_summary: FatigueSummary
    compliance_summary: ComplianceSummary
    staffing_summary: StaffingSummary
    active_schedule: ActiveScheduleInfo


class OverviewResponse(BaseModel):
    data: OverviewData


class HeatmapCell(BaseModel):
    date: str
    score: float | None = None
    level: str | None = None
    on_shift: bool = False


class HeatmapRow(BaseModel):
    doctor_id: str
    doctor_name: str
    department: str
    cells: list[HeatmapCell]


class HeatmapLegendEntry(BaseModel):
    range: str
    color: str


class HeatmapData(BaseModel):
    rows: list[HeatmapRow]
    legend: dict[str, HeatmapLegendEntry]


class HeatmapResponse(BaseModel):
    data: HeatmapData


class DoctorInfo(BaseModel):
    id: str
    name: str
    specializations: list[str]
    departments: list[str]
    employment_type: str
    seniority_level: str


class CurrentFatigue(BaseModel):
    risk_score: float | None = None
    risk_level: str | None = None
    contributing_factors: list[dict] = Field(default_factory=list)


class FatigueTrendPoint(BaseModel):
    date: str
    score: float


class UpcomingShiftDetail(BaseModel):
    shift_id: str
    date: str
    shift_type: str
    department: str
    projected_fatigue_after: float | None = None


class DoctorComplianceStatus(BaseModel):
    active_violations: int = 0
    hours_this_week: float = 0
    max_hours_this_week: float = 80
    consecutive_days: int = 0
    max_consecutive_days: int = 6


class DoctorDetailData(BaseModel):
    doctor: DoctorInfo
    current_fatigue: CurrentFatigue
    fatigue_trend: list[FatigueTrendPoint]
    upcoming_shifts: list[UpcomingShiftDetail]
    compliance_status: DoctorComplianceStatus


class DoctorDetailResponse(BaseModel):
    data: DoctorDetailData


# ===========================================================================
# T054 — GET /hospitals/{hospital_id}/dashboard/overview
# ===========================================================================


@router.get(
    "/hospitals/{hospital_id}/dashboard/overview",
    response_model=OverviewResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_role("ADMIN", "IT_STAFF"))],
)
async def dashboard_overview(
    hospital_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
):
    """Main dashboard data aggregation with Redis caching (T073)."""
    cache_key = f"dashboard:overview:{hospital_id}"
    cached = await cache_get(cache_key)
    if cached:
        return OverviewResponse(**cached)

    now = datetime.now(UTC)

    # ── Fatigue summary ──
    # Get latest fatigue assessment per doctor in this hospital
    doctor_ids_stmt = select(Doctor.id).where(
        Doctor.hospital_id == hospital_id,
        Doctor.is_active.is_(True),
    )

    # Subquery: latest assessment per doctor
    latest_ts = (
        select(
            FatigueAssessment.doctor_id,
            func.max(FatigueAssessment.assessment_timestamp).label("max_ts"),
        )
        .where(FatigueAssessment.doctor_id.in_(doctor_ids_stmt))
        .group_by(FatigueAssessment.doctor_id)
        .subquery()
    )

    latest_assessments_stmt = (
        select(FatigueAssessment)
        .join(
            latest_ts,
            (FatigueAssessment.doctor_id == latest_ts.c.doctor_id)
            & (FatigueAssessment.assessment_timestamp == latest_ts.c.max_ts),
        )
    )
    result = await session.execute(latest_assessments_stmt)
    assessments = list(result.scalars().all())

    high_count = sum(1 for a in assessments if a.risk_level == RiskLevel.HIGH)
    moderate_count = sum(1 for a in assessments if a.risk_level == RiskLevel.MODERATE)
    low_count = sum(1 for a in assessments if a.risk_level == RiskLevel.LOW)
    mean_score = (
        round(sum(a.risk_score for a in assessments) / len(assessments), 1)
        if assessments
        else None
    )

    fatigue_summary = FatigueSummary(
        high_risk_count=high_count,
        moderate_risk_count=moderate_count,
        low_risk_count=low_count,
        mean_score=mean_score,
    )

    # ── Compliance summary ──
    active_violations_stmt = select(func.count()).select_from(Alert).where(
        Alert.hospital_id == hospital_id,
        Alert.status == AlertStatus.ACTIVE,
        Alert.alert_type == AlertType.COMPLIANCE_VIOLATION,
    )
    active_violations = (await session.execute(active_violations_stmt)).scalar() or 0

    seven_days_ago = now - timedelta(days=7)
    violations_7d_stmt = select(func.count()).select_from(Alert).where(
        Alert.hospital_id == hospital_id,
        Alert.alert_type == AlertType.COMPLIANCE_VIOLATION,
        Alert.created_at >= seven_days_ago,
    )
    violations_7d = (await session.execute(violations_7d_stmt)).scalar() or 0

    # Total doctor count for compliance rate
    total_doctors_stmt = select(func.count()).select_from(Doctor).where(
        Doctor.hospital_id == hospital_id,
        Doctor.is_active.is_(True),
    )
    total_doctors = (await session.execute(total_doctors_stmt)).scalar() or 0

    # Doctors with active violations
    doctors_with_violations_stmt = (
        select(func.count(func.distinct(Alert.doctor_id)))
        .where(
            Alert.hospital_id == hospital_id,
            Alert.status == AlertStatus.ACTIVE,
            Alert.alert_type == AlertType.COMPLIANCE_VIOLATION,
            Alert.doctor_id.isnot(None),
        )
    )
    docs_violated = (await session.execute(doctors_with_violations_stmt)).scalar() or 0

    compliance_rate = (
        round((total_doctors - docs_violated) / total_doctors * 100, 1)
        if total_doctors > 0
        else None
    )

    compliance_summary = ComplianceSummary(
        active_violations=active_violations,
        violations_last_7_days=violations_7d,
        compliance_rate_percent=compliance_rate,
    )

    # ── Staffing summary ──
    # Understaffed shifts in next 7 days
    next_7_start = now
    next_7_end = now + timedelta(days=7)

    # Get shifts for this hospital's schedules in the next 7 days
    hospital_schedule_ids = select(Schedule.id).where(
        Schedule.hospital_id == hospital_id,
        Schedule.status.in_([ScheduleStatus.PUBLISHED, ScheduleStatus.ACTIVE]),
    )

    shifts_next_7_stmt = (
        select(Shift.id, Shift.department_id)
        .where(
            Shift.schedule_id.in_(hospital_schedule_ids),
            Shift.start_time >= next_7_start,
            Shift.start_time < next_7_end,
        )
    )
    shifts_result = await session.execute(shifts_next_7_stmt)
    shifts_data = shifts_result.all()

    # Count assignments per shift
    shift_ids = [s.id for s in shifts_data]
    assignment_counts: dict[uuid.UUID, int] = {}
    if shift_ids:
        ac_stmt = (
            select(ShiftAssignment.shift_id, func.count())
            .where(ShiftAssignment.shift_id.in_(shift_ids))
            .group_by(ShiftAssignment.shift_id)
        )
        ac_result = await session.execute(ac_stmt)
        assignment_counts = dict(ac_result.all())

    # Load department min_staff
    dept_ids = list({s.department_id for s in shifts_data})
    dept_min_staff: dict[uuid.UUID, int] = {}
    if dept_ids:
        dm_stmt = select(Department.id, Department.min_staff_per_shift).where(
            Department.id.in_(dept_ids)
        )
        dm_result = await session.execute(dm_stmt)
        dept_min_staff = dict(dm_result.all())

    understaffed = sum(
        1
        for s in shifts_data
        if assignment_counts.get(s.id, 0) < dept_min_staff.get(s.department_id, 1)
    )

    # Open swap requests
    open_swaps_stmt = select(func.count()).select_from(ShiftSwapRequest).where(
        ShiftSwapRequest.status == SwapRequestStatus.PENDING,
        ShiftSwapRequest.original_shift_id.in_(
            select(Shift.id).where(
                Shift.schedule_id.in_(hospital_schedule_ids)
            )
        ),
    )
    open_swaps = (await session.execute(open_swaps_stmt)).scalar() or 0

    # Pending absences
    pending_absences_stmt = select(func.count()).select_from(Absence).where(
        Absence.doctor_id.in_(doctor_ids_stmt),
        Absence.is_approved.is_(False),
        Absence.end_date >= now.date(),
    )
    pending_absences = (await session.execute(pending_absences_stmt)).scalar() or 0

    staffing_summary = StaffingSummary(
        understaffed_shifts_next_7_days=understaffed,
        open_swap_requests=open_swaps,
        pending_absences=pending_absences,
    )

    # ── Active schedule ──
    active_sched_stmt = (
        select(Schedule)
        .where(
            Schedule.hospital_id == hospital_id,
            Schedule.status.in_([ScheduleStatus.ACTIVE, ScheduleStatus.PUBLISHED]),
        )
        .order_by(Schedule.period_start.desc())
        .limit(1)
    )
    active_sched = (await session.execute(active_sched_stmt)).scalars().first()

    if active_sched:
        period_str = (
            f"{active_sched.period_start.strftime('%B %d')}"
            f" - {active_sched.period_end.strftime('%d, %Y')}"
        )
        active_info = ActiveScheduleInfo(
            id=str(active_sched.id),
            period=period_str,
            status=active_sched.status.value,
        )
    else:
        active_info = ActiveScheduleInfo()

    response = OverviewResponse(
        data=OverviewData(
            fatigue_summary=fatigue_summary,
            compliance_summary=compliance_summary,
            staffing_summary=staffing_summary,
            active_schedule=active_info,
        )
    )
    await cache_set(cache_key, response.model_dump(), ttl_seconds=30)
    return response


# ===========================================================================
# T055 — GET /hospitals/{hospital_id}/dashboard/heatmap
# ===========================================================================


@router.get(
    "/hospitals/{hospital_id}/dashboard/heatmap",
    response_model=HeatmapResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_role("ADMIN", "IT_STAFF"))],
)
async def dashboard_heatmap(
    hospital_id: uuid.UUID,
    period_start: date = Query(...),
    period_end: date = Query(...),
    department_id: uuid.UUID | None = Query(None),
    session: AsyncSession = Depends(get_session),
):
    """Fatigue heatmap data for visualization (doctor × date grid) with caching (T073)."""
    cache_key = f"dashboard:heatmap:{hospital_id}:{period_start}:{period_end}:{department_id}"
    cached = await cache_get(cache_key)
    if cached:
        return HeatmapResponse(**cached)

    if period_end < period_start:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="period_end must be >= period_start",
        )

    # Limit range to 60 days max
    if (period_end - period_start).days > 60:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Date range cannot exceed 60 days",
        )

    # Build date list
    dates = []
    d = period_start
    while d <= period_end:
        dates.append(d)
        d += timedelta(days=1)

    # ── Get doctors ──
    doctor_stmt = select(Doctor).where(
        Doctor.hospital_id == hospital_id,
        Doctor.is_active.is_(True),
    )
    if department_id:
        doctor_stmt = doctor_stmt.where(
            Doctor.id.in_(
                select(doctor_departments.c.doctor_id).where(
                    doctor_departments.c.department_id == department_id
                )
            )
        )
    doctor_stmt = doctor_stmt.order_by(Doctor.last_name, Doctor.first_name)
    doctors = list((await session.execute(doctor_stmt)).scalars().all())

    if not doctors:
        return HeatmapResponse(
            data=HeatmapData(rows=[], legend=_heatmap_legend())
        )

    doctor_ids = [doc.id for doc in doctors]

    # ── Get fatigue assessments in the date range ──
    # We want one assessment per (doctor, date) — the latest one for each day
    range_start = datetime(period_start.year, period_start.month, period_start.day, tzinfo=UTC)
    range_end = datetime(period_end.year, period_end.month, period_end.day, 23, 59, 59, tzinfo=UTC)

    fa_stmt = (
        select(FatigueAssessment)
        .where(
            FatigueAssessment.doctor_id.in_(doctor_ids),
            FatigueAssessment.assessment_timestamp >= range_start,
            FatigueAssessment.assessment_timestamp <= range_end,
        )
        .order_by(FatigueAssessment.assessment_timestamp.desc())
    )
    fa_result = await session.execute(fa_stmt)
    all_assessments = list(fa_result.scalars().all())

    # Build lookup: (doctor_id, date_str) → FatigueAssessment (latest per day)
    fa_lookup: dict[tuple[uuid.UUID, str], FatigueAssessment] = {}
    for fa in all_assessments:
        ts = fa.assessment_timestamp
        day_key = (fa.doctor_id, ts.strftime("%Y-%m-%d") if hasattr(ts, "strftime") else str(ts)[:10])
        if day_key not in fa_lookup:
            fa_lookup[day_key] = fa

    # ── Get shift assignments for these doctors in the date range ──
    hospital_schedules = select(Schedule.id).where(
        Schedule.hospital_id == hospital_id,
    )
    shift_ids_in_range = select(Shift.id).where(
        Shift.schedule_id.in_(hospital_schedules),
        Shift.start_time >= range_start,
        Shift.start_time <= range_end,
    )

    on_shift_stmt = (
        select(ShiftAssignment.doctor_id, Shift.start_time)
        .join(Shift, ShiftAssignment.shift_id == Shift.id)
        .where(
            ShiftAssignment.doctor_id.in_(doctor_ids),
            ShiftAssignment.shift_id.in_(shift_ids_in_range),
        )
    )
    on_shift_result = await session.execute(on_shift_stmt)
    on_shift_data = on_shift_result.all()

    # Build set: (doctor_id, date_str)
    on_shift_set: set[tuple[uuid.UUID, str]] = set()
    for row in on_shift_data:
        ts = row.start_time
        day_str = ts.strftime("%Y-%m-%d") if hasattr(ts, "strftime") else str(ts)[:10]
        on_shift_set.add((row.doctor_id, day_str))

    # ── Get primary department per doctor ──
    dept_stmt = (
        select(doctor_departments.c.doctor_id, Department.name)
        .join(Department, doctor_departments.c.department_id == Department.id)
        .where(doctor_departments.c.doctor_id.in_(doctor_ids))
    )
    dept_result = await session.execute(dept_stmt)
    dept_lookup: dict[uuid.UUID, str] = {}
    for row in dept_result.all():
        if row[0] not in dept_lookup:
            dept_lookup[row[0]] = row[1]

    # ── Build rows ──
    rows: list[HeatmapRow] = []
    for doc in doctors:
        cells: list[HeatmapCell] = []
        for day in dates:
            day_str = day.isoformat()
            key = (doc.id, day_str)
            fa = fa_lookup.get(key)
            cells.append(
                HeatmapCell(
                    date=day_str,
                    score=round(fa.risk_score, 1) if fa else None,
                    level=fa.risk_level.value if fa else None,
                    on_shift=(key in on_shift_set),
                )
            )
        rows.append(
            HeatmapRow(
                doctor_id=str(doc.id),
                doctor_name=f"Dr. {doc.last_name}",
                department=dept_lookup.get(doc.id, "—"),
                cells=cells,
            )
        )

    heatmap_response = HeatmapResponse(
        data=HeatmapData(rows=rows, legend=_heatmap_legend())
    )
    await cache_set(cache_key, heatmap_response.model_dump(), ttl_seconds=60)
    return heatmap_response


def _heatmap_legend() -> dict[str, HeatmapLegendEntry]:
    return {
        "LOW": HeatmapLegendEntry(range="0-39", color="#4CAF50"),
        "MODERATE": HeatmapLegendEntry(range="40-69", color="#FF9800"),
        "HIGH": HeatmapLegendEntry(range="70-100", color="#F44336"),
    }


# ===========================================================================
# T056 — GET /doctors/{doctor_id}/dashboard/detail
# ===========================================================================


@router.get(
    "/doctors/{doctor_id}/dashboard/detail",
    response_model=DoctorDetailResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_role("ADMIN", "IT_STAFF"))],
)
async def doctor_detail(
    doctor_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
):
    """Doctor detail drill-down view."""
    doctor = await session.get(Doctor, doctor_id)
    if not doctor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Doctor {doctor_id} not found",
        )

    # ── Specializations ──
    spec_stmt = (
        select(Specialization.name)
        .join(
            doctor_specializations,
            doctor_specializations.c.specialization_id == Specialization.id,
        )
        .where(doctor_specializations.c.doctor_id == doctor_id)
    )
    specs = list((await session.execute(spec_stmt)).scalars().all())

    # ── Departments ──
    dept_stmt = (
        select(Department.name)
        .join(
            doctor_departments,
            doctor_departments.c.department_id == Department.id,
        )
        .where(doctor_departments.c.doctor_id == doctor_id)
    )
    depts = list((await session.execute(dept_stmt)).scalars().all())

    doctor_info = DoctorInfo(
        id=str(doctor.id),
        name=f"Dr. {doctor.first_name} {doctor.last_name}",
        specializations=specs,
        departments=depts,
        employment_type=doctor.employment_type.value,
        seniority_level=doctor.seniority_level.value,
    )

    # ── Current fatigue (latest assessment) ──
    latest_fa_stmt = (
        select(FatigueAssessment)
        .where(FatigueAssessment.doctor_id == doctor_id)
        .order_by(FatigueAssessment.assessment_timestamp.desc())
        .limit(1)
    )
    latest_fa = (await session.execute(latest_fa_stmt)).scalars().first()

    current_fatigue = CurrentFatigue(
        risk_score=round(latest_fa.risk_score, 1) if latest_fa else None,
        risk_level=latest_fa.risk_level.value if latest_fa else None,
        contributing_factors=latest_fa.contributing_factors if latest_fa else [],
    )

    # ── Fatigue trend (last 30 days, one per day) ──
    thirty_days_ago = datetime.now(UTC) - timedelta(days=30)
    trend_stmt = (
        select(FatigueAssessment)
        .where(
            FatigueAssessment.doctor_id == doctor_id,
            FatigueAssessment.assessment_timestamp >= thirty_days_ago,
        )
        .order_by(FatigueAssessment.assessment_timestamp.asc())
    )
    trend_result = await session.execute(trend_stmt)
    trend_assessments = list(trend_result.scalars().all())

    # Deduplicate: keep latest per day
    trend_by_day: dict[str, FatigueAssessment] = {}
    for fa in trend_assessments:
        ts = fa.assessment_timestamp
        day = ts.strftime("%Y-%m-%d") if hasattr(ts, "strftime") else str(ts)[:10]
        trend_by_day[day] = fa  # last write wins (ordered asc)

    fatigue_trend = [
        FatigueTrendPoint(date=day, score=round(fa.risk_score, 1))
        for day, fa in sorted(trend_by_day.items())
    ]

    # ── Upcoming shifts ──
    now = datetime.now(UTC)
    upcoming_stmt = (
        select(ShiftAssignment.shift_id, Shift.shift_type, Shift.start_time, Shift.department_id)
        .join(Shift, ShiftAssignment.shift_id == Shift.id)
        .where(
            ShiftAssignment.doctor_id == doctor_id,
            Shift.start_time >= now,
        )
        .order_by(Shift.start_time.asc())
        .limit(10)
    )
    upcoming_result = await session.execute(upcoming_stmt)
    upcoming_rows = upcoming_result.all()

    # Load department names
    upcoming_dept_ids = list({r.department_id for r in upcoming_rows})
    dept_name_lookup: dict[uuid.UUID, str] = {}
    if upcoming_dept_ids:
        dn_stmt = select(Department.id, Department.name).where(
            Department.id.in_(upcoming_dept_ids)
        )
        dn_result = await session.execute(dn_stmt)
        dept_name_lookup = dict(dn_result.all())

    upcoming_shifts = [
        UpcomingShiftDetail(
            shift_id=str(r.shift_id),
            date=r.start_time.strftime("%Y-%m-%d") if hasattr(r.start_time, "strftime") else str(r.start_time)[:10],
            shift_type=r.shift_type.value,
            department=dept_name_lookup.get(r.department_id, "—"),
            projected_fatigue_after=None,  # Requires model inference — placeholder
        )
        for r in upcoming_rows
    ]

    # ── Compliance status ──
    # Active violations for this doctor
    doc_violations_stmt = select(func.count()).select_from(Alert).where(
        Alert.doctor_id == doctor_id,
        Alert.status == AlertStatus.ACTIVE,
        Alert.alert_type == AlertType.COMPLIANCE_VIOLATION,
    )
    doc_violations = (await session.execute(doc_violations_stmt)).scalar() or 0

    # Hours this week
    week_start = now - timedelta(days=now.weekday())  # Monday
    week_start_dt = datetime(week_start.year, week_start.month, week_start.day, tzinfo=UTC)

    hours_stmt = (
        select(
            func.sum(
                func.extract("epoch", Shift.end_time)
                - func.extract("epoch", Shift.start_time)
            )
        )
        .join(ShiftAssignment, ShiftAssignment.shift_id == Shift.id)
        .where(
            ShiftAssignment.doctor_id == doctor_id,
            Shift.start_time >= week_start_dt,
            Shift.start_time < now,
        )
    )
    total_seconds = (await session.execute(hours_stmt)).scalar() or 0
    hours_this_week = round(total_seconds / 3600, 1)

    # Consecutive days (count backward from today)
    consecutive = 0
    check_date = now.date()
    for _ in range(14):  # max look-back
        day_start = datetime(check_date.year, check_date.month, check_date.day, tzinfo=UTC)
        day_end = day_start + timedelta(days=1)
        has_shift_stmt = select(func.count()).select_from(ShiftAssignment).join(
            Shift, ShiftAssignment.shift_id == Shift.id
        ).where(
            ShiftAssignment.doctor_id == doctor_id,
            Shift.start_time >= day_start,
            Shift.start_time < day_end,
        )
        day_count = (await session.execute(has_shift_stmt)).scalar() or 0
        if day_count > 0:
            consecutive += 1
            check_date -= timedelta(days=1)
        else:
            break

    compliance_status = DoctorComplianceStatus(
        active_violations=doc_violations,
        hours_this_week=hours_this_week,
        max_hours_this_week=80,
        consecutive_days=consecutive,
        max_consecutive_days=6,
    )

    return DoctorDetailResponse(
        data=DoctorDetailData(
            doctor=doctor_info,
            current_fatigue=current_fatigue,
            fatigue_trend=fatigue_trend,
            upcoming_shifts=upcoming_shifts,
            compliance_status=compliance_status,
        )
    )
