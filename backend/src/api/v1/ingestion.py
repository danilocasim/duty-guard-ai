"""Data ingestion API endpoints (T069).

Endpoints:
  POST /hospitals/{hospital_id}/ingestion/upload  — multipart file upload
  GET  /ingestion/jobs/{job_id}                   — job status & error details
  GET  /hospitals/{hospital_id}/ingestion/jobs     — list jobs for hospital
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import get_session, require_role
from src.services import ingestion_service

router = APIRouter(prefix="/api/v1", tags=["ingestion"])


# ---------------------------------------------------------------------------
# Response schemas
# ---------------------------------------------------------------------------


class UploadResponse(BaseModel):
    job_id: str
    status: str
    filename: str
    data_type: str


class ErrorDetail(BaseModel):
    error_type: str
    field: str
    count: int
    affected_rows: list[int]


class JobResponse(BaseModel):
    id: str
    status: str
    data_type: str
    source_filename: str
    total_records: int
    accepted_records: int
    rejected_records: int
    quarantined_records: int
    error_summary: list[ErrorDetail] | None
    started_at: str | None
    completed_at: str | None


class JobListItem(BaseModel):
    id: str
    status: str
    data_type: str
    source_filename: str
    total_records: int
    accepted_records: int
    quarantined_records: int
    started_at: str | None
    completed_at: str | None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _job_to_response(job) -> dict:
    """Convert a DataIngestionJob ORM object to a response dict."""
    return {
        "id": str(job.id),
        "status": job.status.value,
        "data_type": job.data_type.value,
        "source_filename": job.source_filename,
        "total_records": job.total_records,
        "accepted_records": job.accepted_records,
        "rejected_records": job.rejected_records,
        "quarantined_records": job.quarantined_records,
        "error_summary": job.error_summary,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
    }


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/hospitals/{hospital_id}/ingestion/upload",
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_file(
    hospital_id: uuid.UUID,
    file: UploadFile = File(...),
    data_type: str = Form(...),
    session: AsyncSession = Depends(get_session),
    _user=Depends(require_role("ADMIN", "IT_STAFF")),
) -> dict:
    """Upload a data file for ingestion.

    Accepts multipart/form-data with:
    - file: CSV, XLSX, or JSON file
    - data_type: HISTORICAL_ROSTER | PATIENT_INFLOW | REST_COMPLIANCE | SHIFT_SWAPS | ABSENCES
    """
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No filename provided",
        )

    content = await file.read()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Empty file",
        )

    # Size limit: 50 MB
    if len(content) > 50 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="File exceeds 50 MB limit",
        )

    try:
        job = await ingestion_service.process_upload(
            session=session,
            hospital_id=hospital_id,
            filename=file.filename,
            data_type_str=data_type,
            content=content,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    return {
        "data": {
            "job_id": str(job.id),
            "status": job.status.value,
            "filename": job.source_filename,
            "data_type": job.data_type.value,
        }
    }


@router.get("/ingestion/jobs/{job_id}")
async def get_job_status(
    job_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    _user=Depends(require_role("ADMIN", "IT_STAFF")),
) -> dict:
    """Get the status and details of an ingestion job."""
    job = await ingestion_service.get_job(session, job_id)
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found",
        )
    return {"data": _job_to_response(job)}


@router.get("/hospitals/{hospital_id}/ingestion/jobs")
async def list_jobs(
    hospital_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    _user=Depends(require_role("ADMIN", "IT_STAFF")),
) -> dict:
    """List all ingestion jobs for a hospital."""
    jobs = await ingestion_service.list_jobs(session, hospital_id)
    return {
        "data": [_job_to_response(j) for j in jobs]
    }
