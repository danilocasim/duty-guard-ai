import { useEffect, useState } from "react";

import api from "../services/api";

/* --------------------------------------------------------------------------
 * Types  (aligned with GET /doctors/{doctor_id}/dashboard/detail)
 * ----------------------------------------------------------------------- */

interface DoctorInfo {
  id: string;
  name: string;
  specializations: string[];
  departments: string[];
  employment_type: string;
  seniority_level: string;
}

interface CurrentFatigue {
  risk_score: number | null;
  risk_level: string | null;
  contributing_factors: Record<string, unknown>[];
}

interface FatigueTrendPoint {
  date: string;
  score: number;
}

interface UpcomingShift {
  shift_id: string;
  date: string;
  shift_type: string;
  department: string;
  projected_fatigue_after: number | null;
}

interface ComplianceStatus {
  active_violations: number;
  hours_this_week: number;
  max_hours_this_week: number;
  consecutive_days: number;
  max_consecutive_days: number;
}

interface DoctorDetailData {
  doctor: DoctorInfo;
  current_fatigue: CurrentFatigue;
  fatigue_trend: FatigueTrendPoint[];
  upcoming_shifts: UpcomingShift[];
  compliance_status: ComplianceStatus;
}

interface Props {
  doctorId: string;
  /** Called when user clicks the back / close button */
  onClose?: () => void;
}

/* --------------------------------------------------------------------------
 * Helpers
 * ----------------------------------------------------------------------- */

function riskColor(level: string | null): string {
  switch (level) {
    case "HIGH":
      return "text-red-600";
    case "MODERATE":
      return "text-amber-600";
    case "LOW":
      return "text-green-600";
    default:
      return "text-gray-500";
  }
}

function riskBg(level: string | null): string {
  switch (level) {
    case "HIGH":
      return "bg-red-50 border-red-200";
    case "MODERATE":
      return "bg-amber-50 border-amber-200";
    case "LOW":
      return "bg-green-50 border-green-200";
    default:
      return "bg-gray-50 border-gray-200";
  }
}

function formatDate(dateStr: string): string {
  const d = new Date(dateStr + "T00:00:00");
  return d.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });
}

function shiftTypeBadge(type: string): string {
  switch (type) {
    case "DAY":
      return "bg-sky-50 text-sky-700";
    case "EVENING":
      return "bg-purple-50 text-purple-700";
    case "NIGHT":
      return "bg-indigo-50 text-indigo-700";
    case "EXTENDED":
      return "bg-red-50 text-red-700";
    default:
      return "bg-gray-50 text-gray-700";
  }
}

/* --------------------------------------------------------------------------
 * Trend Chart (simple inline SVG sparkline)
 * ----------------------------------------------------------------------- */

function TrendChart({ points }: { points: FatigueTrendPoint[] }) {
  if (points.length < 2) {
    return <p className="text-xs text-gray-400 py-4">Insufficient data for trend.</p>;
  }

  const width = 500;
  const height = 120;
  const padX = 30;
  const padY = 16;

  const scores = points.map((p) => p.score);
  const minScore = Math.max(0, Math.min(...scores) - 5);
  const maxScore = Math.min(100, Math.max(...scores) + 5);
  const range = maxScore - minScore || 1;

  const xStep = (width - padX * 2) / (points.length - 1);

  const pathPoints = points.map((p, i) => {
    const x = padX + i * xStep;
    const y = padY + (1 - (p.score - minScore) / range) * (height - padY * 2);
    return { x, y, ...p };
  });

  const linePath = pathPoints.map((p, i) => `${i === 0 ? "M" : "L"}${p.x},${p.y}`).join(" ");

  // Threshold lines
  const thresholds = [
    { value: 40, label: "40", color: "#d1d5db" },
    { value: 70, label: "70", color: "#fca5a5" },
  ].filter((t) => t.value >= minScore && t.value <= maxScore);

  return (
    <svg viewBox={`0 0 ${width} ${height}`} className="w-full" preserveAspectRatio="xMidYMid meet">
      {/* Threshold lines */}
      {thresholds.map((t) => {
        const y = padY + (1 - (t.value - minScore) / range) * (height - padY * 2);
        return (
          <g key={t.value}>
            <line
              x1={padX}
              y1={y}
              x2={width - padX}
              y2={y}
              stroke={t.color}
              strokeWidth={1}
              strokeDasharray="4 3"
            />
            <text x={padX - 4} y={y + 3} textAnchor="end" fontSize={9} fill="#9ca3af">
              {t.label}
            </text>
          </g>
        );
      })}

      {/* Line */}
      <path d={linePath} fill="none" stroke="#6366f1" strokeWidth={2} strokeLinejoin="round" />

      {/* Dots */}
      {pathPoints.map((p) => (
        <g key={p.date}>
          <circle cx={p.x} cy={p.y} r={3} fill="#6366f1" />
          <title>{`${p.date}: ${p.score}`}</title>
        </g>
      ))}

      {/* X-axis labels (first, mid, last only to avoid clutter) */}
      {[0, Math.floor(pathPoints.length / 2), pathPoints.length - 1].map((i) => {
        const p = pathPoints[i];
        if (!p) return null;
        return (
          <text key={i} x={p.x} y={height - 2} textAnchor="middle" fontSize={8} fill="#9ca3af">
            {p.date.slice(5)}
          </text>
        );
      })}
    </svg>
  );
}

/* --------------------------------------------------------------------------
 * Component
 * ----------------------------------------------------------------------- */

export default function DoctorDetail({ doctorId, onClose }: Props) {
  const [data, setData] = useState<DoctorDetailData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    setLoading(true);
    setError(null);

    api
      .get<{ data: DoctorDetailData }>(`/doctors/${doctorId}/dashboard/detail`)
      .then((res) => {
        if (mounted) setData(res.data.data);
      })
      .catch(() => {
        if (mounted) setError("Unable to load doctor details.");
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });

    return () => {
      mounted = false;
    };
  }, [doctorId]);

  if (loading) {
    return (
      <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-12 flex items-center justify-center">
        <div className="w-6 h-6 border-2 border-brand-500 border-t-transparent rounded-full animate-spin" />
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-8 text-center">
        <p className="text-sm text-gray-500">{error ?? "No data available."}</p>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            className="mt-3 text-xs text-brand-600 hover:text-brand-700 font-medium"
          >
            Go back
          </button>
        )}
      </div>
    );
  }

  const { doctor, current_fatigue, fatigue_trend, upcoming_shifts, compliance_status } = data;

  const hoursPercent =
    compliance_status.max_hours_this_week > 0
      ? Math.round(
          (compliance_status.hours_this_week / compliance_status.max_hours_this_week) * 100
        )
      : 0;
  const daysPercent =
    compliance_status.max_consecutive_days > 0
      ? Math.round(
          (compliance_status.consecutive_days / compliance_status.max_consecutive_days) * 100
        )
      : 0;

  return (
    <div className="space-y-5">
      {/* ── Header ── */}
      <div className="bg-white rounded-xl border border-gray-200 shadow-sm">
        <div className="px-5 py-4 flex items-start justify-between">
          <div>
            <div className="flex items-center gap-3">
              {onClose && (
                <button
                  type="button"
                  onClick={onClose}
                  className="text-gray-400 hover:text-gray-600 transition-colors"
                  title="Back"
                >
                  <svg
                    className="w-5 h-5"
                    fill="none"
                    viewBox="0 0 24 24"
                    stroke="currentColor"
                    strokeWidth={2}
                  >
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      d="M10.5 19.5L3 12m0 0l7.5-7.5M3 12h18"
                    />
                  </svg>
                </button>
              )}
              <h2 className="text-lg font-bold text-gray-900">{doctor.name}</h2>
            </div>
            <div className="flex items-center gap-2 mt-1 flex-wrap">
              <span className="inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-medium bg-gray-100 text-gray-600">
                {doctor.seniority_level.replace(/_/g, " ")}
              </span>
              <span className="inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-medium bg-gray-100 text-gray-600">
                {doctor.employment_type.replace(/_/g, " ")}
              </span>
              {doctor.specializations.map((s) => (
                <span
                  key={s}
                  className="inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-medium bg-brand-50 text-brand-700"
                >
                  {s}
                </span>
              ))}
            </div>
            {doctor.departments.length > 0 && (
              <p className="text-xs text-gray-500 mt-1">
                Departments: {doctor.departments.join(", ")}
              </p>
            )}
          </div>

          {/* Current fatigue badge */}
          <div
            className={`rounded-xl border px-4 py-3 text-center ${riskBg(current_fatigue.risk_level)}`}
          >
            <p className="text-[10px] text-gray-500 uppercase tracking-wider font-medium">
              Fatigue
            </p>
            <p className={`text-2xl font-bold mt-0.5 ${riskColor(current_fatigue.risk_level)}`}>
              {current_fatigue.risk_score ?? "—"}
            </p>
            <p
              className={`text-[10px] font-medium mt-0.5 ${riskColor(current_fatigue.risk_level)}`}
            >
              {current_fatigue.risk_level ?? "N/A"}
            </p>
          </div>
        </div>
      </div>

      {/* ── Grid: Trend + Compliance ── */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Fatigue Trend */}
        <div className="bg-white rounded-xl border border-gray-200 shadow-sm">
          <div className="px-5 py-4 border-b border-gray-100">
            <h3 className="text-sm font-semibold text-gray-900">Fatigue Trend (30 days)</h3>
          </div>
          <div className="p-5">
            <TrendChart points={fatigue_trend} />
          </div>
        </div>

        {/* Compliance Status */}
        <div className="bg-white rounded-xl border border-gray-200 shadow-sm">
          <div className="px-5 py-4 border-b border-gray-100">
            <h3 className="text-sm font-semibold text-gray-900">Compliance Status</h3>
          </div>
          <div className="p-5 space-y-5">
            {/* Active violations */}
            <div className="flex items-center justify-between">
              <span className="text-sm text-gray-600">Active Violations</span>
              <span
                className={`text-sm font-bold ${compliance_status.active_violations > 0 ? "text-red-600" : "text-green-600"}`}
              >
                {compliance_status.active_violations}
              </span>
            </div>

            {/* Hours this week */}
            <div>
              <div className="flex items-center justify-between mb-1">
                <span className="text-sm text-gray-600">Hours This Week</span>
                <span className="text-xs text-gray-500">
                  {compliance_status.hours_this_week}h / {compliance_status.max_hours_this_week}h
                </span>
              </div>
              <div className="h-2 bg-gray-100 rounded-full overflow-hidden">
                <div
                  className={`h-full rounded-full transition-all ${hoursPercent > 90 ? "bg-red-500" : hoursPercent > 70 ? "bg-amber-500" : "bg-green-500"}`}
                  style={{ width: `${Math.min(hoursPercent, 100)}%` }}
                />
              </div>
            </div>

            {/* Consecutive days */}
            <div>
              <div className="flex items-center justify-between mb-1">
                <span className="text-sm text-gray-600">Consecutive Days</span>
                <span className="text-xs text-gray-500">
                  {compliance_status.consecutive_days} / {compliance_status.max_consecutive_days}
                </span>
              </div>
              <div className="h-2 bg-gray-100 rounded-full overflow-hidden">
                <div
                  className={`h-full rounded-full transition-all ${daysPercent >= 100 ? "bg-red-500" : daysPercent > 70 ? "bg-amber-500" : "bg-green-500"}`}
                  style={{ width: `${Math.min(daysPercent, 100)}%` }}
                />
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* ── Upcoming Shifts ── */}
      <div className="bg-white rounded-xl border border-gray-200 shadow-sm">
        <div className="px-5 py-4 border-b border-gray-100">
          <h3 className="text-sm font-semibold text-gray-900">Upcoming Shifts</h3>
        </div>
        {upcoming_shifts.length === 0 ? (
          <p className="px-5 py-6 text-sm text-gray-400 text-center">No upcoming shifts.</p>
        ) : (
          <div className="divide-y divide-gray-100">
            {upcoming_shifts.map((shift) => (
              <div
                key={shift.shift_id}
                className="px-5 py-3 flex items-center justify-between gap-3"
              >
                <div className="flex items-center gap-3">
                  <span className="text-sm font-medium text-gray-900 w-28">
                    {formatDate(shift.date)}
                  </span>
                  <span
                    className={`inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-medium ${shiftTypeBadge(shift.shift_type)}`}
                  >
                    {shift.shift_type}
                  </span>
                  <span className="text-xs text-gray-500">{shift.department}</span>
                </div>
                {shift.projected_fatigue_after != null && (
                  <span className="text-xs text-gray-500">
                    Projected: <span className="font-medium">{shift.projected_fatigue_after}</span>
                  </span>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* ── Contributing Factors ── */}
      {current_fatigue.contributing_factors.length > 0 && (
        <div className="bg-white rounded-xl border border-gray-200 shadow-sm">
          <div className="px-5 py-4 border-b border-gray-100">
            <h3 className="text-sm font-semibold text-gray-900">Contributing Factors</h3>
          </div>
          <div className="p-5">
            <div className="flex flex-wrap gap-2">
              {current_fatigue.contributing_factors.map((factor, i) => {
                const label =
                  (factor.factor as string) ?? (factor.name as string) ?? `Factor ${i + 1}`;
                const value = factor.value ?? factor.impact;
                return (
                  <span
                    key={i}
                    className="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs bg-gray-100 text-gray-700"
                  >
                    <span className="font-medium">{label}</span>
                    {value != null && <span className="text-gray-400">({String(value)})</span>}
                  </span>
                );
              })}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
