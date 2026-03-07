"""ComplianceRule model — configurable duty-hour / rest-hour policies (T046)."""

import enum
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.models import Base

# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class RuleType(str, enum.Enum):
    MAX_CONSECUTIVE_HOURS = "MAX_CONSECUTIVE_HOURS"
    MIN_REST_BETWEEN_SHIFTS = "MIN_REST_BETWEEN_SHIFTS"
    MAX_WEEKLY_HOURS = "MAX_WEEKLY_HOURS"
    MAX_CONSECUTIVE_DAYS = "MAX_CONSECUTIVE_DAYS"
    MIN_DAYS_OFF_PER_PERIOD = "MIN_DAYS_OFF_PER_PERIOD"


class ThresholdUnit(str, enum.Enum):
    HOURS = "HOURS"
    DAYS = "DAYS"
    COUNT = "COUNT"


class Severity(str, enum.Enum):
    CRITICAL = "CRITICAL"
    WARNING = "WARNING"
    INFO = "INFO"


# ---------------------------------------------------------------------------
# ComplianceRule model
# ---------------------------------------------------------------------------


class ComplianceRule(Base):
    __tablename__ = "compliance_rules"
    __table_args__ = (
        CheckConstraint("threshold_value > 0", name="ck_compliance_rules_threshold_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("hospitals.id", ondelete="CASCADE"),
        nullable=False,
    )
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
    )
    rule_type: Mapped[RuleType] = mapped_column(nullable=False)
    threshold_value: Mapped[float] = mapped_column(Float, nullable=False)
    threshold_unit: Mapped[ThresholdUnit] = mapped_column(nullable=False)
    period_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    severity: Mapped[Severity] = mapped_column(nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    description: Mapped[str] = mapped_column(String(500), nullable=False)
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
