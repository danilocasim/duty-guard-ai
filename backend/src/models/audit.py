import enum
import uuid

from sqlalchemy import DateTime, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.models import Base


class AuditActionType(str, enum.Enum):
    SCHEDULE_GENERATED = "SCHEDULE_GENERATED"
    SCHEDULE_PUBLISHED = "SCHEDULE_PUBLISHED"
    ALERT_CREATED = "ALERT_CREATED"
    ALERT_ACKNOWLEDGED = "ALERT_ACKNOWLEDGED"
    ASSIGNMENT_CHANGED = "ASSIGNMENT_CHANGED"
    DATA_INGESTED = "DATA_INGESTED"
    MODEL_PREDICTION = "MODEL_PREDICTION"
    COMPLIANCE_CHECK = "COMPLIANCE_CHECK"
    LOGIN = "LOGIN"
    CONFIG_CHANGED = "CONFIG_CHANGED"


class AuditActorType(str, enum.Enum):
    ADMIN = "ADMIN"
    IT_STAFF = "IT_STAFF"
    SYSTEM = "SYSTEM"
    DOCTOR = "DOCTOR"


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    action_type: Mapped[AuditActionType] = mapped_column(nullable=False)
    actor_id: Mapped[str] = mapped_column(String(100), nullable=False)
    actor_type: Mapped[AuditActorType] = mapped_column(nullable=False)
    resource_type: Mapped[str] = mapped_column(String(50), nullable=False)
    resource_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    details: Mapped[dict] = mapped_column(JSONB, nullable=False)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
