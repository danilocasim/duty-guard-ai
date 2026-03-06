<!--
  Sync Impact Report
  ==================
  Version change: N/A → 1.0.0 (initial ratification)
  Modified principles: N/A (initial version)
  Added sections:
    - Core Principles (6 principles)
    - Data Integrity & Privacy
    - Development Workflow
    - Governance
  Removed sections: N/A
  Templates requiring updates:
    - .specify/templates/plan-template.md ✅ compatible (Constitution Check section is dynamic)
    - .specify/templates/spec-template.md ✅ compatible (requirements align with principles)
    - .specify/templates/tasks-template.md ✅ updated (tests changed from OPTIONAL to MANDATORY per Principle V)
    - .specify/templates/checklist-template.md ✅ compatible (dynamic checklist generation)
    - .specify/templates/agent-file-template.md ✅ compatible (no principle-specific references)
  Agent files requiring updates:
    - .github/agents/speckit.tasks.agent.md ✅ updated (tests changed from OPTIONAL to MANDATORY per Principle V)
    - .github/agents/speckit.constitution.agent.md ⚠️ pending (references non-existent .specify/templates/commands/*.md path)
    - .github/agents/speckit.plan.agent.md ⚠️ pending (hardcoded 'copilot' agent name in script call)
  Follow-up TODOs:
    - speckit.constitution.agent.md: Update step 4 path from .specify/templates/commands/*.md to .github/agents/*.md
    - speckit.plan.agent.md: Parameterize or auto-detect agent name instead of hardcoding 'copilot'
-->

# DutyGuard AI Constitution

## Core Principles

### I. Patient Safety First

All scheduling decisions MUST prioritize patient safety above
operational convenience or cost optimization. Fatigue risk
thresholds are non-negotiable safety boundaries—no schedule
MUST be generated or approved that places a doctor above a
validated fatigue risk threshold. When a conflict arises between
staffing coverage and safety limits, the system MUST flag the
gap to administrators rather than silently compromise rest-hour
requirements.

**Rationale**: Fatigued doctors make more clinical errors.
The platform exists to prevent harm; any optimization that
undermines safety defeats its core purpose.

### II. Data-Driven Decisions

Every scheduling recommendation and fatigue prediction MUST be
backed by quantifiable data from at least one of the following
sources: historical duty rosters, emergency room patient inflow
records, rest-hour compliance logs, or shift-swap and absence
data. Predictions MUST NOT rely on hard-coded heuristics alone;
the AI model MUST be trained and validated against real
institutional data before deployment. Model accuracy metrics
(precision, recall, calibration) MUST be tracked and reported.

**Rationale**: Gut-feel scheduling is the status quo the
platform replaces. Claims without data erode trust and
clinical safety.

### III. Compliance by Design

Duty-hour policies, rest-hour regulations, and hospital-specific
scheduling rules MUST be enforced programmatically as hard
constraints in the scheduling engine—not treated as advisory
guidelines. The system MUST generate real-time alerts when any
proposed or active schedule violates a compliance rule. Violation
events MUST be logged immutably for audit purposes.

**Rationale**: Advisory-only compliance shifts liability to
administrators. Programmatic enforcement ensures violations are
structurally impossible rather than merely discouraged.

### IV. Transparency & Explainability

Every AI-generated prediction or schedule recommendation MUST
be accompanied by a human-readable explanation of the factors
that influenced the output (e.g., consecutive shifts, recent
overtime, patient volume trends). The admin dashboard MUST
surface these explanations alongside fatigue heatmaps and
staffing gap visualizations. No "black box" outputs are
permitted in production.

**Rationale**: Hospital administrators and medical staff need
to trust and verify AI recommendations. Unexplainable outputs
cannot be clinically or legally defended.

### V. Test-First Development (NON-NEGOTIABLE)

TDD is mandatory for all components, with heightened rigor for
safety-critical modules (fatigue prediction model, compliance
engine, alert system). The Red-Green-Refactor cycle MUST be
strictly followed: tests written first, verified to fail, then
implementation proceeds. Integration tests MUST cover end-to-end
scheduling workflows, data pipeline correctness, and alert
delivery. Model validation tests MUST assert against known
fatigue-outcome datasets before any model is promoted to
production.

**Rationale**: In a safety-critical healthcare system, untested
code is unacceptable. Defects in prediction or compliance logic
can directly endanger patients and doctors.

### VI. Proactive Over Reactive

The system MUST predict and surface scheduling risks before they
materialize—not merely report violations after they occur. Shift
schedules MUST be generated with forward-looking fatigue
projections. Alerts MUST fire with sufficient lead time for
administrators to intervene (e.g., before a fatigued doctor's
next shift, not during it). Historical pattern analysis MUST
inform staffing forecasts to anticipate demand surges.

**Rationale**: Reactive scheduling is the problem the platform
solves. A system that only detects burnout after the fact fails
its mission.

## Data Integrity & Privacy

- All patient inflow data and doctor scheduling records MUST be
  handled in compliance with applicable healthcare data
  regulations (e.g., HIPAA, local equivalents).
- Personal health information MUST NOT be stored in the
  scheduling system beyond what is strictly necessary for
  fatigue prediction.
- Data pipelines MUST validate inputs at ingestion boundaries;
  corrupt or incomplete records MUST be quarantined and flagged
  rather than silently dropped or imputed.
- All data sources (historical rosters, real-time inflow, rest
  compliance logs, shift swaps) MUST have clearly defined schemas
  and versioned contracts.
- Audit logs MUST be immutable and retained per institutional
  policy.

## Development Workflow

- **Branching**: Feature branches off `main`; one branch per
  feature or fix. Branch naming: `###-feature-name`.
- **Code Review**: All PRs MUST be reviewed by at least one
  other contributor before merge. Reviews MUST verify compliance
  with this constitution's principles.
- **CI Pipeline**: All tests (unit, integration, model
  validation) MUST pass before merge. Linting and formatting
  MUST be enforced automatically.
- **Model Lifecycle**: AI model changes MUST include updated
  validation metrics, a comparison against the prior model
  version, and explicit approval before deployment.
- **Documentation**: Every feature MUST have a corresponding
  spec, plan, and task list in the `specs/` directory. API
  contracts MUST be documented before implementation begins.
- **Commit Discipline**: Atomic commits with descriptive
  messages. Safety-critical changes MUST reference the relevant
  principle (e.g., "ref: Principle I - Patient Safety First").

## Governance

This constitution is the highest-authority document for the
DutyGuard AI project. All development practices, architectural
decisions, and operational procedures MUST comply with the
principles defined herein.

- **Amendments**: Any change to this constitution MUST be
  proposed via a pull request, reviewed by at least two
  contributors, and accompanied by a migration plan for any
  affected artifacts (specs, plans, tasks, agent files).
- **Versioning**: The constitution follows semantic versioning:
  - MAJOR: Removal or incompatible redefinition of a principle.
  - MINOR: New principle added or existing principle materially
    expanded.
  - PATCH: Wording clarifications, typo fixes, non-semantic
    refinements.
- **Compliance Review**: Each PR review MUST include a
  constitution compliance check. The plan template's
  "Constitution Check" gate MUST be satisfied before
  implementation begins.
- **Conflict Resolution**: When this constitution conflicts with
  any other project document, the constitution prevails.

**Version**: 1.0.0 | **Ratified**: 2026-03-07 | **Last Amended**: 2026-03-07
