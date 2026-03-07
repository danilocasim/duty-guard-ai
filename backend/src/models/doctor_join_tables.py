
from sqlalchemy import Boolean, Column, ForeignKey, Table, text
from sqlalchemy.dialects.postgresql import UUID

from src.models import Base

doctor_specializations = Table(
    "doctor_specializations",
    Base.metadata,
    Column("doctor_id", UUID(as_uuid=True), ForeignKey("doctors.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "specialization_id",
        UUID(as_uuid=True),
        ForeignKey("specializations.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


doctor_departments = Table(
    "doctor_departments",
    Base.metadata,
    Column("doctor_id", UUID(as_uuid=True), ForeignKey("doctors.id", ondelete="CASCADE"), primary_key=True),
    Column("department_id", UUID(as_uuid=True), ForeignKey("departments.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "is_primary",
        Boolean,
        nullable=False,
        server_default=text("false"),
    ),
)
