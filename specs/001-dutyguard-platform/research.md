# Research: DutyGuard AI Platform

**Feature**: `001-dutyguard-platform` | **Date**: 2026-03-07

## R1: ML Algorithm for Fatigue Prediction

**Decision**: LightGBM (gradient boosted trees) as primary model, with XGBoost as fallback.

**Rationale**: GBDTs dominate tabular data prediction tasks. Fatigue prediction input features are structured/tabular (hours worked, rest gaps, consecutive shifts, shift timing). LightGBM is ~2–5x faster than XGBoost on training due to leaf-wise growth, which supports periodic retraining as new data arrives. Both produce calibrated probability outputs (via Platt scaling) that map directly to the 0–100 fatigue risk score required by FR-001. Published healthcare fatigue studies report AUC-ROC of 0.78–0.88 with similar features.

**Alternatives Considered**:

- _Logistic Regression_: Good baseline, highly interpretable, but misses non-linear feature interactions critical for compound fatigue factors. Use as comparison baseline.
- _Random Forest_: Typically 2–5% lower accuracy than GBDTs on tabular data; less efficient at handling class imbalance.
- _Neural Networks (LSTM/Transformer)_: Overkill for this data volume/type and harder to explain (conflicts with Principle IV).
- _Rule-based systems (FAID/SAFTE)_: Validated biomathematical fatigue models from aviation. Cannot learn hospital-specific patterns. **Recommended as a feature source**: output of FAID/SAFTE becomes an input feature to the ML model.

**Key Input Features** (ranked by predictive power):

1. Cumulative workload (total hours in last 7/14/28 days, overtime hours)
2. Consecutive shifts (count, longest stretch)
3. Rest gap adequacy (hours between shifts, minimum rest in last 7 days)
4. Circadian disruption (night shift count, rotation direction)
5. Shift timing (duration, weekend/holiday)
6. Patient acuity proxy (department type, patient volume)
7. Individual factors (seniority, part-time/full-time)
8. Recovery indicators (days since last off, vacation recency)

**Cold-Start Strategy**: Population-based prior for new doctors using role-specific mean risk profile (e.g., ER resident vs. attending surgeon). Scheduling features (hours, shift types) are available from day 1, so predictions are meaningful immediately. After ~2 weeks (10–15 shifts), blend toward individual prediction.

**Risks**: Label scarcity (fatigue ground truth rarely measured directly — use proxy labels from compliance violations, incident reports, validated fatigue indices as starting point). Plan for quarterly retraining to address concept drift.

---

## R2: Constraint Optimization for Scheduling

**Decision**: Google OR-Tools CP-SAT solver.

**Rationale**: CP-SAT (Constraint Programming with SAT solving) is the gold standard for nurse/doctor scheduling in operations research. It natively separates hard constraints (duty-hour limits, specialization coverage, minimum rest) enforced as boolean satisfiability from soft constraints (fatigue minimization, fairness, preferences) in the objective function. This directly maps to Principle III (compliance by design). OR-Tools is BSD-licensed, maintained by Google, with a mature Python API.

**Integration Approach**: Two-stage predict-then-optimize:

1. Run fatigue model to generate per-doctor risk coefficients
2. Feed coefficients as cost weights into CP-SAT objective: minimize weighted sum of fatigue across all assignments
3. Optional iterative refinement (optimize → predict → re-optimize) at ~2–3x compute cost

**Performance Estimates**:
| Doctors | Days | Solve Time |
|---------|------|-----------|
| 50 | 7 | < 5 seconds |
| 100 | 7 | 5–30 seconds |
| 200 | 7 | 30–120 seconds |
| 200 | 28 | 2–10 minutes |

Schedule generation is async (admin requests, system generates, admin reviews), so solve time does not affect dashboard load latency.

**Alternatives Considered**:

- _PuLP (CBC/GLPK)_: Linear/integer programming. Requires linearizing all constraints, which is awkward for complex shift patterns.
- _OptaPlanner_: Java-based, excellent for scheduling, but adds JVM dependency to Python stack.
- _Gurobi/CPLEX_: Commercial ($10K–$50K/year). Not justified at this scale.
- _Genetic Algorithms_: No optimality guarantees. Only useful if CP-SAT fails at scale (unlikely for <200 doctors).

**Infeasibility Handling**: When constraints are over-constrained (not enough doctors), solver returns infeasible. System must relax soft constraints first, then flag hard-constraint violations to admin (per spec edge case 1).

---

## R3: Explainability Framework

**Decision**: SHAP (SHapley Additive exPlanations) with `TreeExplainer` for LightGBM/XGBoost.

**Rationale**: SHAP `TreeExplainer` computes exact Shapley values for tree models in polynomial time. Provides both global feature importance and per-prediction local explanations. Values are additive — they sum to the model output — enabling factor-level breakdown: "Dr. Garcia's score is 78: consecutive shifts (+22), night shifts (+18), low rest (+15), overtime (+12), base (+11)." This directly satisfies FR-006 and Principle IV.

**Explanation Hierarchy for Dashboard**:

1. **Heatmap level**: Single 0–100 score with color coding
2. **Doctor summary**: Top 3–5 contributing factors in plain language
3. **Detail/drill-down**: Full SHAP waterfall chart + historical trend
4. **Audit level**: Complete SHAP values for all features, timestamped

**Natural Language Mapping**: Required engineering work to convert feature names (`rolling_7d_hours`) to human labels ("62 hours worked in last 7 days") with contextual framing.

**Alternatives Considered**:

- _LIME_: Model-agnostic but approximate and unstable (different runs, different explanations). Useful as secondary validation.
- _Built-in feature importance_: Only global, not per-prediction. Misleading for correlated features.
- _Counterfactual explanations_: High value for admin decision-making ("If 2 fewer night shifts, risk drops from 72 to 48"). Recommended as supplementary feature.

---

## R4: Data Privacy & Compliance (Philippines)

**Decision**: Comply with the Data Privacy Act of 2012 (RA 10173) as the primary legal framework. Adopt HIPAA-inspired technical safeguards as best practices, not legal requirements.

**Rationale**: HIPAA is a U.S. federal law with no extraterritorial jurisdiction over Philippine hospitals. The DPA (RA 10173), enforced by the National Privacy Commission (NPC), is the governing law. It is modeled after EU GDPR principles and applies to all processing of personal information in the Philippines.

**Key DPA Requirements for DutyGuard**:

- **Lawful basis**: Legitimate interest of hospital employer for workforce management + employee consent for AI-based fatigue monitoring
- **Proportionality**: Only collect data necessary for scheduling and fatigue prediction. No medical diagnoses, no biometric data.
- **Transparency**: Doctors must be informed their data is analyzed by AI (aligns with Principle IV)
- **Data subject rights**: Doctors can access their fatigue scores, request correction, and object to automated decisions
- **Security**: Encryption (AES-256 at rest, TLS 1.2+ in transit), RBAC, audit logging (NPC Circular 16-01)
- **Breach notification**: 72-hour notification to NPC for breaches involving sensitive personal information
- **Privacy Impact Assessment**: Required (NPC Circular 16-03) before hospital pilot deployment
- **Data retention**: 3 years operational data (DOLE labor records), 7 years audit logs

**Critical Data Separation**: DutyGuard uses only aggregated patient inflow counts per department, never individual patient records. This keeps the system outside patient health data regulations (Philippine Medical Act, DOH regulations).

**Alternatives Considered**:

- _Full HIPAA compliance_: Good technical practices but administrative overhead (covered entity designation, BAAs) not applicable.
- _GDPR compliance_: Not legally required but philosophically aligned. Consider if expanding beyond Philippines.
- _ISO 27799_: Health informatics security certification — valuable for hospital trust-building during pilot but not a legal requirement.

---

## R5: Technology Stack Validation

**Decision**: Confirm technology choices from Technical Context.

| Component         | Choice                    | Rationale                                                                                                                       |
| ----------------- | ------------------------- | ------------------------------------------------------------------------------------------------------------------------------- |
| Backend language  | Python 3.12               | ML ecosystem (scikit-learn, LightGBM, SHAP, OR-Tools all have first-class Python APIs). FastAPI for high-performance async API. |
| Frontend language | TypeScript 5.x + React 18 | Industry standard for data-heavy dashboards. Rich charting ecosystem (Recharts, D3.js for heatmaps).                            |
| Database          | PostgreSQL 16             | ACID compliance for scheduling data integrity. JSONB for flexible rule configuration. Mature, free, well-supported.             |
| Cache/messaging   | Redis 7                   | Real-time alert pub/sub. Caching for dashboard performance. Session management.                                                 |
| ML framework      | LightGBM + scikit-learn   | See R1. scikit-learn for preprocessing, calibration, and evaluation.                                                            |
| Optimizer         | OR-Tools 9.x (CP-SAT)     | See R2.                                                                                                                         |
| Explainability    | SHAP 0.44+                | See R3.                                                                                                                         |
| Containerization  | Docker + docker-compose   | Consistent deployment across varying Philippine hospital infrastructure.                                                        |
| Migrations        | Alembic                   | Standard SQLAlchemy migration tool. Versioned schema changes.                                                                   |

**No NEEDS CLARIFICATION items remain.** All technical choices resolved.
