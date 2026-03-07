import { useEffect, useState } from "react";

import AlertPanel from "../components/AlertPanel";
import DoctorDetail from "../components/DoctorDetail";
import FatigueHeatmap from "../components/FatigueHeatmap";
import api from "../services/api";
import { getHospitalId } from "../services/auth";

/* --------------------------------------------------------------------------
 * Types
 * ----------------------------------------------------------------------- */

interface FatigueSummary {
  high_risk_count: number;
  moderate_risk_count: number;
  low_risk_count: number;
  mean_score: number | null;
}

interface ComplianceSummary {
  active_violations: number;
  violations_last_7_days: number;
  compliance_rate_percent: number | null;
}

interface StaffingSummary {
  understaffed_shifts_next_7_days: number;
  open_swap_requests: number;
  pending_absences: number;
}

interface ActiveSchedule {
  id: string | null;
  period: string | null;
  status: string | null;
}

interface OverviewData {
  fatigue_summary: FatigueSummary;
  compliance_summary: ComplianceSummary;
  staffing_summary: StaffingSummary;
  active_schedule: ActiveSchedule;
}

/* --------------------------------------------------------------------------
 * Component
 * ----------------------------------------------------------------------- */

export default function Dashboard() {
  const [data, setData] = useState<OverviewData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [selectedDoctorId, setSelectedDoctorId] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    api
      .get<{ data: OverviewData }>(`/hospitals/${getHospitalId()}/dashboard/overview`)
      .then((res) => {
        if (mounted) setData(res.data.data);
      })
      .catch(() => {
        if (mounted) setError("Unable to load dashboard data.");
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, []);

  if (loading) {
    return (
      <div className="flex items-center justify-center py-32">
        <div className="w-8 h-8 border-3 border-brand-500 border-t-transparent rounded-full animate-spin" />
      </div>
    );
  }

  if (error || !data) {
    return (
      <div>
        <div className="mb-8">
          <h1 className="text-2xl font-bold text-gray-900">Dashboard</h1>
          <p className="mt-1 text-sm text-gray-500">
            Overview of your hospital's workforce status.
          </p>
        </div>
        <div className="bg-white rounded-xl border border-gray-200 p-12 text-center shadow-sm">
          <p className="text-sm text-gray-500">{error ?? "No data available."}</p>
        </div>
      </div>
    );
  }

  const { fatigue_summary, compliance_summary, staffing_summary, active_schedule } = data;

  return (
    <div>
      {/* Header */}
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-gray-900">Dashboard</h1>
        <p className="mt-1 text-sm text-gray-500">Overview of your hospital's workforce status.</p>
      </div>

      {/* ─── Summary Cards ─── */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-5 mb-8">
        {/* Fatigue Distribution */}
        <div className="bg-white rounded-xl border border-gray-200 p-5 shadow-sm">
          <p className="text-xs font-medium text-gray-500 uppercase tracking-wider">
            Avg Fatigue Score
          </p>
          <p className="text-3xl font-bold mt-2 text-risk-moderate">
            {fatigue_summary.mean_score ?? "—"}
          </p>
          <div className="flex items-center gap-3 mt-3 text-xs">
            <span className="inline-flex items-center gap-1">
              <span className="w-2 h-2 rounded-full bg-risk-high" />
              <span className="text-gray-500">{fatigue_summary.high_risk_count} high</span>
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="w-2 h-2 rounded-full bg-risk-moderate" />
              <span className="text-gray-500">{fatigue_summary.moderate_risk_count} mod</span>
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="w-2 h-2 rounded-full bg-risk-low" />
              <span className="text-gray-500">{fatigue_summary.low_risk_count} low</span>
            </span>
          </div>
        </div>

        {/* Compliance Rate */}
        <div className="bg-white rounded-xl border border-gray-200 p-5 shadow-sm">
          <p className="text-xs font-medium text-gray-500 uppercase tracking-wider">
            Compliance Rate
          </p>
          <p
            className={`text-3xl font-bold mt-2 ${
              (compliance_summary.compliance_rate_percent ?? 100) >= 90
                ? "text-risk-low"
                : "text-risk-high"
            }`}
          >
            {compliance_summary.compliance_rate_percent != null
              ? `${compliance_summary.compliance_rate_percent}%`
              : "—"}
          </p>
          <div className="flex items-center gap-3 mt-3 text-xs text-gray-500">
            <span>{compliance_summary.active_violations} active violations</span>
            <span className="text-gray-300">·</span>
            <span>{compliance_summary.violations_last_7_days} last 7d</span>
          </div>
        </div>

        {/* Staffing Gaps */}
        <div className="bg-white rounded-xl border border-gray-200 p-5 shadow-sm">
          <p className="text-xs font-medium text-gray-500 uppercase tracking-wider">
            Staffing Gaps
          </p>
          <p
            className={`text-3xl font-bold mt-2 ${
              staffing_summary.understaffed_shifts_next_7_days > 0
                ? "text-risk-high"
                : "text-brand-600"
            }`}
          >
            {staffing_summary.understaffed_shifts_next_7_days}
          </p>
          <div className="flex items-center gap-3 mt-3 text-xs text-gray-500">
            <span>{staffing_summary.open_swap_requests} open swaps</span>
            <span className="text-gray-300">·</span>
            <span>{staffing_summary.pending_absences} pending absences</span>
          </div>
        </div>

        {/* Active Schedule */}
        <div className="bg-white rounded-xl border border-gray-200 p-5 shadow-sm">
          <p className="text-xs font-medium text-gray-500 uppercase tracking-wider">
            Active Schedule
          </p>
          <p className="text-3xl font-bold mt-2 text-status-active">
            {active_schedule.status ?? "—"}
          </p>
          <p className="text-xs text-gray-400 mt-3">
            {active_schedule.period ?? "No active schedule"}
          </p>
        </div>
      </div>

      {/* ─── Detail Panels ─── */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Fatigue Breakdown */}
        <div className="bg-white rounded-xl border border-gray-200 shadow-sm">
          <div className="px-5 py-4 border-b border-gray-100">
            <h2 className="text-base font-semibold text-gray-900">Fatigue Distribution</h2>
          </div>
          <div className="p-5">
            <div className="flex items-end gap-4 h-32">
              {[
                {
                  label: "High Risk",
                  count: fatigue_summary.high_risk_count,
                  color: "bg-risk-high",
                  total:
                    fatigue_summary.high_risk_count +
                    fatigue_summary.moderate_risk_count +
                    fatigue_summary.low_risk_count,
                },
                {
                  label: "Moderate",
                  count: fatigue_summary.moderate_risk_count,
                  color: "bg-risk-moderate",
                  total:
                    fatigue_summary.high_risk_count +
                    fatigue_summary.moderate_risk_count +
                    fatigue_summary.low_risk_count,
                },
                {
                  label: "Low Risk",
                  count: fatigue_summary.low_risk_count,
                  color: "bg-risk-low",
                  total:
                    fatigue_summary.high_risk_count +
                    fatigue_summary.moderate_risk_count +
                    fatigue_summary.low_risk_count,
                },
              ].map((bar) => {
                const pct = bar.total > 0 ? (bar.count / bar.total) * 100 : 0;
                return (
                  <div key={bar.label} className="flex-1 flex flex-col items-center gap-2">
                    <span className="text-sm font-bold text-gray-900">{bar.count}</span>
                    <div
                      className="w-full bg-gray-100 rounded-t-lg overflow-hidden relative"
                      style={{ height: "80px" }}
                    >
                      <div
                        className={`absolute bottom-0 w-full rounded-t-lg ${bar.color}`}
                        style={{ height: `${Math.max(pct, 4)}%` }}
                      />
                    </div>
                    <span className="text-[10px] text-gray-500 font-medium">{bar.label}</span>
                  </div>
                );
              })}
            </div>
          </div>
        </div>

        {/* Compliance Quick View */}
        <div className="bg-white rounded-xl border border-gray-200 shadow-sm">
          <div className="px-5 py-4 border-b border-gray-100">
            <h2 className="text-base font-semibold text-gray-900">Compliance Overview</h2>
          </div>
          <div className="p-5 space-y-4">
            <div className="flex items-center justify-between">
              <span className="text-sm text-gray-600">Active Violations</span>
              <span
                className={`text-sm font-bold ${
                  compliance_summary.active_violations > 0 ? "text-risk-high" : "text-risk-low"
                }`}
              >
                {compliance_summary.active_violations}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-sm text-gray-600">Violations (7 days)</span>
              <span className="text-sm font-bold text-gray-900">
                {compliance_summary.violations_last_7_days}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-sm text-gray-600">Compliance Rate</span>
              <span
                className={`text-sm font-bold ${
                  (compliance_summary.compliance_rate_percent ?? 100) >= 90
                    ? "text-risk-low"
                    : "text-risk-high"
                }`}
              >
                {compliance_summary.compliance_rate_percent != null
                  ? `${compliance_summary.compliance_rate_percent}%`
                  : "—"}
              </span>
            </div>

            {/* Rate bar */}
            <div className="h-2 bg-gray-100 rounded-full overflow-hidden">
              <div
                className={`h-full rounded-full ${
                  (compliance_summary.compliance_rate_percent ?? 100) >= 90
                    ? "bg-risk-low"
                    : "bg-risk-high"
                }`}
                style={{
                  width: `${compliance_summary.compliance_rate_percent ?? 0}%`,
                }}
              />
            </div>
          </div>
        </div>

        {/* Staffing Details */}
        <div className="bg-white rounded-xl border border-gray-200 shadow-sm lg:col-span-2">
          <div className="px-5 py-4 border-b border-gray-100">
            <h2 className="text-base font-semibold text-gray-900">Staffing Summary</h2>
          </div>
          <div className="p-5">
            <div className="grid grid-cols-3 gap-6 text-center">
              <div>
                <p
                  className={`text-2xl font-bold ${
                    staffing_summary.understaffed_shifts_next_7_days > 0
                      ? "text-risk-high"
                      : "text-risk-low"
                  }`}
                >
                  {staffing_summary.understaffed_shifts_next_7_days}
                </p>
                <p className="text-xs text-gray-500 mt-1">Understaffed shifts (7d)</p>
              </div>
              <div>
                <p className="text-2xl font-bold text-brand-600">
                  {staffing_summary.open_swap_requests}
                </p>
                <p className="text-xs text-gray-500 mt-1">Open swap requests</p>
              </div>
              <div>
                <p className="text-2xl font-bold text-gray-900">
                  {staffing_summary.pending_absences}
                </p>
                <p className="text-xs text-gray-500 mt-1">Pending absences</p>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* ─── Doctor Detail Drill-down ─── */}
      {selectedDoctorId && (
        <div className="mt-8">
          <DoctorDetail doctorId={selectedDoctorId} onClose={() => setSelectedDoctorId(null)} />
        </div>
      )}

      {/* ─── Fatigue Heatmap ─── */}
      <div className="mt-8">
        <FatigueHeatmap
          hospitalId={getHospitalId()}
          onDoctorClick={(id) => setSelectedDoctorId(id)}
        />
      </div>

      {/* ─── Alert Panel ─── */}
      <div className="mt-8">
        <AlertPanel hospitalId={getHospitalId()} pageSize={10} />
      </div>
    </div>
  );
}
