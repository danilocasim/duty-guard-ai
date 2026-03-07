import enum
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import get_current_user, get_session, require_role
from src.models.audit import AuditActionType, AuditActorType, AuditLog
from src.models.doctor import Doctor
from src.models.user import User, UserRole
from src.services import auth_service

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
me_router = APIRouter(prefix="/api/v1", tags=["me"])


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    role: UserRole
    hospital_id: uuid.UUID | None = None
    doctor_id: uuid.UUID | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class MeDoctor(BaseModel):
    id: uuid.UUID
    first_name: str
    last_name: str
    email: EmailStr | None = None
    employment_type: str
    seniority_level: str
    consent_given: bool
    consent_date: datetime | None = None


class CurrentFatigue(BaseModel):
    risk_score: float | None = None
    risk_level: str | None = None
    contributing_factors: list[dict] | None = None


class UpcomingShift(BaseModel):
    shift_id: uuid.UUID
    date: str
    shift_type: str
    department: str
    start_time: str
    end_time: str


class MeUser(BaseModel):
    id: uuid.UUID
    email: str
    role: str
    hospital_id: uuid.UUID | None = None


class MeResponse(BaseModel):
    user: MeUser
    doctor: MeDoctor | None = None
    current_fatigue: CurrentFatigue | None = None
    upcoming_shifts: list[UpcomingShift] = []


class ConsentUpdateRequest(BaseModel):
    consent_given: bool


class ConsentUpdateResponse(BaseModel):
    consent_given: bool
    consent_date: datetime
    message: str


class DataRequestType(str, enum.Enum):
    ACCESS = "ACCESS"
    CORRECTION = "CORRECTION"
    OBJECTION = "OBJECTION"
    ERASURE = "ERASURE"


class DataRequestPayload(BaseModel):
    request_type: DataRequestType
    description: str


class DataRequestResponse(BaseModel):
    request_id: uuid.UUID
    request_type: DataRequestType
    status: str
    submitted_at: datetime
    message: str


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, session: AsyncSession = Depends(get_session)) -> TokenResponse:
    existing = await auth_service.get_user_by_email(session, payload.email)
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")
    user = await auth_service.create_user(
        session,
        email=payload.email,
        password=payload.password,
        role=payload.role,
        hospital_id=payload.hospital_id,
        doctor_id=payload.doctor_id,
    )
    token = auth_service.create_access_token(auth_service.token_subject_from_user(user))
    return TokenResponse(access_token=token)


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest, session: AsyncSession = Depends(get_session)) -> TokenResponse:
    user = await auth_service.authenticate_user(session, payload.email, payload.password)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    token = auth_service.create_access_token(auth_service.token_subject_from_user(user))
    return TokenResponse(access_token=token)


@me_router.get("/me", response_model=MeResponse)
async def get_me(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> MeResponse:
    me_user = MeUser(id=user.id, email=user.email, role=user.role.value, hospital_id=user.hospital_id)

    if not user.doctor_id:
        return MeResponse(user=me_user, doctor=None, current_fatigue=None, upcoming_shifts=[])

    result = await session.execute(select(Doctor).where(Doctor.id == user.doctor_id))
    doctor = result.scalar_one_or_none()
    if not doctor:
        return MeResponse(user=me_user, doctor=None, current_fatigue=None, upcoming_shifts=[])

    return MeResponse(
        user=me_user,
        doctor=MeDoctor(
            id=doctor.id,
            first_name=doctor.first_name,
            last_name=doctor.last_name,
            email=doctor.email,
            employment_type=doctor.employment_type.value,
            seniority_level=doctor.seniority_level.value,
            consent_given=doctor.consent_given,
            consent_date=doctor.consent_date,
        ),
        current_fatigue=None,
        upcoming_shifts=[],
    )


@me_router.put("/me/consent", response_model=ConsentUpdateResponse)
async def update_consent(
    payload: ConsentUpdateRequest,
    user: User = Depends(require_role("DOCTOR")),
    session: AsyncSession = Depends(get_session),
) -> ConsentUpdateResponse:
    if not user.doctor_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor profile not linked")
    doctor = await session.get(Doctor, user.doctor_id)
    if not doctor:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor not found")

    doctor.consent_given = payload.consent_given
    doctor.consent_date = datetime.utcnow()

    audit_entry = AuditLog(
        action_type=AuditActionType.CONFIG_CHANGED,
        actor_id=str(user.id),
        actor_type=AuditActorType.DOCTOR,
        resource_type="doctor",
        resource_id=doctor.id,
        details={"consent_given": payload.consent_given, "consent_date": doctor.consent_date.isoformat()},
    )
    session.add(audit_entry)
    await session.commit()

    return ConsentUpdateResponse(
        consent_given=doctor.consent_given,
        consent_date=doctor.consent_date,
        message="Your consent for AI-based fatigue monitoring has been updated.",
    )


@me_router.post("/me/data-request", response_model=DataRequestResponse, status_code=status.HTTP_201_CREATED)
async def submit_data_request(
    payload: DataRequestPayload,
    user: User = Depends(require_role("DOCTOR")),
    session: AsyncSession = Depends(get_session),
) -> DataRequestResponse:
    request_id = uuid.uuid4()
    submitted_at = datetime.utcnow()

    audit_entry = AuditLog(
        action_type=AuditActionType.CONFIG_CHANGED,
        actor_id=str(user.id),
        actor_type=AuditActorType.DOCTOR,
        resource_type="data_request",
        resource_id=request_id,
        details={
            "request_type": payload.request_type.value,
            "description": payload.description,
            "submitted_at": submitted_at.isoformat(),
        },
    )
    session.add(audit_entry)
    await session.commit()

    return DataRequestResponse(
        request_id=request_id,
        request_type=payload.request_type,
        status="PENDING",
        submitted_at=submitted_at,
        message="Your request has been logged. An administrator will process it within 30 days per DPA RA 10173.",
    )
