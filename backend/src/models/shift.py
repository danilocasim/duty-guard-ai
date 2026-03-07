import enum
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.models import Base

# ---------------------------------------------------------------------------
# Shift enums
# ---------------------------------------------------------------------------


class ShiftType(str, enum.Enum):
    DAY = "DAY"
    EVENING = "EVENING"
    NIGHT = "NIGHT"
    EXTENDED = "EXTENDED"


# ---------------------------------------------------------------------------
# ShiftAssignment enums
# ---------------------------------------------------------------------------


class AssignmentSource(str, enum.Enum):
    AI_OPTIMIZED = "AI_OPTIMIZED"
    MANUAL = "MANUAL"
    SWAP = "SWAP"


# ---------------------------------------------------------------------------
# Shift model  (T036)
# ---------------------------------------------------------------------------


class Shift(Base):
    __tablename__ = "shifts"
    __table_args__ = (
        CheckConstraint("end_time > start_time", name="ck_shifts_time_range"),
        CheckConstraint(
            "EXTRACT(EPOCH FROM (end_time - start_time)) <= 86400",
            name="ck_shifts_max_24h",
        ),
        Index("ix_shifts_schedule_start", "schedule_id", "start_time"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    schedule_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("schedules.id", ondelete="CASCADE"),
        nullable=False,
    )
    department_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("departments.id", ondelete="CASCADE"),
        nullable=False,
    )
    required_specialization_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("specializations.id", ondelete="SET NULL"),
        nullable=True,
    )
    shift_type: Mapped[ShiftType] = mapped_column(nullable=False)
    start_time: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_time: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_holiday: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


# ---------------------------------------------------------------------------
# ShiftAssignment model  (T037)
# ---------------------------------------------------------------------------


class ShiftAssignment(Base):
    __tablename__ = "shift_assignments"
    __table_args__ = (
        UniqueConstraint("shift_id", "doctor_id", name="uq_shift_assignment"),
        Index("ix_shift_assignment_doctor", "doctor_id", "shift_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    shift_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("shifts.id", ondelete="CASCADE"),
        nullable=False,
    )
    doctor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("doctors.id", ondelete="CASCADE"),
        nullable=False,
    )
    assignment_source: Mapped[AssignmentSource] = mapped_column(nullable=False)
    fatigue_score_at_assignment: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
