"""Schedule and shift swap API endpoints (T044 + T045b).

Endpoints:
  POST /hospitals/{id}/schedules/generate
  GET  /schedules/{id}
  PUT  /schedules/{id}/status
  PUT  /schedules/{id}/assignments/{id}
  POST /schedules/{id}/swap-requests
  GET  /schedules/{id}/swap-requests
  PATCH /swap-requests/{id}
"""

from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import get_session, require_role
from src.models.schedule import Schedule, ScheduleStatus, SwapRequestStatus
from src.services import schedule_service

router = APIRouter(prefix="/api/v1", tags=["schedules"])


# ---------------------------------------------------------------------------
# Request / Response schemas
# ---------------------------------------------------------------------------


class GenerateOptions(BaseModel):
    fatigue_weight: float = 0.7
    fairness_weight: float = 0.2
    preference_weight: float = 0.1
    max_solve_time_seconds: int = 60


class GenerateRequest(BaseModel):
    period_start: date
    period_end: date
    options: GenerateOptions = Field(default_factory=GenerateOptions)


class GenerateResponse(BaseModel):
    schedule_id: uuid.UUID
    status: str
    solver_duration_ms: int | None = None


class ScheduleResponse(BaseModel):
    id: uuid.UUID
    hospital_id: uuid.UUID
    period_start: str
    period_end: str
    status: str
    compliance_status: str
    aggregate_fatigue_score: float | None
    generated_by: str
    solver_duration_ms: int | None
    shifts: list[dict]


class StatusUpdateRequest(BaseModel):
    status: str


class ReassignRequest(BaseModel):
    doctor_id: uuid.UUID


class SwapRequestCreate(BaseModel):
    requesting_doctor_id: uuid.UUID
    target_doctor_id: uuid.UUID
    original_shift_id: uuid.UUID
    target_shift_id: uuid.UUID


class SwapRequestResponse(BaseModel):
    id: uuid.UUID
    status: str
    compliance_check_passed: bool | None
    fatigue_impact: dict | None
    requesting_doctor_id: uuid.UUID
    target_doctor_id: uuid.UUID
    original_shift_id: uuid.UUID
    target_shift_id: uuid.UUID


class SwapStatusUpdate(BaseModel):
    status: str
    note: str | None = None


# ---------------------------------------------------------------------------
# Schedule endpoints (T044)
# ---------------------------------------------------------------------------


@router.get("/hospitals/{hospital_id}/schedules")
async def list_schedules(
    hospital_id: uuid.UUID,
    schedule_status: str | None = Query(None, alias="status"),
    session: AsyncSession = Depends(get_session),
    _user=Depends(require_role("ADMIN", "IT_STAFF")),
) -> dict:
    """List schedules for a hospital, optionally filtered by status."""
    stmt = (
        select(Schedule)
        .where(Schedule.hospital_id == hospital_id)
        .order_by(Schedule.period_start.desc())
    )
    if schedule_status:
        try:
            status_enum = ScheduleStatus(schedule_status)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Invalid status: {schedule_status}",
            ) from None
        stmt = stmt.where(Schedule.status == status_enum)

    result = await session.execute(stmt)
    schedules = list(result.scalars().all())
    return {
        "data": [
            {
                "id": str(s.id),
                "hospital_id": str(s.hospital_id),
                "period_start": s.period_start.isoformat() if s.period_start else None,
                "period_end": s.period_end.isoformat() if s.period_end else None,
                "status": s.status.value,
                "compliance_status": s.compliance_status.value if s.compliance_status else "PENDING",
                "aggregate_fatigue_score": s.aggregate_fatigue_score,
            }
            for s in schedules
        ]
    }


@router.post(
    "/hospitals/{hospital_id}/schedules/generate",
    response_model=GenerateResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def generate_schedule(
    hospital_id: uuid.UUID,
    body: GenerateRequest,
    session: AsyncSession = Depends(get_session),
    _user=Depends(require_role("ADMIN")),
) -> GenerateResponse:
    try:
        schedule = await schedule_service.generate_schedule(
            session,
            hospital_id,
            body.period_start,
            body.period_end,
            fatigue_weight=body.options.fatigue_weight,
            fairness_weight=body.options.fairness_weight,
            preference_weight=body.options.preference_weight,
            max_solve_time_seconds=body.options.max_solve_time_seconds,
        )
        return GenerateResponse(
            schedule_id=schedule.id,
            status=schedule.status.value,
            solver_duration_ms=schedule.solver_duration_ms,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.get("/schedules/{schedule_id}", response_model=ScheduleResponse)
async def get_schedule(
    schedule_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    _user=Depends(require_role("ADMIN", "IT_STAFF", "DOCTOR")),
) -> ScheduleResponse:
    try:
        data = await schedule_service.get_schedule_with_shifts(session, schedule_id)
        return ScheduleResponse(**data)
    except schedule_service.ScheduleNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found") from None


@router.put("/schedules/{schedule_id}/status")
async def update_schedule_status(
    schedule_id: uuid.UUID,
    body: StatusUpdateRequest,
    session: AsyncSession = Depends(get_session),
    _user=Depends(require_role("ADMIN")),
) -> dict:
    try:
        new_status = ScheduleStatus(body.status)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid status: {body.status}",
        ) from None

    try:
        schedule = await schedule_service.update_schedule_status(session, schedule_id, new_status)
        return {"data": {"id": str(schedule.id), "status": schedule.status.value}}
    except schedule_service.ScheduleNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found") from None
    except schedule_service.ComplianceBlockError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "COMPLIANCE_VIOLATIONS",
                "message": str(exc),
                "details": exc.violations,
            },
        ) from exc


@router.put("/schedules/{schedule_id}/assignments/{assignment_id}")
async def reassign_shift(
    schedule_id: uuid.UUID,
    assignment_id: uuid.UUID,
    body: ReassignRequest,
    session: AsyncSession = Depends(get_session),
    _user=Depends(require_role("ADMIN")),
) -> dict:
    try:
        assignment = await schedule_service.reassign_shift(
            session,
            schedule_id,
            assignment_id,
            body.doctor_id,
        )
        return {
            "data": {
                "id": str(assignment.id),
                "shift_id": str(assignment.shift_id),
                "doctor_id": str(assignment.doctor_id),
                "assignment_source": assignment.assignment_source.value,
                "fatigue_score_at_assignment": assignment.fatigue_score_at_assignment,
            }
        }
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except schedule_service.AssignmentViolationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "ASSIGNMENT_VIOLATION",
                "message": str(exc),
                "details": exc.details,
            },
        ) from exc


# ---------------------------------------------------------------------------
# Swap request endpoints (T045b)
# ---------------------------------------------------------------------------


@router.post(
    "/schedules/{schedule_id}/swap-requests",
    response_model=SwapRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_swap_request(
    schedule_id: uuid.UUID,
    body: SwapRequestCreate,
    session: AsyncSession = Depends(get_session),
    _user=Depends(require_role("ADMIN", "DOCTOR")),
) -> SwapRequestResponse:
    try:
        swap = await schedule_service.create_swap_request(
            session,
            schedule_id,
            body.requesting_doctor_id,
            body.target_doctor_id,
            body.original_shift_id,
            body.target_shift_id,
        )
        return SwapRequestResponse(
            id=swap.id,
            status=swap.status.value,
            compliance_check_passed=swap.compliance_check_passed,
            fatigue_impact=swap.fatigue_impact,
            requesting_doctor_id=swap.requesting_doctor_id,
            target_doctor_id=swap.target_doctor_id,
            original_shift_id=swap.original_shift_id,
            target_shift_id=swap.target_shift_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except schedule_service.SwapComplianceViolationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "SWAP_COMPLIANCE_VIOLATION",
                "message": str(exc),
                "details": exc.details,
            },
        ) from exc


@router.get("/schedules/{schedule_id}/swap-requests")
async def list_swap_requests(
    schedule_id: uuid.UUID,
    status_filter: str | None = None,
    session: AsyncSession = Depends(get_session),
    _user=Depends(require_role("ADMIN", "DOCTOR")),
) -> dict:
    swap_status = None
    if status_filter:
        try:
            swap_status = SwapRequestStatus(status_filter)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Invalid status filter: {status_filter}",
            ) from None

    swaps = await schedule_service.list_swap_requests(session, schedule_id, status_filter=swap_status)
    return {
        "data": [
            {
                "id": str(s.id),
                "requesting_doctor_id": str(s.requesting_doctor_id),
                "target_doctor_id": str(s.target_doctor_id),
                "original_shift_id": str(s.original_shift_id),
                "target_shift_id": str(s.target_shift_id),
                "status": s.status.value,
                "compliance_check_passed": s.compliance_check_passed,
                "fatigue_impact": s.fatigue_impact,
                "created_at": s.created_at.isoformat() if s.created_at else None,
            }
            for s in swaps
        ]
    }


@router.patch("/swap-requests/{swap_request_id}")
async def update_swap_request(
    swap_request_id: uuid.UUID,
    body: SwapStatusUpdate,
    session: AsyncSession = Depends(get_session),
    _user=Depends(require_role("ADMIN", "DOCTOR")),
) -> dict:
    try:
        new_status = SwapRequestStatus(body.status)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid status: {body.status}",
        ) from None

    try:
        swap = await schedule_service.update_swap_request(
            session,
            swap_request_id,
            new_status,
            rejection_reason=body.note,
        )
        return {
            "data": {
                "id": str(swap.id),
                "status": swap.status.value,
                "compliance_check_passed": swap.compliance_check_passed,
                "fatigue_impact": swap.fatigue_impact,
            }
        }
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
