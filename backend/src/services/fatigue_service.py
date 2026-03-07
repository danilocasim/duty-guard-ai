from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.cache import cache_get, cache_set
from src.models.doctor import Doctor
from src.models.fatigue import FatigueAssessment, RiskLevel


class ConsentRequiredError(Exception):
    pass


def ensure_doctor_consent(doctor: Doctor) -> None:
    if not doctor.consent_given:
        raise ConsentRequiredError("Doctor consent required for fatigue assessment")


async def get_doctor_or_raise(session: AsyncSession, doctor_id: uuid.UUID) -> Doctor:
    doctor = await session.get(Doctor, doctor_id)
    if not doctor:
        raise ValueError("Doctor not found")
    return doctor


def score_to_level(score: float) -> RiskLevel:
    if score >= 70:
        return RiskLevel.HIGH
    if score >= 40:
        return RiskLevel.MODERATE
    return RiskLevel.LOW


async def record_assessment(
    session: AsyncSession,
    doctor_id: uuid.UUID,
    risk_score: float,
    model_version: str,
    contributing_factors: list[dict],
    feature_values: dict,
    schedule_id: uuid.UUID | None = None,
) -> FatigueAssessment:
    assessment = FatigueAssessment(
        doctor_id=doctor_id,
        assessment_timestamp=datetime.utcnow(),
        risk_score=risk_score,
        risk_level=score_to_level(risk_score),
        model_version=model_version,
        contributing_factors=contributing_factors,
        feature_values=feature_values,
        schedule_id=schedule_id,
    )
    session.add(assessment)
    await session.commit()
    await session.refresh(assessment)
    return assessment


async def get_latest_assessment(session: AsyncSession, doctor_id: uuid.UUID) -> FatigueAssessment | None:
    """Get latest fatigue assessment, with Redis caching (T073)."""
    cache_key = f"fatigue:latest:{doctor_id}"
    cached = await cache_get(cache_key)
    if cached:
        # Reconstruct a lightweight dict — caller uses attribute access
        return _dict_to_assessment(cached)

    result = await session.execute(
        select(FatigueAssessment)
        .where(FatigueAssessment.doctor_id == doctor_id)
        .order_by(FatigueAssessment.assessment_timestamp.desc())
        .limit(1)
    )
    assessment = result.scalar_one_or_none()
    if assessment:
        await cache_set(cache_key, _assessment_to_dict(assessment), ttl_seconds=60)
    return assessment


def _assessment_to_dict(a: FatigueAssessment) -> dict:
    """Serialize a FatigueAssessment to a cacheable dict."""
    return {
        "id": str(a.id),
        "doctor_id": str(a.doctor_id),
        "risk_score": a.risk_score,
        "risk_level": a.risk_level.value,
        "model_version": a.model_version,
        "contributing_factors": a.contributing_factors,
        "feature_values": a.feature_values,
        "assessment_timestamp": a.assessment_timestamp.isoformat() if a.assessment_timestamp else None,
        "schedule_id": str(a.schedule_id) if a.schedule_id else None,
    }


def _dict_to_assessment(d: dict) -> FatigueAssessment:
    """Reconstruct a FatigueAssessment from a cached dict."""
    a = FatigueAssessment.__new__(FatigueAssessment)
    a.id = uuid.UUID(d["id"])
    a.doctor_id = uuid.UUID(d["doctor_id"])
    a.risk_score = d["risk_score"]
    a.risk_level = RiskLevel(d["risk_level"])
    a.model_version = d["model_version"]
    a.contributing_factors = d["contributing_factors"]
    a.feature_values = d["feature_values"]
    a.assessment_timestamp = datetime.fromisoformat(d["assessment_timestamp"]) if d.get("assessment_timestamp") else None
    a.schedule_id = uuid.UUID(d["schedule_id"]) if d.get("schedule_id") else None
    return a
