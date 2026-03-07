"""schedule optimization tables

Revision ID: 20260307_0003
Revises: 20260307_0002
Create Date: 2026-03-07 00:03:00.000000

Creates: schedules, shifts, shift_assignments, shift_swap_requests, absences
Also adds the deferred FK from fatigue_assessments.schedule_id → schedules.id
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "20260307_0003"
down_revision = "20260307_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- Enum types ---
    schedule_status = postgresql.ENUM(
        "DRAFT", "PUBLISHED", "ACTIVE", "ARCHIVED",
        name="schedulestatus", create_type=False,
    )
    op.execute("CREATE TYPE schedulestatus AS ENUM ('DRAFT','PUBLISHED','ACTIVE','ARCHIVED')")

    compliance_status = postgresql.ENUM(
        "PENDING", "COMPLIANT", "VIOLATIONS_FOUND",
        name="compliancestatus", create_type=False,
    )
    op.execute("CREATE TYPE compliancestatus AS ENUM ('PENDING','COMPLIANT','VIOLATIONS_FOUND')")

    generated_by = postgresql.ENUM(
        "AI_OPTIMIZED", "MANUAL", "AI_ASSISTED",
        name="generatedby", create_type=False,
    )
    op.execute("CREATE TYPE generatedby AS ENUM ('AI_OPTIMIZED','MANUAL','AI_ASSISTED')")

    shift_type = postgresql.ENUM(
        "DAY", "EVENING", "NIGHT", "EXTENDED",
        name="shifttype", create_type=False,
    )
    op.execute("CREATE TYPE shifttype AS ENUM ('DAY','EVENING','NIGHT','EXTENDED')")

    assignment_source = postgresql.ENUM(
        "AI_OPTIMIZED", "MANUAL", "SWAP",
        name="assignmentsource", create_type=False,
    )
    op.execute("CREATE TYPE assignmentsource AS ENUM ('AI_OPTIMIZED','MANUAL','SWAP')")

    swap_status = postgresql.ENUM(
        "PENDING", "APPROVED", "REJECTED", "CANCELLED",
        name="swaprequeststatus", create_type=False,
    )
    op.execute("CREATE TYPE swaprequeststatus AS ENUM ('PENDING','APPROVED','REJECTED','CANCELLED')")

    absence_type = postgresql.ENUM(
        "VACATION", "SICK_LEAVE", "CONFERENCE", "PERSONAL", "EMERGENCY",
        name="absencetype", create_type=False,
    )
    op.execute("CREATE TYPE absencetype AS ENUM ('VACATION','SICK_LEAVE','CONFERENCE','PERSONAL','EMERGENCY')")

    # --- schedules ---
    op.create_table(
        "schedules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("hospital_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("status", schedule_status, nullable=False, server_default=sa.text("'DRAFT'")),
        sa.Column("compliance_status", compliance_status, nullable=False, server_default=sa.text("'PENDING'")),
        sa.Column("aggregate_fatigue_score", sa.Float(), nullable=True),
        sa.Column("generated_by", generated_by, nullable=False),
        sa.Column("solver_duration_ms", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospitals.id"], ondelete="CASCADE"),
        sa.CheckConstraint("period_end > period_start", name="ck_schedules_period_range"),
        sa.CheckConstraint("period_end - period_start <= 28", name="ck_schedules_max_period_28d"),
    )

    # --- shifts ---
    op.create_table(
        "shifts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("schedule_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("required_specialization_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("shift_type", shift_type, nullable=False),
        sa.Column("start_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_holiday", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["schedule_id"], ["schedules.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["required_specialization_id"], ["specializations.id"], ondelete="SET NULL"),
        sa.CheckConstraint("end_time > start_time", name="ck_shifts_time_range"),
        sa.CheckConstraint("EXTRACT(EPOCH FROM (end_time - start_time)) <= 86400", name="ck_shifts_max_24h"),
    )
    op.create_index("ix_shifts_schedule_start", "shifts", ["schedule_id", "start_time"])

    # --- shift_assignments ---
    op.create_table(
        "shift_assignments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("shift_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("doctor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("assignment_source", assignment_source, nullable=False),
        sa.Column("fatigue_score_at_assignment", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["shift_id"], ["shifts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["doctor_id"], ["doctors.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("shift_id", "doctor_id", name="uq_shift_assignment"),
    )
    op.create_index("ix_shift_assignment_doctor", "shift_assignments", ["doctor_id", "shift_id"])

    # --- shift_swap_requests ---
    op.create_table(
        "shift_swap_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("requesting_doctor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("target_doctor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("original_shift_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("target_shift_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", swap_status, nullable=False, server_default=sa.text("'PENDING'")),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("compliance_check_passed", sa.Boolean(), nullable=True),
        sa.Column("fatigue_impact", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["requesting_doctor_id"], ["doctors.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_doctor_id"], ["doctors.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["original_shift_id"], ["shifts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_shift_id"], ["shifts.id"], ondelete="CASCADE"),
        sa.CheckConstraint("requesting_doctor_id != target_doctor_id", name="ck_swap_different_doctors"),
    )

    # --- absences ---
    op.create_table(
        "absences",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("doctor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("absence_type", absence_type, nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("is_approved", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["doctor_id"], ["doctors.id"], ondelete="CASCADE"),
        sa.CheckConstraint("end_date >= start_date", name="ck_absences_date_range"),
    )

    # --- Deferred FK: fatigue_assessments.schedule_id → schedules.id ---
    op.create_foreign_key(
        "fk_fatigue_schedule",
        "fatigue_assessments",
        "schedules",
        ["schedule_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_fatigue_schedule", "fatigue_assessments", type_="foreignkey")
    op.drop_table("absences")
    op.drop_table("shift_swap_requests")
    op.drop_index("ix_shift_assignment_doctor", table_name="shift_assignments")
    op.drop_table("shift_assignments")
    op.drop_index("ix_shifts_schedule_start", table_name="shifts")
    op.drop_table("shifts")
    op.drop_table("schedules")
    op.execute("DROP TYPE IF EXISTS absencetype")
    op.execute("DROP TYPE IF EXISTS swaprequeststatus")
    op.execute("DROP TYPE IF EXISTS assignmentsource")
    op.execute("DROP TYPE IF EXISTS shifttype")
    op.execute("DROP TYPE IF EXISTS generatedby")
    op.execute("DROP TYPE IF EXISTS compliancestatus")
    op.execute("DROP TYPE IF EXISTS schedulestatus")
