import enum
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.models import Base

# ---------------------------------------------------------------------------
# Schedule enums
# ---------------------------------------------------------------------------


class ScheduleStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    ACTIVE = "ACTIVE"
    ARCHIVED = "ARCHIVED"


class ComplianceStatus(str, enum.Enum):
    PENDING = "PENDING"
    COMPLIANT = "COMPLIANT"
    VIOLATIONS_FOUND = "VIOLATIONS_FOUND"


class GeneratedBy(str, enum.Enum):
    AI_OPTIMIZED = "AI_OPTIMIZED"
    MANUAL = "MANUAL"
    AI_ASSISTED = "AI_ASSISTED"


# ---------------------------------------------------------------------------
# ShiftSwapRequest enums
# ---------------------------------------------------------------------------


class SwapRequestStatus(str, enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


# ---------------------------------------------------------------------------
# Absence enums
# ---------------------------------------------------------------------------


class AbsenceType(str, enum.Enum):
    VACATION = "VACATION"
    SICK_LEAVE = "SICK_LEAVE"
    CONFERENCE = "CONFERENCE"
    PERSONAL = "PERSONAL"
    EMERGENCY = "EMERGENCY"


# ---------------------------------------------------------------------------
# Schedule model  (T035)
# ---------------------------------------------------------------------------


class Schedule(Base):
    __tablename__ = "schedules"
    __table_args__ = (
        CheckConstraint("period_end > period_start", name="ck_schedules_period_range"),
        CheckConstraint(
            "period_end - period_start <= 28",
            name="ck_schedules_max_period_28d",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("hospitals.id", ondelete="CASCADE"),
        nullable=False,
    )
    period_start: Mapped[Date] = mapped_column(Date, nullable=False)
    period_end: Mapped[Date] = mapped_column(Date, nullable=False)
    status: Mapped[ScheduleStatus] = mapped_column(
        nullable=False,
        default=ScheduleStatus.DRAFT,
        server_default=text("'DRAFT'"),
    )
    compliance_status: Mapped[ComplianceStatus] = mapped_column(
        nullable=False,
        default=ComplianceStatus.PENDING,
        server_default=text("'PENDING'"),
    )
    aggregate_fatigue_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    generated_by: Mapped[GeneratedBy] = mapped_column(nullable=False)
    solver_duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


# ---------------------------------------------------------------------------
# ShiftSwapRequest model  (T038)
# ---------------------------------------------------------------------------


class ShiftSwapRequest(Base):
    __tablename__ = "shift_swap_requests"
    __table_args__ = (
        CheckConstraint(
            "requesting_doctor_id != target_doctor_id",
            name="ck_swap_different_doctors",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    requesting_doctor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("doctors.id", ondelete="CASCADE"),
        nullable=False,
    )
    target_doctor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("doctors.id", ondelete="CASCADE"),
        nullable=False,
    )
    original_shift_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("shifts.id", ondelete="CASCADE"),
        nullable=False,
    )
    target_shift_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("shifts.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[SwapRequestStatus] = mapped_column(
        nullable=False,
        default=SwapRequestStatus.PENDING,
        server_default=text("'PENDING'"),
    )
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    compliance_check_passed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    fatigue_impact: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


# ---------------------------------------------------------------------------
# Absence model  (T039)
# ---------------------------------------------------------------------------


class Absence(Base):
    __tablename__ = "absences"
    __table_args__ = (CheckConstraint("end_date >= start_date", name="ck_absences_date_range"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    doctor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("doctors.id", ondelete="CASCADE"),
        nullable=False,
    )
    absence_type: Mapped[AbsenceType] = mapped_column(nullable=False)
    start_date: Mapped[Date] = mapped_column(Date, nullable=False)
    end_date: Mapped[Date] = mapped_column(Date, nullable=False)
    is_approved: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
