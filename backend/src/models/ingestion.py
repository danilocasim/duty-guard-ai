"""Data ingestion models — DataIngestionJob and PatientInflow (T065, T066)."""

import enum
import uuid

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.models import Base

# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class IngestionDataType(str, enum.Enum):
    HISTORICAL_ROSTER = "HISTORICAL_ROSTER"
    PATIENT_INFLOW = "PATIENT_INFLOW"
    REST_COMPLIANCE = "REST_COMPLIANCE"
    SHIFT_SWAPS = "SHIFT_SWAPS"
    ABSENCES = "ABSENCES"


class FileFormat(str, enum.Enum):
    CSV = "CSV"
    XLSX = "XLSX"
    JSON = "JSON"


class IngestionStatus(str, enum.Enum):
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    PARTIAL = "PARTIAL"


class PatientInflowSource(str, enum.Enum):
    HISTORICAL_IMPORT = "HISTORICAL_IMPORT"
    REAL_TIME_FEED = "REAL_TIME_FEED"


# ---------------------------------------------------------------------------
# DataIngestionJob model (T065)
# ---------------------------------------------------------------------------


class DataIngestionJob(Base):
    __tablename__ = "data_ingestion_jobs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("hospitals.id", ondelete="CASCADE"),
        nullable=False,
    )
    data_type: Mapped[IngestionDataType] = mapped_column(nullable=False)
    source_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_format: Mapped[FileFormat] = mapped_column(nullable=False)
    status: Mapped[IngestionStatus] = mapped_column(
        nullable=False, default=IngestionStatus.PROCESSING
    )

    total_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    accepted_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rejected_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quarantined_records: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )

    error_summary: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    started_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    completed_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


# ---------------------------------------------------------------------------
# PatientInflow model (T066)
# ---------------------------------------------------------------------------


class PatientInflow(Base):
    __tablename__ = "patient_inflows"
    __table_args__ = (
        Index(
            "ix_patient_inflows_dept_period",
            "department_id",
            "period_start",
            postgresql_using="btree",
        ),
        CheckConstraint("admission_count >= 0", name="ck_admission_count_gte_0"),
        CheckConstraint("emergency_count >= 0", name="ck_emergency_count_gte_0"),
        CheckConstraint(
            "average_acuity IS NULL OR (average_acuity >= 1.0 AND average_acuity <= 5.0)",
            name="ck_average_acuity_range",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    department_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("departments.id", ondelete="CASCADE"),
        nullable=False,
    )
    period_start: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    period_end: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    admission_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    emergency_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    average_acuity: Mapped[float | None] = mapped_column(Float, nullable=True)
    source: Mapped[PatientInflowSource] = mapped_column(nullable=False)
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
