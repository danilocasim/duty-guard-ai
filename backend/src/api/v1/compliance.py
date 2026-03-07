"""Compliance & Alert API endpoints (T051 + T052 + T053b).

Endpoints:
  POST  /schedules/{schedule_id}/compliance/check
  GET   /hospitals/{hospital_id}/alerts
  PATCH /alerts/{alert_id}
  GET   /hospitals/{hospital_id}/compliance-rules
  POST  /hospitals/{hospital_id}/compliance-rules
  PUT   /compliance-rules/{rule_id}
  POST  /hospitals/{hospital_id}/emergency-override
  DELETE /hospitals/{hospital_id}/emergency-override
  GET   /hospitals/{hospital_id}/emergency-override/status
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import get_current_user, get_session, require_role
from src.models.alert import AlertStatus, AlertType
from src.models.compliance import RuleType, Severity, ThresholdUnit
from src.services import compliance_service

router = APIRouter(prefix="/api/v1", tags=["compliance"])


# ---------------------------------------------------------------------------
# Pydantic schemas
# ---------------------------------------------------------------------------


class ViolationOut(BaseModel):
    rule_id: str
    rule_type: str
    severity: str
    doctor_id: str
    doctor_name: str
    actual_value: float
    threshold_value: float
    threshold_unit: str
    description: str


class ComplianceCheckResponse(BaseModel):
    schedule_id: str
    compliance_status: str
    violations: list[ViolationOut] = Field(default_factory=list)
    passed_rules: int = 0
    failed_rules: int = 0


class ComplianceCheckWrapper(BaseModel):
    data: ComplianceCheckResponse


class AlertOut(BaseModel):
    id: str
    alert_type: str
    severity: str
    status: str
    title: str
    description: str
    recommended_action: str | None = None
    doctor_id: str | None = None
    schedule_id: str | None = None
    compliance_rule_id: str | None = None
    acknowledged_by: str | None = None
    acknowledged_at: str | None = None
    resolved_at: str | None = None
    created_at: str


class AlertListMeta(BaseModel):
    page: int
    page_size: int
    total_count: int


class AlertListResponse(BaseModel):
    data: list[AlertOut]
    meta: AlertListMeta


class AlertUpdateRequest(BaseModel):
    status: str
    note: str | None = None


class AlertUpdateResponse(BaseModel):
    data: AlertOut


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _alert_to_out(alert) -> AlertOut:
    """Map an Alert ORM object to an AlertOut schema."""
    return AlertOut(
        id=str(alert.id),
        alert_type=alert.alert_type.value if alert.alert_type else "",
        severity=alert.severity.value if alert.severity else "",
        status=alert.status.value if alert.status else "",
        title=alert.title or "",
        description=alert.description or "",
        recommended_action=alert.recommended_action,
        doctor_id=str(alert.doctor_id) if alert.doctor_id else None,
        schedule_id=str(alert.schedule_id) if alert.schedule_id else None,
        compliance_rule_id=str(alert.compliance_rule_id)
        if alert.compliance_rule_id
        else None,
        acknowledged_by=alert.acknowledged_by,
        acknowledged_at=alert.acknowledged_at.isoformat()
        if alert.acknowledged_at
        else None,
        resolved_at=alert.resolved_at.isoformat()
        if alert.resolved_at
        else None,
        created_at=alert.created_at.isoformat() if alert.created_at else "",
    )


# ---------------------------------------------------------------------------
# POST /schedules/{schedule_id}/compliance/check
# ---------------------------------------------------------------------------


@router.post(
    "/schedules/{schedule_id}/compliance/check",
    response_model=ComplianceCheckWrapper,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_role("ADMIN", "IT_STAFF"))],
)
async def run_compliance_check(
    schedule_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
):
    """Run a compliance check on a schedule and return violations."""
    try:
        result = await compliance_service.check_schedule_compliance(
            session, schedule_id
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc

    return ComplianceCheckWrapper(
        data=ComplianceCheckResponse(**result.to_dict()),
    )


# ---------------------------------------------------------------------------
# GET /hospitals/{hospital_id}/alerts
# ---------------------------------------------------------------------------


@router.get(
    "/hospitals/{hospital_id}/alerts",
    response_model=AlertListResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_role("ADMIN", "IT_STAFF"))],
)
async def list_hospital_alerts(
    hospital_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    alert_status: str | None = Query(None, alias="status"),
    severity: str | None = Query(None),
    alert_type: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """List alerts for a hospital with optional filtering and pagination."""
    status_filter = AlertStatus(alert_status) if alert_status else None
    severity_filter = Severity(severity) if severity else None
    type_filter = AlertType(alert_type) if alert_type else None

    alerts, total = await compliance_service.list_alerts(
        session,
        hospital_id,
        status_filter=status_filter,
        severity_filter=severity_filter,
        alert_type_filter=type_filter,
        page=page,
        page_size=page_size,
    )

    return AlertListResponse(
        data=[_alert_to_out(a) for a in alerts],
        meta=AlertListMeta(
            page=page,
            page_size=page_size,
            total_count=total,
        ),
    )


# ---------------------------------------------------------------------------
# PATCH /alerts/{alert_id}
# ---------------------------------------------------------------------------


@router.patch(
    "/alerts/{alert_id}",
    response_model=AlertUpdateResponse,
    status_code=status.HTTP_200_OK,
)
async def update_alert(
    alert_id: uuid.UUID,
    body: AlertUpdateRequest,
    session: AsyncSession = Depends(get_session),
    current_user=Depends(get_current_user),
):
    """Acknowledge, resolve, or dismiss an alert."""
    try:
        target_status = AlertStatus(body.status)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid status: {body.status}",
        ) from exc

    actor = current_user.email

    try:
        alert = await compliance_service.update_alert_status(
            session,
            alert_id,
            target_status,
            actor=actor,
            note=body.note,
        )
    except compliance_service.AlertNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except (
        compliance_service.InvalidAlertTransitionError,
        ValueError,
    ) as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc

    return AlertUpdateResponse(data=_alert_to_out(alert))


# ===========================================================================
# Compliance Rule CRUD  (T052)
# ===========================================================================


class ComplianceRuleOut(BaseModel):
    id: str
    rule_type: str
    threshold_value: float
    threshold_unit: str
    severity: str
    department_id: str | None = None
    period_days: int | None = None
    description: str
    is_active: bool


class ComplianceRuleListResponse(BaseModel):
    data: list[ComplianceRuleOut]


class ComplianceRuleCreateRequest(BaseModel):
    rule_type: str
    threshold_value: float
    threshold_unit: str
    severity: str
    description: str
    department_id: str | None = None
    period_days: int | None = None
    is_active: bool = True


class ComplianceRuleUpdateRequest(BaseModel):
    threshold_value: float | None = None
    threshold_unit: str | None = None
    severity: str | None = None
    description: str | None = None
    department_id: str | None = ...  # type: ignore[assignment]
    period_days: int | None = ...  # type: ignore[assignment]
    is_active: bool | None = None


class ComplianceRuleResponse(BaseModel):
    data: ComplianceRuleOut


def _rule_to_out(rule) -> ComplianceRuleOut:
    """Map a ComplianceRule ORM object to an output schema."""
    return ComplianceRuleOut(
        id=str(rule.id),
        rule_type=rule.rule_type.value,
        threshold_value=rule.threshold_value,
        threshold_unit=rule.threshold_unit.value,
        severity=rule.severity.value,
        department_id=str(rule.department_id) if rule.department_id else None,
        period_days=rule.period_days,
        description=rule.description,
        is_active=rule.is_active,
    )


@router.get(
    "/hospitals/{hospital_id}/compliance-rules",
    response_model=ComplianceRuleListResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_role("ADMIN", "IT_STAFF"))],
)
async def list_compliance_rules(
    hospital_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
):
    """List all compliance rules for a hospital."""
    rules = await compliance_service.list_compliance_rules(session, hospital_id)
    return ComplianceRuleListResponse(data=[_rule_to_out(r) for r in rules])


@router.post(
    "/hospitals/{hospital_id}/compliance-rules",
    response_model=ComplianceRuleResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_role("ADMIN"))],
)
async def create_compliance_rule(
    hospital_id: uuid.UUID,
    body: ComplianceRuleCreateRequest,
    session: AsyncSession = Depends(get_session),
):
    """Create a new compliance rule for a hospital."""
    try:
        rule = await compliance_service.create_compliance_rule(
            session,
            hospital_id,
            rule_type=RuleType(body.rule_type),
            threshold_value=body.threshold_value,
            threshold_unit=ThresholdUnit(body.threshold_unit),
            severity=Severity(body.severity),
            description=body.description,
            department_id=uuid.UUID(body.department_id)
            if body.department_id
            else None,
            period_days=body.period_days,
            is_active=body.is_active,
        )
    except (ValueError, KeyError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    return ComplianceRuleResponse(data=_rule_to_out(rule))


@router.put(
    "/compliance-rules/{rule_id}",
    response_model=ComplianceRuleResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_role("ADMIN"))],
)
async def update_compliance_rule(
    rule_id: uuid.UUID,
    body: ComplianceRuleUpdateRequest,
    session: AsyncSession = Depends(get_session),
):
    """Update an existing compliance rule."""
    kwargs: dict = {}
    if body.threshold_value is not None:
        kwargs["threshold_value"] = body.threshold_value
    if body.threshold_unit is not None:
        kwargs["threshold_unit"] = ThresholdUnit(body.threshold_unit)
    if body.severity is not None:
        kwargs["severity"] = Severity(body.severity)
    if body.description is not None:
        kwargs["description"] = body.description
    if body.department_id is not ...:
        kwargs["department_id"] = (
            uuid.UUID(body.department_id) if body.department_id else None
        )
    if body.period_days is not ...:
        kwargs["period_days"] = body.period_days
    if body.is_active is not None:
        kwargs["is_active"] = body.is_active

    try:
        rule = await compliance_service.update_compliance_rule(
            session, rule_id, **kwargs
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc

    return ComplianceRuleResponse(data=_rule_to_out(rule))


# ===========================================================================
# Emergency Override  (T053b)
# ===========================================================================


class EmergencyOverrideActivateRequest(BaseModel):
    reason: str
    estimated_duration_hours: int = Field(ge=1, le=168)


class EmergencyOverrideActivateResponse(BaseModel):
    data: dict


class EmergencyOverrideDeactivateResponse(BaseModel):
    data: dict


class EmergencyOverrideStatusResponse(BaseModel):
    data: dict


@router.post(
    "/hospitals/{hospital_id}/emergency-override",
    response_model=EmergencyOverrideActivateResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_role("ADMIN"))],
)
async def activate_emergency_override(
    hospital_id: uuid.UUID,
    body: EmergencyOverrideActivateRequest,
    session: AsyncSession = Depends(get_session),
    current_user: dict = Depends(get_current_user),
):
    """Activate emergency override mode for a hospital."""
    actor = str(current_user.get("sub", "unknown"))
    try:
        result = await compliance_service.activate_emergency_override(
            session,
            hospital_id,
            reason=body.reason,
            estimated_duration_hours=body.estimated_duration_hours,
            activated_by=actor,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc

    return EmergencyOverrideActivateResponse(data=result)


@router.delete(
    "/hospitals/{hospital_id}/emergency-override",
    response_model=EmergencyOverrideDeactivateResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_role("ADMIN"))],
)
async def deactivate_emergency_override(
    hospital_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    current_user: dict = Depends(get_current_user),
):
    """Deactivate emergency override mode for a hospital."""
    actor = str(current_user.get("sub", "unknown"))
    try:
        result = await compliance_service.deactivate_emergency_override(
            session,
            hospital_id,
            deactivated_by=actor,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc

    return EmergencyOverrideDeactivateResponse(data=result)


@router.get(
    "/hospitals/{hospital_id}/emergency-override/status",
    response_model=EmergencyOverrideStatusResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_role("ADMIN", "IT_STAFF"))],
)
async def get_emergency_override_status(
    hospital_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
):
    """Check current emergency override status for a hospital."""
    result = await compliance_service.get_emergency_override_status(
        session, hospital_id
    )
    return EmergencyOverrideStatusResponse(data=result)
