"""fatigue assessments

Revision ID: 20260307_0002
Revises: 20260307_0001
Create Date: 2026-03-07 00:02:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "20260307_0002"
down_revision = "20260307_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "fatigue_assessments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("doctor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("assessment_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("risk_score", sa.Float(), nullable=False),
        sa.Column("risk_level", sa.Enum("LOW", "MODERATE", "HIGH", name="risklevel"), nullable=False),
        sa.Column("model_version", sa.String(length=50), nullable=False),
        sa.Column("contributing_factors", postgresql.JSONB(), nullable=False),
        sa.Column("feature_values", postgresql.JSONB(), nullable=False),
        sa.Column("schedule_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["doctor_id"], ["doctors.id"], ondelete="CASCADE"),
        # FK to schedules deferred to migration 0003 (schedules table created there)
    )
    op.create_index("ix_fatigue_doctor_ts", "fatigue_assessments", ["doctor_id", "assessment_timestamp"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_fatigue_doctor_ts", table_name="fatigue_assessments")
    op.drop_table("fatigue_assessments")
    op.execute("DROP TYPE IF EXISTS risklevel")
