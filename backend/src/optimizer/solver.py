"""OR-Tools CP-SAT schedule optimizer — two-stage predict-then-optimize.

Flow:
  1. Pre-compute fatigue scores for each doctor (from ML model or defaults).
  2. Formulate a Constraint Programming model with:
     - Decision variables: x[d, s] ∈ {0, 1} — doctor *d* assigned to shift *s*.
     - Hard constraints: duty-hour limits, min rest, specialisation coverage, min staff.
     - Soft constraints: weekly hours cap, consecutive days, days-off — penalised in objective.
     - Objective: minimise fatigue-weighted assignment cost + fairness + preference penalties.
  3. Solve with configurable time limit.
  4. Return solution or infeasibility diagnostics.
"""

from __future__ import annotations

import dataclasses
import logging
import time
import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta

from ortools.sat.python import cp_model  # type: ignore[import-untyped]

from src.optimizer.constraints import ConstraintKind, ConstraintSpec, RuleType
from src.optimizer.objective import (
    ObjectiveWeights,
    fatigue_assignment_cost,
    preference_violation_cost,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Input / output dataclasses
# ---------------------------------------------------------------------------


@dataclasses.dataclass
class DoctorSlot:
    """A doctor available for scheduling."""

    doctor_id: uuid.UUID
    fatigue_score: float = 0.0  # 0-100
    specialization_ids: list[uuid.UUID] = dataclasses.field(default_factory=list)
    department_ids: list[uuid.UUID] = dataclasses.field(default_factory=list)
    preferred_shift_type: str | None = None  # "DAY" / "NIGHT" / …
    max_weekly_hours: float | None = None  # per-doctor override


@dataclasses.dataclass
class ShiftSlot:
    """A shift that needs to be filled."""

    shift_id: uuid.UUID
    department_id: uuid.UUID
    required_specialization_id: uuid.UUID | None
    shift_type: str  # DAY / EVENING / NIGHT / EXTENDED
    start_time: datetime
    end_time: datetime
    min_staff: int = 1


@dataclasses.dataclass
class Assignment:
    """Solver output — a single assignment."""

    shift_id: uuid.UUID
    doctor_id: uuid.UUID
    fatigue_score_at_assignment: float
    assignment_source: str = "AI_OPTIMIZED"


@dataclasses.dataclass
class SolverResult:
    """Complete solver output."""

    feasible: bool
    assignments: list[Assignment]
    solver_duration_ms: int
    objective_value: float | None = None
    aggregate_fatigue_score: float | None = None
    infeasibility_reason: str | None = None
    relaxed_constraints: list[str] = dataclasses.field(default_factory=list)


# ---------------------------------------------------------------------------
# Solver
# ---------------------------------------------------------------------------


class ScheduleSolver:
    """OR-Tools CP-SAT based schedule optimizer."""

    def __init__(
        self,
        doctors: Sequence[DoctorSlot],
        shifts: Sequence[ShiftSlot],
        constraints: Sequence[ConstraintSpec],
        weights: ObjectiveWeights | None = None,
        max_solve_time_seconds: int = 120,
    ) -> None:
        self.doctors = list(doctors)
        self.shifts = list(shifts)
        self.constraints = list(constraints)
        self.weights = weights or ObjectiveWeights()
        self.max_solve_time_seconds = max_solve_time_seconds

        # Index helpers
        self._doc_idx = {d.doctor_id: i for i, d in enumerate(self.doctors)}
        self._shift_idx = {s.shift_id: i for i, s in enumerate(self.shifts)}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def solve(self) -> SolverResult:
        """Build and solve the CP-SAT model.  Returns SolverResult."""
        start_ms = _now_ms()

        if not self.doctors or not self.shifts:
            return SolverResult(
                feasible=False,
                assignments=[],
                solver_duration_ms=int(_now_ms() - start_ms),
                infeasibility_reason="No doctors or shifts provided",
            )

        model = cp_model.CpModel()

        # Decision variables: x[d, s] = 1 if doctor d assigned to shift s
        x: dict[tuple[int, int], cp_model.IntVar] = {}
        for di in range(len(self.doctors)):
            for si in range(len(self.shifts)):
                x[di, si] = model.new_bool_var(f"x_{di}_{si}")

        # ----- Hard: specialisation coverage -----
        self._add_specialisation_constraints(model, x)

        # ----- Hard: department membership -----
        self._add_department_constraints(model, x)

        # ----- Hard: minimum staffing per shift -----
        self._add_min_staff_constraints(model, x)

        # ----- Hard: no overlapping shifts for same doctor -----
        self._add_no_overlap_constraints(model, x)

        # ----- Apply constraint specs (hard + soft) -----
        soft_penalties = self._apply_constraint_specs(model, x)

        # ----- Objective -----
        self._set_objective(model, x, soft_penalties)

        # ----- Solve -----
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = self.max_solve_time_seconds
        solver.parameters.num_workers = 4
        solver.parameters.log_search_progress = False

        status = solver.solve(model)
        duration_ms = int(_now_ms() - start_ms)

        if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            assignments = self._extract_assignments(solver, x)
            agg = _mean([a.fatigue_score_at_assignment for a in assignments]) if assignments else 0.0
            return SolverResult(
                feasible=True,
                assignments=assignments,
                solver_duration_ms=duration_ms,
                objective_value=solver.objective_value,
                aggregate_fatigue_score=round(agg, 2),
            )

        # Infeasible — attempt relaxation
        logger.warning("Solver infeasible; attempting soft-constraint relaxation …")
        return self._solve_with_relaxation(start_ms)

    # ------------------------------------------------------------------
    # Constraint builders
    # ------------------------------------------------------------------

    def _add_specialisation_constraints(
        self,
        model: cp_model.CpModel,
        x: dict[tuple[int, int], cp_model.IntVar],
    ) -> None:
        """Doctor may only be assigned to a shift if they hold the required specialisation."""
        for si, shift in enumerate(self.shifts):
            if shift.required_specialization_id is None:
                continue
            for di, doc in enumerate(self.doctors):
                if shift.required_specialization_id not in doc.specialization_ids:
                    model.add(x[di, si] == 0)

    def _add_department_constraints(
        self,
        model: cp_model.CpModel,
        x: dict[tuple[int, int], cp_model.IntVar],
    ) -> None:
        """Doctor may only be assigned to shifts in departments they belong to."""
        for si, shift in enumerate(self.shifts):
            for di, doc in enumerate(self.doctors):
                if shift.department_id not in doc.department_ids:
                    model.add(x[di, si] == 0)

    def _add_min_staff_constraints(
        self,
        model: cp_model.CpModel,
        x: dict[tuple[int, int], cp_model.IntVar],
    ) -> None:
        """Each shift must meet its minimum staffing requirement."""
        for si, shift in enumerate(self.shifts):
            model.add(sum(x[di, si] for di in range(len(self.doctors))) >= shift.min_staff)

    def _add_no_overlap_constraints(
        self,
        model: cp_model.CpModel,
        x: dict[tuple[int, int], cp_model.IntVar],
    ) -> None:
        """A doctor cannot be assigned to two shifts that overlap in time."""
        for di in range(len(self.doctors)):
            for si1 in range(len(self.shifts)):
                for si2 in range(si1 + 1, len(self.shifts)):
                    s1 = self.shifts[si1]
                    s2 = self.shifts[si2]
                    if _shifts_overlap(s1, s2):
                        model.add(x[di, si1] + x[di, si2] <= 1)

    # ------------------------------------------------------------------
    # Constraint-spec application
    # ------------------------------------------------------------------

    def _apply_constraint_specs(
        self,
        model: cp_model.CpModel,
        x: dict[tuple[int, int], cp_model.IntVar],
    ) -> list[cp_model.IntVar]:
        """Walk over constraint specs and add hard/soft constraints.

        Returns a list of soft-penalty variables (for the objective).
        """
        soft_penalties: list[cp_model.IntVar] = []

        for spec in self.constraints:
            if spec.rule_type == RuleType.MIN_REST_BETWEEN_SHIFTS:
                penalties = self._apply_min_rest(model, x, spec)
                soft_penalties.extend(penalties)

            elif spec.rule_type == RuleType.MAX_CONSECUTIVE_HOURS:
                penalties = self._apply_max_consecutive_hours(model, x, spec)
                soft_penalties.extend(penalties)

            elif spec.rule_type == RuleType.MAX_WEEKLY_HOURS:
                penalties = self._apply_max_weekly_hours(model, x, spec)
                soft_penalties.extend(penalties)

            elif spec.rule_type == RuleType.MAX_CONSECUTIVE_DAYS:
                penalties = self._apply_max_consecutive_days(model, x, spec)
                soft_penalties.extend(penalties)

        return soft_penalties

    def _apply_min_rest(
        self,
        model: cp_model.CpModel,
        x: dict[tuple[int, int], cp_model.IntVar],
        spec: ConstraintSpec,
    ) -> list[cp_model.IntVar]:
        """Enforce minimum rest gap between consecutive shifts per doctor."""
        penalties: list[cp_model.IntVar] = []
        min_rest_seconds = int(spec.threshold * 3600)

        for di in range(len(self.doctors)):
            for si1 in range(len(self.shifts)):
                for si2 in range(len(self.shifts)):
                    if si1 == si2:
                        continue
                    s1, s2 = self.shifts[si1], self.shifts[si2]
                    gap = (s2.start_time - s1.end_time).total_seconds()
                    # Only check chronologically ordered, non-overlapping pairs
                    if 0 < gap < min_rest_seconds:
                        if spec.kind == ConstraintKind.HARD:
                            model.add(x[di, si1] + x[di, si2] <= 1)
                        else:
                            # Soft: penalise
                            violation = model.new_bool_var(f"rest_{di}_{si1}_{si2}")
                            model.add(x[di, si1] + x[di, si2] <= 1 + violation)
                            weighted = model.new_int_var(0, int(spec.penalty_weight * 100), f"rest_w_{di}_{si1}_{si2}")
                            model.add(weighted == violation * int(spec.penalty_weight * 100))
                            penalties.append(weighted)
        return penalties

    def _apply_max_consecutive_hours(
        self,
        model: cp_model.CpModel,
        x: dict[tuple[int, int], cp_model.IntVar],
        spec: ConstraintSpec,
    ) -> list[cp_model.IntVar]:
        """Enforce max consecutive duty hours."""
        penalties: list[cp_model.IntVar] = []
        max_h = spec.threshold

        # Sort shifts by start time
        sorted_indices = sorted(range(len(self.shifts)), key=lambda i: self.shifts[i].start_time)

        for di in range(len(self.doctors)):
            # Check each contiguous chain of shifts
            for start_pos in range(len(sorted_indices)):
                chain_hours = 0.0
                chain_vars: list[cp_model.IntVar] = []
                for pos in range(start_pos, len(sorted_indices)):
                    si = sorted_indices[pos]
                    shift = self.shifts[si]
                    duration_h = (shift.end_time - shift.start_time).total_seconds() / 3600

                    # Check if this shift is contiguous with previous
                    if chain_vars:
                        prev_si = sorted_indices[pos - 1]
                        prev_shift = self.shifts[prev_si]
                        gap_h = (shift.start_time - prev_shift.end_time).total_seconds() / 3600
                        if gap_h > 1:  # More than 1h gap breaks the chain
                            break

                    chain_hours += duration_h
                    chain_vars.append(x[di, si])

                    if chain_hours > max_h and len(chain_vars) > 1:
                        if spec.kind == ConstraintKind.HARD:
                            model.add(sum(chain_vars) < len(chain_vars))
                        else:
                            violation = model.new_bool_var(f"consec_h_{di}_{start_pos}_{pos}")
                            model.add(sum(chain_vars) < len(chain_vars) + violation)
                            weighted = model.new_int_var(
                                0, int(spec.penalty_weight * 100), f"consec_hw_{di}_{start_pos}_{pos}"
                            )
                            model.add(weighted == violation * int(spec.penalty_weight * 100))
                            penalties.append(weighted)
                        break

        return penalties

    def _apply_max_weekly_hours(
        self,
        model: cp_model.CpModel,
        x: dict[tuple[int, int], cp_model.IntVar],
        spec: ConstraintSpec,
    ) -> list[cp_model.IntVar]:
        """Limit total hours per doctor in a rolling weekly window."""
        penalties: list[cp_model.IntVar] = []
        period = spec.period_days or 7
        max_hours = spec.threshold

        # Identify unique week boundaries
        if not self.shifts:
            return penalties

        min_start = min(s.start_time for s in self.shifts)
        max_end = max(s.end_time for s in self.shifts)

        current = min_start
        while current < max_end:
            window_end = current + timedelta(days=period)

            for di in range(len(self.doctors)):
                terms: list[tuple[cp_model.IntVar, int]] = []
                for si, shift in enumerate(self.shifts):
                    if shift.start_time >= current and shift.end_time <= window_end:
                        dur_h = int((shift.end_time - shift.start_time).total_seconds() / 3600)
                        terms.append((x[di, si], dur_h))

                if not terms:
                    continue

                total_expr = sum(var * coeff for var, coeff in terms)

                if spec.kind == ConstraintKind.HARD:
                    model.add(total_expr <= int(max_hours))
                else:
                    overflow = model.new_int_var(0, 200, f"weekly_over_{di}_{int(current.timestamp())}")
                    model.add(overflow >= total_expr - int(max_hours))
                    model.add(overflow >= 0)
                    scaled = model.new_int_var(
                        0, int(200 * spec.penalty_weight), f"weekly_w_{di}_{int(current.timestamp())}"
                    )
                    model.add(scaled == overflow * int(spec.penalty_weight))
                    penalties.append(scaled)

            current += timedelta(days=1)

        return penalties

    def _apply_max_consecutive_days(
        self,
        model: cp_model.CpModel,
        x: dict[tuple[int, int], cp_model.IntVar],
        spec: ConstraintSpec,
    ) -> list[cp_model.IntVar]:
        """Limit consecutive working days per doctor."""
        penalties: list[cp_model.IntVar] = []
        max_days = int(spec.threshold)

        if not self.shifts:
            return penalties

        # Build date → shift indices mapping
        date_shifts: dict[str, list[int]] = {}
        for si, shift in enumerate(self.shifts):
            day_key = shift.start_time.strftime("%Y-%m-%d")
            date_shifts.setdefault(day_key, []).append(si)

        sorted_dates = sorted(date_shifts.keys())

        for di in range(len(self.doctors)):
            # Sliding window of max_days + 1 consecutive dates
            for start_idx in range(len(sorted_dates) - max_days):
                window_dates = sorted_dates[start_idx : start_idx + max_days + 1]
                day_vars: list[cp_model.IntVar] = []
                for day_key in window_dates:
                    # Doctor works this day if assigned to any shift on that day
                    day_work = model.new_bool_var(f"day_{di}_{day_key}")
                    day_shift_vars = [x[di, si] for si in date_shifts[day_key]]
                    if day_shift_vars:
                        model.add_max_equality(day_work, day_shift_vars)
                    else:
                        model.add(day_work == 0)
                    day_vars.append(day_work)

                # At most max_days of the max_days+1 consecutive days should be working
                if spec.kind == ConstraintKind.HARD:
                    model.add(sum(day_vars) <= max_days)
                else:
                    violation = model.new_bool_var(f"consec_d_{di}_{start_idx}")
                    model.add(sum(day_vars) <= max_days + violation)
                    weighted = model.new_int_var(0, int(spec.penalty_weight * 100), f"consec_dw_{di}_{start_idx}")
                    model.add(weighted == violation * int(spec.penalty_weight * 100))
                    penalties.append(weighted)

        return penalties

    # ------------------------------------------------------------------
    # Objective
    # ------------------------------------------------------------------

    def _set_objective(
        self,
        model: cp_model.CpModel,
        x: dict[tuple[int, int], cp_model.IntVar],
        soft_penalties: list[cp_model.IntVar],
    ) -> None:
        """Build the fatigue + fairness + preference objective."""

        obj_terms: list[cp_model.LinearExpr] = []

        # 1. Fatigue assignment cost
        fatigue_weight_int = int(self.weights.fatigue * 100)
        for di, doc in enumerate(self.doctors):
            cost = fatigue_assignment_cost(doc.fatigue_score)
            for si in range(len(self.shifts)):
                obj_terms.append(x[di, si] * cost * fatigue_weight_int)

        # 2. Preference violation cost
        pref_weight_int = int(self.weights.preference * 100)
        for di, doc in enumerate(self.doctors):
            for si, shift in enumerate(self.shifts):
                pref_cost = preference_violation_cost(doc.preferred_shift_type, shift.shift_type)
                if pref_cost > 0:
                    obj_terms.append(x[di, si] * pref_cost * pref_weight_int)

        # 3. Soft constraint penalties
        obj_terms.extend(soft_penalties)

        if obj_terms:
            model.minimize(sum(obj_terms))

    # ------------------------------------------------------------------
    # Solution extraction
    # ------------------------------------------------------------------

    def _extract_assignments(
        self,
        solver: cp_model.CpSolver,
        x: dict[tuple[int, int], cp_model.IntVar],
    ) -> list[Assignment]:
        assignments: list[Assignment] = []
        for di, doc in enumerate(self.doctors):
            for si, shift in enumerate(self.shifts):
                if solver.value(x[di, si]):
                    assignments.append(
                        Assignment(
                            shift_id=shift.shift_id,
                            doctor_id=doc.doctor_id,
                            fatigue_score_at_assignment=doc.fatigue_score,
                        )
                    )
        return assignments

    # ------------------------------------------------------------------
    # Relaxation fallback
    # ------------------------------------------------------------------

    def _solve_with_relaxation(self, parent_start_ms: float) -> SolverResult:
        """Re-solve with soft constraints only (drop all soft → HARD stays)."""
        hard_only = [c for c in self.constraints if c.kind == ConstraintKind.HARD]
        relaxed_names = [c.description or c.rule_type.value for c in self.constraints if c.kind == ConstraintKind.SOFT]

        relaxed_solver = ScheduleSolver(
            doctors=self.doctors,
            shifts=self.shifts,
            constraints=hard_only,
            weights=self.weights,
            max_solve_time_seconds=max(30, self.max_solve_time_seconds // 2),
        )

        result = relaxed_solver.solve()
        result.solver_duration_ms = int(_now_ms() - parent_start_ms)
        result.relaxed_constraints = relaxed_names

        if not result.feasible:
            result.infeasibility_reason = (
                "No feasible schedule found even after relaxing soft constraints. "
                "Possible causes: insufficient doctors, conflicting hard constraints, "
                "or understaffing in required specialisations."
            )

        return result


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------


def _shifts_overlap(a: ShiftSlot, b: ShiftSlot) -> bool:
    return a.start_time < b.end_time and b.start_time < a.end_time


def _now_ms() -> float:
    return time.monotonic() * 1000


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0
