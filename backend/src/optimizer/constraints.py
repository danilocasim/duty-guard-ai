"""Hard and soft constraint definitions for the schedule optimizer.

Hard constraints MUST be satisfied — the solver marks the solution infeasible
if any hard constraint is violated.

Soft constraints incur a penalty in the objective function but may be relaxed
when no feasible solution exists (except during emergency overrides where
some soft constraints are entirely dropped).
"""

from __future__ import annotations

import dataclasses
import enum
from collections.abc import Sequence

# ---------------------------------------------------------------------------
# Constraint classification
# ---------------------------------------------------------------------------


class ConstraintKind(str, enum.Enum):
    HARD = "HARD"
    SOFT = "SOFT"


class RuleType(str, enum.Enum):
    MAX_CONSECUTIVE_HOURS = "MAX_CONSECUTIVE_HOURS"
    MIN_REST_BETWEEN_SHIFTS = "MIN_REST_BETWEEN_SHIFTS"
    MAX_WEEKLY_HOURS = "MAX_WEEKLY_HOURS"
    MAX_CONSECUTIVE_DAYS = "MAX_CONSECUTIVE_DAYS"
    MIN_DAYS_OFF_PER_PERIOD = "MIN_DAYS_OFF_PER_PERIOD"


# ---------------------------------------------------------------------------
# Constraint dataclasses
# ---------------------------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class ConstraintSpec:
    """Single constraint specification used by the solver."""

    rule_type: RuleType
    kind: ConstraintKind
    threshold: float
    period_days: int | None = None  # rolling window (e.g. 7 for weekly)
    penalty_weight: float = 1.0  # only meaningful for SOFT constraints
    description: str = ""


# ---------------------------------------------------------------------------
# Default institutional constraints (Philippine norms + spec requirements)
# ---------------------------------------------------------------------------

DEFAULT_HARD_CONSTRAINTS: list[ConstraintSpec] = [
    ConstraintSpec(
        rule_type=RuleType.MAX_CONSECUTIVE_HOURS,
        kind=ConstraintKind.HARD,
        threshold=24,
        description="Absolute maximum consecutive duty hours (Principle I)",
    ),
    ConstraintSpec(
        rule_type=RuleType.MIN_REST_BETWEEN_SHIFTS,
        kind=ConstraintKind.HARD,
        threshold=10,
        description="Minimum rest gap between any two shifts in hours",
    ),
]

DEFAULT_SOFT_CONSTRAINTS: list[ConstraintSpec] = [
    ConstraintSpec(
        rule_type=RuleType.MAX_WEEKLY_HOURS,
        kind=ConstraintKind.SOFT,
        threshold=80,
        period_days=7,
        penalty_weight=10.0,
        description="Target weekly duty-hour cap",
    ),
    ConstraintSpec(
        rule_type=RuleType.MAX_CONSECUTIVE_DAYS,
        kind=ConstraintKind.SOFT,
        threshold=6,
        penalty_weight=5.0,
        description="Maximum consecutive working days before a mandatory day off",
    ),
    ConstraintSpec(
        rule_type=RuleType.MIN_DAYS_OFF_PER_PERIOD,
        kind=ConstraintKind.SOFT,
        threshold=1,
        period_days=7,
        penalty_weight=8.0,
        description="Minimum days off in a 7-day rolling window",
    ),
]

DEFAULT_CONSTRAINTS: list[ConstraintSpec] = DEFAULT_HARD_CONSTRAINTS + DEFAULT_SOFT_CONSTRAINTS


# ---------------------------------------------------------------------------
# Emergency override: keep only safety-critical hard constraints
# ---------------------------------------------------------------------------

EMERGENCY_HARD_CONSTRAINTS: list[ConstraintSpec] = [
    ConstraintSpec(
        rule_type=RuleType.MAX_CONSECUTIVE_HOURS,
        kind=ConstraintKind.HARD,
        threshold=24,
        description="Emergency: absolute max consecutive hours stays enforced",
    ),
    ConstraintSpec(
        rule_type=RuleType.MIN_REST_BETWEEN_SHIFTS,
        kind=ConstraintKind.HARD,
        threshold=8,  # relaxed from 10 h to 8 h in emergencies
        description="Emergency: minimum rest gap relaxed to 8 hours",
    ),
]


# ---------------------------------------------------------------------------
# Helper: build constraint set from DB compliance rules
# ---------------------------------------------------------------------------


def build_constraint_set(
    db_rules: Sequence[dict],
    *,
    emergency_mode: bool = False,
) -> list[ConstraintSpec]:
    """Convert a list of ComplianceRule dicts (from DB) into ConstraintSpec objects.

    During emergency mode, only safety-critical hard constraints are kept and
    soft constraints are dropped entirely.
    """
    if emergency_mode:
        return list(EMERGENCY_HARD_CONSTRAINTS)

    specs: list[ConstraintSpec] = []
    for rule in db_rules:
        rule_type = RuleType(rule["rule_type"])
        # Severity CRITICAL → hard; WARNING / INFO → soft
        kind = ConstraintKind.HARD if rule.get("severity") == "CRITICAL" else ConstraintKind.SOFT
        specs.append(
            ConstraintSpec(
                rule_type=rule_type,
                kind=kind,
                threshold=float(rule["threshold_value"]),
                period_days=rule.get("period_days"),
                penalty_weight=_severity_to_weight(rule.get("severity", "WARNING")),
                description=rule.get("description", ""),
            )
        )

    # Always enforce absolute safety hard constraints even if DB rules miss them
    present_hard_types = {s.rule_type for s in specs if s.kind == ConstraintKind.HARD}
    for fallback in DEFAULT_HARD_CONSTRAINTS:
        if fallback.rule_type not in present_hard_types:
            specs.append(fallback)

    return specs


def _severity_to_weight(severity: str) -> float:
    return {
        "CRITICAL": 100.0,
        "WARNING": 10.0,
        "INFO": 1.0,
    }.get(severity, 10.0)
