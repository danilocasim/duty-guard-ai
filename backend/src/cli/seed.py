"""CLI seed command for DutyGuard sample data (T022, T077).

Provides comprehensive sample data:
  --sample-data     1 hospital, 5 departments, 5 specializations, 20 doctors
  --default-rules   Standard Philippine-aligned compliance rules
  --roster          6 months of historical shift roster data
"""

import argparse
import asyncio
import random
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

from src.models import async_session_maker
from src.models.compliance import (
    ComplianceRule,
    RuleType,
    Severity,
    ThresholdUnit,
)
from src.models.department import Department
from src.models.doctor import Doctor, EmploymentType, SeniorityLevel
from src.models.doctor_join_tables import doctor_departments, doctor_specializations
from src.models.hospital import Hospital
from src.models.schedule import ComplianceStatus, GeneratedBy, Schedule, ScheduleStatus
from src.models.shift import AssignmentSource, Shift, ShiftAssignment, ShiftType
from src.models.specialization import Specialization

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_TZ = timezone(timedelta(hours=8))  # Asia/Manila = UTC+8

_DOCTOR_DATA: list[dict] = [
    {"first": "Ana", "last": "Garcia", "emp": "FULL_TIME", "senior": "ATTENDING", "hire": date(2017, 3, 1)},
    {"first": "Luis", "last": "Santos", "emp": "FULL_TIME", "senior": "ATTENDING", "hire": date(2016, 8, 15)},
    {"first": "Mia", "last": "Reyes", "emp": "FULL_TIME", "senior": "FELLOW", "hire": date(2020, 1, 10)},
    {"first": "Carlo", "last": "Dela Cruz", "emp": "FULL_TIME", "senior": "RESIDENT", "hire": date(2021, 6, 1)},
    {"first": "Sofia", "last": "Ramos", "emp": "FULL_TIME", "senior": "ATTENDING", "hire": date(2015, 11, 20)},
    {"first": "Marco", "last": "Tan", "emp": "FULL_TIME", "senior": "RESIDENT", "hire": date(2022, 1, 5)},
    {"first": "Isabella", "last": "Lim", "emp": "PART_TIME", "senior": "FELLOW", "hire": date(2019, 4, 12)},
    {"first": "Gabriel", "last": "Navarro", "emp": "FULL_TIME", "senior": "ATTENDING", "hire": date(2014, 7, 1)},
    {"first": "Camille", "last": "Mendoza", "emp": "FULL_TIME", "senior": "RESIDENT", "hire": date(2023, 1, 15)},
    {"first": "Rafael", "last": "Aquino", "emp": "FULL_TIME", "senior": "FELLOW", "hire": date(2020, 9, 1)},
    {"first": "Patricia", "last": "Bautista", "emp": "FULL_TIME", "senior": "ATTENDING", "hire": date(2018, 2, 14)},
    {"first": "Diego", "last": "Villanueva", "emp": "FULL_TIME", "senior": "RESIDENT", "hire": date(2022, 7, 1)},
    {"first": "Elena", "last": "Cruz", "emp": "PART_TIME", "senior": "ATTENDING", "hire": date(2016, 5, 20)},
    {"first": "Antonio", "last": "Fernandez", "emp": "FULL_TIME", "senior": "FELLOW", "hire": date(2021, 3, 10)},
    {"first": "Julia", "last": "Torres", "emp": "FULL_TIME", "senior": "RESIDENT", "hire": date(2023, 6, 1)},
    {"first": "Miguel", "last": "Gonzales", "emp": "FULL_TIME", "senior": "ATTENDING", "hire": date(2013, 12, 1)},
    {"first": "Rosa", "last": "Diaz", "emp": "FULL_TIME", "senior": "RESIDENT", "hire": date(2022, 11, 15)},
    {"first": "Fernando", "last": "Lopez", "emp": "FULL_TIME", "senior": "FELLOW", "hire": date(2019, 8, 1)},
    {"first": "Clara", "last": "Aguilar", "emp": "PART_TIME", "senior": "ATTENDING", "hire": date(2017, 10, 5)},
    {"first": "Andres", "last": "Pascual", "emp": "FULL_TIME", "senior": "RESIDENT", "hire": date(2023, 2, 1)},
]

# Department → doctor indices (0-based)
_DEPT_ASSIGNMENTS: dict[str, list[int]] = {
    "Emergency": [0, 1, 3, 5, 8, 12, 16],
    "Pediatrics": [2, 6, 9, 14],
    "Surgery": [4, 7, 10, 15],
    "Internal Medicine": [11, 13, 17, 19],
    "Obstetrics": [18],
}

# Specialization → doctor indices
_SPEC_ASSIGNMENTS: dict[str, list[int]] = {
    "Emergency Medicine": [0, 1, 3, 5, 8, 16],
    "Pediatrics": [2, 6, 9, 14],
    "General Surgery": [4, 7, 10, 15],
    "Internal Medicine": [11, 13, 17, 19],
    "Obstetrics & Gynecology": [12, 18],
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _shift_times(day: date, shift_type: ShiftType) -> tuple[datetime, datetime]:
    """Return (start, end) datetimes for a given shift type on a date."""
    if shift_type == ShiftType.DAY:
        start = datetime(day.year, day.month, day.day, 7, 0, tzinfo=_TZ)
        end = datetime(day.year, day.month, day.day, 15, 0, tzinfo=_TZ)
    elif shift_type == ShiftType.EVENING:
        start = datetime(day.year, day.month, day.day, 15, 0, tzinfo=_TZ)
        end = datetime(day.year, day.month, day.day, 23, 0, tzinfo=_TZ)
    elif shift_type == ShiftType.NIGHT:
        start = datetime(day.year, day.month, day.day, 23, 0, tzinfo=_TZ)
        next_day = day + timedelta(days=1)
        end = datetime(next_day.year, next_day.month, next_day.day, 7, 0, tzinfo=_TZ)
    else:  # EXTENDED
        start = datetime(day.year, day.month, day.day, 7, 0, tzinfo=_TZ)
        end = datetime(day.year, day.month, day.day, 19, 0, tzinfo=_TZ)
    return start, end


# ---------------------------------------------------------------------------
# Seed: Sample Data (20 doctors, 5 departments, 5 specializations)
# ---------------------------------------------------------------------------


async def seed_sample_data() -> None:
    """Seed 1 hospital, 5 departments, 5 specializations, 20 doctors."""
    async with async_session_maker() as session:
        existing = await session.execute(select(Hospital))
        if existing.scalars().first():
            print("Sample data already exists. Skipping.")
            return

        hospital = Hospital(
            name="Metro General Hospital",
            location="Manila, NCR",
            timezone="Asia/Manila",
        )
        session.add(hospital)
        await session.flush()

        # Departments
        dept_names = ["Emergency", "Pediatrics", "Surgery", "Internal Medicine", "Obstetrics"]
        min_staff = [3, 2, 2, 2, 1]
        departments = [
            Department(hospital_id=hospital.id, name=name, min_staff_per_shift=ms)
            for name, ms in zip(dept_names, min_staff, strict=True)
        ]
        session.add_all(departments)

        # Specializations
        spec_names = [
            "Emergency Medicine",
            "Pediatrics",
            "General Surgery",
            "Internal Medicine",
            "Obstetrics & Gynecology",
        ]
        specializations = [Specialization(name=name) for name in spec_names]
        session.add_all(specializations)
        await session.flush()

        # Doctors
        doctors: list[Doctor] = []
        for idx, d in enumerate(_DOCTOR_DATA):
            doctors.append(
                Doctor(
                    hospital_id=hospital.id,
                    employee_id=f"EMP-{1001 + idx}",
                    first_name=d["first"],
                    last_name=d["last"],
                    email=f"{d['first'].lower()}.{d['last'].lower()}@hospital.ph",
                    employment_type=EmploymentType(d["emp"]),
                    seniority_level=SeniorityLevel(d["senior"]),
                    hire_date=d["hire"],
                    consent_given=True,
                )
            )
        session.add_all(doctors)
        await session.flush()

        # Doctor → Department associations
        dept_assoc_rows = []
        for dept_name, doc_indices in _DEPT_ASSIGNMENTS.items():
            dept_obj = departments[dept_names.index(dept_name)]
            for di in doc_indices:
                dept_assoc_rows.append(
                    {"doctor_id": doctors[di].id, "department_id": dept_obj.id, "is_primary": True}
                )
        await session.execute(doctor_departments.insert().values(dept_assoc_rows))

        # Doctor → Specialization associations
        spec_assoc_rows = []
        for spec_name, doc_indices in _SPEC_ASSIGNMENTS.items():
            spec_obj = specializations[spec_names.index(spec_name)]
            for di in doc_indices:
                spec_assoc_rows.append(
                    {"doctor_id": doctors[di].id, "specialization_id": spec_obj.id}
                )
        await session.execute(doctor_specializations.insert().values(spec_assoc_rows))

        await session.commit()
        print(f"Sample data seeded: 1 hospital, {len(departments)} departments, "
              f"{len(specializations)} specializations, {len(doctors)} doctors.")


# ---------------------------------------------------------------------------
# Seed: Default Compliance Rules
# ---------------------------------------------------------------------------


async def seed_default_rules() -> None:
    """Seed standard Philippine labour-aligned compliance rules."""
    async with async_session_maker() as session:
        # Need a hospital to attach rules to
        result = await session.execute(select(Hospital).limit(1))
        hospital = result.scalars().first()
        if not hospital:
            print("No hospital found. Run --sample-data first.")
            return

        # Check if rules already exist
        existing = await session.execute(
            select(ComplianceRule).where(ComplianceRule.hospital_id == hospital.id).limit(1)
        )
        if existing.scalars().first():
            print("Compliance rules already exist. Skipping.")
            return

        rules = [
            ComplianceRule(
                hospital_id=hospital.id,
                rule_type=RuleType.MAX_CONSECUTIVE_HOURS,
                threshold_value=24.0,
                threshold_unit=ThresholdUnit.HOURS,
                period_days=None,
                severity=Severity.CRITICAL,
                description="Maximum 24 consecutive duty hours per shift",
            ),
            ComplianceRule(
                hospital_id=hospital.id,
                rule_type=RuleType.MIN_REST_BETWEEN_SHIFTS,
                threshold_value=10.0,
                threshold_unit=ThresholdUnit.HOURS,
                period_days=None,
                severity=Severity.CRITICAL,
                description="Minimum 10 hours rest between consecutive shifts",
            ),
            ComplianceRule(
                hospital_id=hospital.id,
                rule_type=RuleType.MAX_WEEKLY_HOURS,
                threshold_value=80.0,
                threshold_unit=ThresholdUnit.HOURS,
                period_days=7,
                severity=Severity.WARNING,
                description="Maximum 80 duty hours per 7-day period",
            ),
            ComplianceRule(
                hospital_id=hospital.id,
                rule_type=RuleType.MAX_CONSECUTIVE_DAYS,
                threshold_value=6.0,
                threshold_unit=ThresholdUnit.DAYS,
                period_days=None,
                severity=Severity.WARNING,
                description="Maximum 6 consecutive working days without a day off",
            ),
            ComplianceRule(
                hospital_id=hospital.id,
                rule_type=RuleType.MIN_DAYS_OFF_PER_PERIOD,
                threshold_value=4.0,
                threshold_unit=ThresholdUnit.COUNT,
                period_days=28,
                severity=Severity.INFO,
                description="Minimum 4 days off per 28-day period",
            ),
        ]
        session.add_all(rules)
        await session.commit()
        print(f"Default compliance rules seeded: {len(rules)} rules for {hospital.name}.")


# ---------------------------------------------------------------------------
# Seed: 6-Month Historical Roster
# ---------------------------------------------------------------------------


async def seed_roster() -> None:
    """Generate 6 months of historical shift schedules with assignments."""
    async with async_session_maker() as session:
        # Load hospital
        result = await session.execute(select(Hospital).limit(1))
        hospital = result.scalars().first()
        if not hospital:
            print("No hospital found. Run --sample-data first.")
            return

        # Check if schedules already exist
        existing = await session.execute(
            select(Schedule).where(Schedule.hospital_id == hospital.id).limit(1)
        )
        if existing.scalars().first():
            print("Roster data already exists. Skipping.")
            return

        # Load departments and doctors
        dept_result = await session.execute(
            select(Department).where(Department.hospital_id == hospital.id)
        )
        departments = list(dept_result.scalars().all())

        doc_result = await session.execute(
            select(Doctor).where(Doctor.hospital_id == hospital.id)
        )
        all_doctors = list(doc_result.scalars().all())

        if not departments or not all_doctors:
            print("No departments/doctors found. Run --sample-data first.")
            return

        # Build department → doctor mapping from join table
        dept_doc_map: dict[str, list[Doctor]] = {d.id.hex: [] for d in departments}
        dd_result = await session.execute(
            select(doctor_departments.c.doctor_id, doctor_departments.c.department_id)
        )
        dd_rows = dd_result.all()
        doc_by_id = {d.id: d for d in all_doctors}
        for row in dd_rows:
            did_hex = row.department_id.hex if hasattr(row.department_id, "hex") else str(row.department_id).replace("-", "")
            if did_hex in dept_doc_map and row.doctor_id in doc_by_id:
                dept_doc_map[did_hex].append(doc_by_id[row.doctor_id])

        # Generate 6 months of 14-day schedules using bulk inserts
        today = date.today()
        roster_start = today - timedelta(days=180)
        period_start = roster_start

        rng = random.Random(42)  # deterministic seed
        schedule_count = 0
        shift_count = 0
        assignment_count = 0

        while period_start < today:
            period_end = min(period_start + timedelta(days=14), today)
            if period_end <= period_start:
                break

            schedule = Schedule(
                hospital_id=hospital.id,
                period_start=period_start,
                period_end=period_end,
                status=ScheduleStatus.ARCHIVED,
                compliance_status=ComplianceStatus.COMPLIANT,
                aggregate_fatigue_score=rng.uniform(25.0, 55.0),
                generated_by=GeneratedBy.AI_OPTIMIZED,
                solver_duration_ms=rng.randint(500, 5000),
            )
            session.add(schedule)
            await session.flush()  # get schedule.id
            schedule_count += 1

            # Collect all shifts and assignments for this schedule period
            import uuid as uuid_mod

            shift_rows: list[dict] = []
            assignment_rows: list[dict] = []

            current_day = period_start
            while current_day < period_end:
                for dept in departments:
                    dept_hex = dept.id.hex
                    dept_doctors = dept_doc_map.get(dept_hex, [])
                    if not dept_doctors:
                        continue

                    for st in [ShiftType.DAY, ShiftType.EVENING, ShiftType.NIGHT]:
                        start_t, end_t = _shift_times(current_day, st)
                        shift_id = uuid_mod.uuid4()
                        shift_rows.append({
                            "id": shift_id,
                            "schedule_id": schedule.id,
                            "department_id": dept.id,
                            "shift_type": st,
                            "start_time": start_t,
                            "end_time": end_t,
                            "is_holiday": False,
                        })
                        shift_count += 1

                        n_assign = min(dept.min_staff_per_shift, len(dept_doctors))
                        assigned_docs = rng.sample(dept_doctors, n_assign)
                        for doc in assigned_docs:
                            assignment_rows.append({
                                "id": uuid_mod.uuid4(),
                                "shift_id": shift_id,
                                "doctor_id": doc.id,
                                "assignment_source": AssignmentSource.AI_OPTIMIZED,
                                "fatigue_score_at_assignment": round(rng.uniform(10.0, 70.0), 2),
                            })
                            assignment_count += 1

                current_day += timedelta(days=1)

            # Bulk insert shifts then assignments
            if shift_rows:
                await session.execute(Shift.__table__.insert(), shift_rows)
            if assignment_rows:
                await session.execute(ShiftAssignment.__table__.insert(), assignment_rows)

            await session.commit()
            print(f"  Schedule {schedule_count}: {period_start} to {period_end} "
                  f"({len(shift_rows)} shifts, {len(assignment_rows)} assignments)")

            period_start = period_end

        print(
            f"Roster seeded: {schedule_count} schedules, {shift_count} shifts, "
            f"{assignment_count} assignments over 6 months."
        )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


async def main() -> None:
    parser = argparse.ArgumentParser(description="Seed DutyGuard foundational data")
    parser.add_argument("--sample-data", action="store_true", help="Seed sample hospital data (20 doctors)")
    parser.add_argument("--default-rules", action="store_true", help="Seed default compliance rules")
    parser.add_argument("--roster", action="store_true", help="Seed 6 months of historical roster data")
    parser.add_argument("--all", action="store_true", help="Seed everything (sample-data + default-rules + roster)")
    args = parser.parse_args()

    run_all = args.all

    if args.sample_data or run_all:
        await seed_sample_data()
    if args.default_rules or run_all:
        await seed_default_rules()
    if args.roster or run_all:
        await seed_roster()

    if not (args.sample_data or args.default_rules or args.roster or run_all):
        parser.print_help()


if __name__ == "__main__":
    asyncio.run(main())
