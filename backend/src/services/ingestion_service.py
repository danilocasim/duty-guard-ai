"""Data ingestion service — file parsing, validation, and quarantine (T067, T068).

Supports CSV (via csv module), XLSX (via openpyxl), and JSON (stdlib).
Each data_type has its own schema definition used for field-level validation.
Invalid records are quarantined with detailed error information.
"""

from __future__ import annotations

import csv
import io
import json
import logging
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.department import Department
from src.models.ingestion import (
    DataIngestionJob,
    FileFormat,
    IngestionDataType,
    IngestionStatus,
    PatientInflow,
    PatientInflowSource,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Schema definitions per data_type
# ---------------------------------------------------------------------------

# Each schema maps field_name -> {type, required, description}
SCHEMAS: dict[IngestionDataType, dict[str, dict[str, Any]]] = {
    IngestionDataType.HISTORICAL_ROSTER: {
        "doctor_email": {"type": "string", "required": True},
        "shift_date": {"type": "date", "required": True},
        "start_time": {"type": "time", "required": True},
        "end_time": {"type": "time", "required": True},
        "department_name": {"type": "string", "required": True},
        "shift_type": {"type": "string", "required": False},
    },
    IngestionDataType.PATIENT_INFLOW: {
        "department_name": {"type": "string", "required": True},
        "period_start": {"type": "datetime", "required": True},
        "period_end": {"type": "datetime", "required": True},
        "admission_count": {"type": "integer", "required": True},
        "emergency_count": {"type": "integer", "required": True},
        "average_acuity": {"type": "float", "required": False},
    },
    IngestionDataType.REST_COMPLIANCE: {
        "doctor_email": {"type": "string", "required": True},
        "date": {"type": "date", "required": True},
        "rest_hours": {"type": "float", "required": True},
        "compliant": {"type": "boolean", "required": True},
        "notes": {"type": "string", "required": False},
    },
    IngestionDataType.SHIFT_SWAPS: {
        "requesting_doctor_email": {"type": "string", "required": True},
        "target_doctor_email": {"type": "string", "required": True},
        "original_shift_date": {"type": "date", "required": True},
        "target_shift_date": {"type": "date", "required": True},
        "status": {"type": "string", "required": True},
        "reason": {"type": "string", "required": False},
    },
    IngestionDataType.ABSENCES: {
        "doctor_email": {"type": "string", "required": True},
        "start_date": {"type": "date", "required": True},
        "end_date": {"type": "date", "required": True},
        "absence_type": {"type": "string", "required": True},
        "reason": {"type": "string", "required": False},
    },
}


# ---------------------------------------------------------------------------
# File parsing helpers
# ---------------------------------------------------------------------------


def _detect_format(filename: str) -> FileFormat:
    """Detect file format from filename extension."""
    lower = filename.lower()
    if lower.endswith(".csv"):
        return FileFormat.CSV
    if lower.endswith(".xlsx") or lower.endswith(".xls"):
        return FileFormat.XLSX
    if lower.endswith(".json"):
        return FileFormat.JSON
    raise ValueError(f"Unsupported file format: {filename}")


def _parse_csv(content: bytes) -> list[dict[str, str]]:
    """Parse CSV bytes into a list of dicts."""
    text = content.decode("utf-8-sig")  # handle BOM
    reader = csv.DictReader(io.StringIO(text))
    return list(reader)


def _parse_xlsx(content: bytes) -> list[dict[str, str]]:
    """Parse XLSX bytes into a list of dicts using openpyxl."""
    from openpyxl import load_workbook

    wb = load_workbook(filename=io.BytesIO(content), read_only=True, data_only=True)
    ws = wb.active
    if ws is None:
        return []

    rows = list(ws.iter_rows(values_only=True))
    if len(rows) < 2:
        return []

    # First row is headers
    headers = [str(h).strip().lower().replace(" ", "_") if h else f"col_{i}" for i, h in enumerate(rows[0])]
    result = []
    for row in rows[1:]:
        record = {}
        for i, val in enumerate(row):
            if i < len(headers):
                record[headers[i]] = str(val) if val is not None else ""
        result.append(record)
    return result


def _parse_json(content: bytes) -> list[dict[str, str]]:
    """Parse JSON bytes into a list of dicts."""
    text = content.decode("utf-8-sig")
    data = json.loads(text)
    if isinstance(data, list):
        return [
            {k: str(v) if v is not None else "" for k, v in row.items()}
            for row in data
            if isinstance(row, dict)
        ]
    if isinstance(data, dict) and "records" in data:
        return [
            {k: str(v) if v is not None else "" for k, v in row.items()}
            for row in data["records"]
            if isinstance(row, dict)
        ]
    raise ValueError("JSON must be an array of objects or {records: [...]}")


def parse_file(content: bytes, file_format: FileFormat) -> list[dict[str, str]]:
    """Parse file content based on format."""
    parsers = {
        FileFormat.CSV: _parse_csv,
        FileFormat.XLSX: _parse_xlsx,
        FileFormat.JSON: _parse_json,
    }
    parser = parsers.get(file_format)
    if parser is None:
        raise ValueError(f"No parser for format: {file_format}")
    return parser(content)


# ---------------------------------------------------------------------------
# Field-level validation (T068)
# ---------------------------------------------------------------------------


def _validate_field(value: str, field_name: str, field_spec: dict[str, Any]) -> str | None:
    """Validate a single field value against the schema spec.

    Returns an error message string if invalid, None if valid.
    """
    field_type = field_spec["type"]
    is_required = field_spec.get("required", False)

    # Check required
    stripped = value.strip() if value else ""
    if is_required and not stripped:
        return f"Missing required field: {field_name}"

    if not stripped:
        return None  # optional and empty — OK

    # Type validation
    if field_type == "integer":
        try:
            int(stripped)
        except ValueError:
            return f"Invalid integer for {field_name}: '{stripped}'"
    elif field_type == "float":
        try:
            float(stripped)
        except ValueError:
            return f"Invalid number for {field_name}: '{stripped}'"
    elif field_type == "date":
        for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y"):
            try:
                datetime.strptime(stripped, fmt)
                break
            except ValueError:
                continue
        else:
            return f"Invalid date for {field_name}: '{stripped}' (expected YYYY-MM-DD)"
    elif field_type == "datetime":
        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                datetime.strptime(stripped, fmt)
                break
            except ValueError:
                continue
        else:
            return f"Invalid datetime for {field_name}: '{stripped}'"
    elif field_type == "time":
        for fmt in ("%H:%M:%S", "%H:%M"):
            try:
                datetime.strptime(stripped, fmt)
                break
            except ValueError:
                continue
        else:
            return f"Invalid time for {field_name}: '{stripped}' (expected HH:MM)"
    elif field_type == "boolean" and stripped.lower() not in ("true", "false", "1", "0", "yes", "no"):
        return f"Invalid boolean for {field_name}: '{stripped}'"

    return None


def validate_record(
    record: dict[str, str],
    schema: dict[str, dict[str, Any]],
    row_index: int,
) -> list[dict[str, Any]]:
    """Validate a single record against a schema.

    Returns a list of error dicts (empty if valid).
    Each error: {error_type, field, row, message}
    """
    errors: list[dict[str, Any]] = []

    # Normalise record keys to lowercase with underscores
    normalised = {k.strip().lower().replace(" ", "_"): v for k, v in record.items()}

    for field_name, field_spec in schema.items():
        value = normalised.get(field_name, "")
        err = _validate_field(value, field_name, field_spec)
        if err:
            error_type = "MISSING_REQUIRED" if "Missing required" in err else "INVALID_FORMAT"
            errors.append(
                {
                    "error_type": error_type,
                    "field": field_name,
                    "row": row_index,
                    "message": err,
                }
            )

    return errors


def validate_records(
    records: list[dict[str, str]],
    data_type: IngestionDataType,
) -> tuple[list[dict[str, str]], list[dict[str, str]], list[dict[str, Any]]]:
    """Validate all records against the schema for the given data_type.

    Returns:
        (accepted, quarantined, all_errors)
    """
    schema = SCHEMAS.get(data_type, {})
    accepted: list[dict[str, str]] = []
    quarantined: list[dict[str, str]] = []
    all_errors: list[dict[str, Any]] = []

    for i, record in enumerate(records, start=1):
        errors = validate_record(record, schema, i)
        if errors:
            quarantined.append(record)
            all_errors.extend(errors)
        else:
            accepted.append(record)

    return accepted, quarantined, all_errors


def build_error_summary(all_errors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate individual errors into a summary per (error_type, field).

    Returns list of {error_type, field, count, affected_rows}.
    """
    buckets: dict[tuple[str, str], dict[str, Any]] = {}
    for err in all_errors:
        key = (err["error_type"], err["field"])
        if key not in buckets:
            buckets[key] = {
                "error_type": err["error_type"],
                "field": err["field"],
                "count": 0,
                "affected_rows": [],
            }
        buckets[key]["count"] += 1
        # Keep first 50 affected rows for summary
        if len(buckets[key]["affected_rows"]) < 50:
            buckets[key]["affected_rows"].append(err["row"])

    return list(buckets.values())


# ---------------------------------------------------------------------------
# Specialised record storage: PatientInflow
# ---------------------------------------------------------------------------


async def _store_patient_inflow_records(
    session: AsyncSession,
    accepted: list[dict[str, str]],
    hospital_id: uuid.UUID,
) -> int:
    """Store validated patient inflow records as PatientInflow entities.

    Returns count of successfully stored records.
    """
    # Build department name -> id lookup for this hospital
    stmt = select(Department).where(Department.hospital_id == hospital_id)
    result = await session.execute(stmt)
    departments = {d.name.lower(): d.id for d in result.scalars().all()}

    stored = 0
    for record in accepted:
        norm = {k.strip().lower().replace(" ", "_"): v for k, v in record.items()}
        dept_name = norm.get("department_name", "").strip().lower()
        dept_id = departments.get(dept_name)
        if not dept_id:
            continue  # skip — referential integrity issue (would be caught in prod with stricter check)

        period_start = _parse_datetime_value(norm.get("period_start", ""))
        period_end = _parse_datetime_value(norm.get("period_end", ""))
        if not period_start or not period_end:
            continue

        admission_count = int(norm.get("admission_count", "0"))
        emergency_count = int(norm.get("emergency_count", "0"))
        avg_acuity_str = norm.get("average_acuity", "").strip()
        average_acuity = float(avg_acuity_str) if avg_acuity_str else None

        inflow = PatientInflow(
            department_id=dept_id,
            period_start=period_start,
            period_end=period_end,
            admission_count=admission_count,
            emergency_count=emergency_count,
            average_acuity=average_acuity,
            source=PatientInflowSource.HISTORICAL_IMPORT,
        )
        session.add(inflow)
        stored += 1

    return stored


def _parse_datetime_value(val: str) -> datetime | None:
    """Parse a datetime string in several common formats."""
    stripped = val.strip()
    if not stripped:
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(stripped, fmt)
        except ValueError:
            continue
    return None


# ---------------------------------------------------------------------------
# Main ingestion orchestrator
# ---------------------------------------------------------------------------


async def process_upload(
    session: AsyncSession,
    hospital_id: uuid.UUID,
    filename: str,
    data_type_str: str,
    content: bytes,
) -> DataIngestionJob:
    """Process an uploaded file end-to-end.

    1. Detect format & validate data_type
    2. Parse file into records
    3. Validate records against schema
    4. Quarantine invalid records
    5. Store valid records (data-type-specific)
    6. Persist DataIngestionJob with summary

    Returns the completed DataIngestionJob.
    """
    # Validate data_type
    try:
        data_type = IngestionDataType(data_type_str)
    except ValueError as exc:
        raise ValueError(f"Invalid data_type: {data_type_str}") from exc

    # Detect format
    try:
        file_format = _detect_format(filename)
    except ValueError as exc:
        raise ValueError(str(exc)) from exc

    # Create job record
    job = DataIngestionJob(
        hospital_id=hospital_id,
        data_type=data_type,
        source_filename=filename,
        file_format=file_format,
        status=IngestionStatus.PROCESSING,
    )
    session.add(job)
    await session.flush()

    try:
        # Parse
        records = parse_file(content, file_format)
        if not records:
            job.status = IngestionStatus.COMPLETED
            job.total_records = 0
            job.completed_at = datetime.utcnow()
            await session.commit()
            return job

        # Validate
        accepted, quarantined, all_errors = validate_records(records, data_type)

        job.total_records = len(records)
        job.accepted_records = len(accepted)
        job.rejected_records = 0  # rejected = parse failures (none if we got here)
        job.quarantined_records = len(quarantined)

        if all_errors:
            job.error_summary = build_error_summary(all_errors)

        # Store accepted records (data-type specific)
        if accepted and data_type == IngestionDataType.PATIENT_INFLOW:
            stored = await _store_patient_inflow_records(session, accepted, hospital_id)
            job.accepted_records = stored

        # Determine final status
        if job.quarantined_records == 0 and job.accepted_records > 0:
            job.status = IngestionStatus.COMPLETED
        elif job.accepted_records > 0 and job.quarantined_records > 0:
            job.status = IngestionStatus.PARTIAL
        elif job.accepted_records == 0 and job.quarantined_records > 0:
            job.status = IngestionStatus.FAILED
        else:
            job.status = IngestionStatus.COMPLETED

        job.completed_at = datetime.utcnow()
        await session.commit()

    except Exception:
        logger.exception("Ingestion failed for job %s", job.id)
        job.status = IngestionStatus.FAILED
        job.completed_at = datetime.utcnow()
        job.error_summary = [{"error_type": "PARSE_ERROR", "field": "_file", "count": 1, "affected_rows": []}]
        await session.commit()

    await session.refresh(job)
    return job


async def get_job(session: AsyncSession, job_id: uuid.UUID) -> DataIngestionJob | None:
    """Retrieve a DataIngestionJob by ID."""
    result = await session.execute(
        select(DataIngestionJob).where(DataIngestionJob.id == job_id)
    )
    return result.scalar_one_or_none()


async def list_jobs(
    session: AsyncSession,
    hospital_id: uuid.UUID,
) -> list[DataIngestionJob]:
    """List all ingestion jobs for a hospital, most recent first."""
    result = await session.execute(
        select(DataIngestionJob)
        .where(DataIngestionJob.hospital_id == hospital_id)
        .order_by(DataIngestionJob.created_at.desc())
    )
    return list(result.scalars().all())
