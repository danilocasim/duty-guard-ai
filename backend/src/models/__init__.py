from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from src.config import get_settings


class Base(DeclarativeBase):
    pass


_settings = get_settings()
engine = create_async_engine(_settings.database_url, echo=False)
async_session_maker = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

from src.models.alert import Alert  # noqa: E402
from src.models.audit import AuditLog  # noqa: E402
from src.models.compliance import ComplianceRule  # noqa: E402
from src.models.department import Department  # noqa: E402
from src.models.doctor import Doctor  # noqa: E402
from src.models.doctor_join_tables import doctor_departments, doctor_specializations  # noqa: E402
from src.models.emergency_override import EmergencyOverride  # noqa: E402, F401
from src.models.fatigue import FatigueAssessment  # noqa: E402
from src.models.hospital import Hospital  # noqa: E402
from src.models.ingestion import DataIngestionJob, PatientInflow  # noqa: E402
from src.models.schedule import Absence, Schedule, ShiftSwapRequest  # noqa: E402
from src.models.shift import Shift, ShiftAssignment  # noqa: E402
from src.models.specialization import Specialization  # noqa: E402
from src.models.user import User  # noqa: E402

__all__ = [
    "Absence",
    "Alert",
    "AuditLog",
    "Base",
    "ComplianceRule",
    "DataIngestionJob",
    "Department",
    "Doctor",
    "FatigueAssessment",
    "Hospital",
    "PatientInflow",
    "Schedule",
    "Shift",
    "ShiftAssignment",
    "ShiftSwapRequest",
    "Specialization",
    "User",
    "async_session_maker",
    "doctor_departments",
    "doctor_specializations",
    "engine",
]
