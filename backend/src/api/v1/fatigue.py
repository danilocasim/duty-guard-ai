from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import get_session, require_role
from src.services import fatigue_service

router = APIRouter(prefix="/api/v1", tags=["fatigue"])


class FatigueResponse(BaseModel):
    id: uuid.UUID
    doctor_id: uuid.UUID
    risk_score: float
    risk_level: str
    assessment_timestamp: str
    model_version: str
    contributing_factors: list


@router.get("/doctors/{doctor_id}/fatigue", response_model=FatigueResponse)
async def get_latest_fatigue(
    doctor_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    _user=Depends(require_role("ADMIN", "IT_STAFF", "DOCTOR")),
) -> FatigueResponse:
    assessment = await fatigue_service.get_latest_assessment(session, doctor_id)
    if not assessment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No fatigue assessment found")
    return FatigueResponse(
        id=assessment.id,
        doctor_id=assessment.doctor_id,
        risk_score=assessment.risk_score,
        risk_level=assessment.risk_level.value,
        assessment_timestamp=assessment.assessment_timestamp.isoformat(),
        model_version=assessment.model_version,
        contributing_factors=assessment.contributing_factors,
    )
