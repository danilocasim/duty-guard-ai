"""Fatigue-weighted objective function for the OR-Tools CP-SAT schedule optimizer.

The objective minimises a weighted sum of:
  1. Aggregate fatigue cost across all shift assignments.
  2. Fairness penalty — variance in workload (hours) across doctors.
  3. Preference penalty — deviation from doctor-stated shift preferences.

Each component is scaled by a user-tuneable weight so administrators can
prioritise fatigue reduction, fair distribution, or preference satisfaction.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class ObjectiveWeights:
    """Tuneable weights for the multi-objective function.

    Weights should sum to ≤ 1.0; any remainder is unused (equal to zero-weight
    for unrepresented terms).
    """

    fatigue: float = 0.7
    fairness: float = 0.2
    preference: float = 0.1

    def __post_init__(self) -> None:
        total = self.fatigue + self.fairness + self.preference
        if total > 1.0 + 1e-9:
            msg = f"Objective weights sum to {total:.2f} — must be ≤ 1.0"
            raise ValueError(msg)


# ---------------------------------------------------------------------------
# Cost helpers — used by the solver to build the CP-SAT objective
# ---------------------------------------------------------------------------


def fatigue_assignment_cost(
    fatigue_score: float,
    *,
    high_threshold: float = 70.0,
    moderate_threshold: float = 40.0,
) -> int:
    """Compute an integer cost for assigning a doctor with a given fatigue score.

    Returns an amplified cost to penalise high-fatigue assignments more
    aggressively.  Values are scaled to integers because CP-SAT requires
    integer objectives.

    The piecewise function is:
      - score < moderate  →  score × 1
      - moderate ≤ score < high  →  score × 3
      - score ≥ high  →  score × 10  (heavy penalty)
    """
    if fatigue_score >= high_threshold:
        return int(fatigue_score * 10)
    if fatigue_score >= moderate_threshold:
        return int(fatigue_score * 3)
    return int(fatigue_score)


def fairness_penalty(hours_per_doctor: Sequence[float]) -> int:
    """Compute an integer penalty representing workload imbalance.

    Uses range-based dispersion (max − min hours) across doctors scaled by 10.
    A perfectly fair schedule has penalty = 0.
    """
    if len(hours_per_doctor) < 2:
        return 0
    return int((max(hours_per_doctor) - min(hours_per_doctor)) * 10)


def preference_violation_cost(
    preferred_shift_type: str | None,
    assigned_shift_type: str,
) -> int:
    """Return a cost when a doctor is assigned a non-preferred shift type.

    Returns 0 when they match or when no preference is expressed.
    """
    if preferred_shift_type is None:
        return 0
    if preferred_shift_type == assigned_shift_type:
        return 0
    # Night shifts are the least preferred universally — extra penalty
    if assigned_shift_type == "NIGHT":
        return 20
    return 10


# ---------------------------------------------------------------------------
# Aggregate objective value  (for reporting / comparison)
# ---------------------------------------------------------------------------


def compute_objective_value(
    assignment_fatigue_costs: Sequence[int],
    total_fairness_penalty: int,
    total_preference_cost: int,
    weights: ObjectiveWeights | None = None,
) -> float:
    """Return the scalar objective value used for solution quality comparison.

    All inputs are integer costs; the output is a float for flexibility.
    """
    w = weights or ObjectiveWeights()
    fatigue_total = sum(assignment_fatigue_costs)
    return w.fatigue * fatigue_total + w.fairness * total_fairness_penalty + w.preference * total_preference_cost
