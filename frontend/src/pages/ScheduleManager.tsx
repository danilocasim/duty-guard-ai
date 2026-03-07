import { useEffect, useState } from "react";

import ScheduleView from "../components/ScheduleView";
import api from "../services/api";
import { getHospitalId } from "../services/auth";
import type { ShiftSwapRequest } from "../types";

/* --------------------------------------------------------------------------
 * Types
 * ----------------------------------------------------------------------- */

interface ScheduleSummary {
  id: string;
  hospital_id: string;
  period_start: string;
  period_end: string;
  status: string;
  compliance_status: string;
  aggregate_fatigue_score: number | null;
}

/* --------------------------------------------------------------------------
 * Helpers
 * ----------------------------------------------------------------------- */

function statusBadge(status: string) {
  const map: Record<string, string> = {
    DRAFT: "bg-gray-50 text-gray-600 ring-gray-500/20",
    PUBLISHED: "bg-blue-50 text-blue-700 ring-blue-600/20",
    ACTIVE: "bg-green-50 text-green-700 ring-green-600/20",
    ARCHIVED: "bg-gray-100 text-gray-400 ring-gray-400/20",
    PENDING: "bg-amber-50 text-amber-700 ring-amber-600/20",
    APPROVED: "bg-green-50 text-green-700 ring-green-600/20",
    REJECTED: "bg-red-50 text-red-700 ring-red-600/20",
    CANCELLED: "bg-gray-50 text-gray-600 ring-gray-500/20",
  };
  const cls = map[status] ?? "bg-gray-50 text-gray-600 ring-gray-500/20";
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold ring-1 ring-inset ${cls}`}
    >
      {status}
    </span>
  );
}

function complianceBadge(status: string) {
  const map: Record<string, string> = {
    COMPLIANT: "bg-green-50 text-green-700 ring-green-600/20",
    VIOLATIONS_FOUND: "bg-red-50 text-red-700 ring-red-600/20",
    PENDING: "bg-gray-50 text-gray-600 ring-gray-500/20",
  };
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold ring-1 ring-inset ${map[status] ?? map.PENDING}`}
    >
      {status.replace(/_/g, " ")}
    </span>
  );
}

function formatDate(d: string) {
  return new Date(d).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

/* --------------------------------------------------------------------------
 * SwapRequestPanel (sub-component)
 * ----------------------------------------------------------------------- */

interface SwapListProps {
  scheduleId: string;
}

function SwapRequestPanel({ scheduleId }: SwapListProps) {
  const [swaps, setSwaps] = useState<ShiftSwapRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const [actionLoading, setActionLoading] = useState<string | null>(null);

  const fetchSwaps = async () => {
    try {
      setLoading(true);
      const params: Record<string, string> = {};
      if (statusFilter) params.status_filter = statusFilter;
      const res = await api.get(`/schedules/${scheduleId}/swap-requests`, { params });
      setSwaps(res.data.data ?? []);
      setError(null);
    } catch {
      setError("Failed to load swap requests");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (scheduleId) fetchSwaps();
  }, [scheduleId, statusFilter]);

  const handleAction = async (swapId: string, action: "APPROVED" | "REJECTED" | "CANCELLED") => {
    try {
      setActionLoading(swapId);
      await api.patch(`/swap-requests/${swapId}`, { status: action });
      await fetchSwaps();
    } catch {
      setError(`Failed to ${action.toLowerCase()} swap request`);
    } finally {
      setActionLoading(null);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center py-8">
        <svg className="animate-spin h-5 w-5 text-brand-600 mr-2" viewBox="0 0 24 24" fill="none">
          <circle
            className="opacity-25"
            cx="12"
            cy="12"
            r="10"
            stroke="currentColor"
            strokeWidth="4"
          />
          <path
            className="opacity-75"
            fill="currentColor"
            d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"
          />
        </svg>
        <span className="text-sm text-gray-500">Loading swap requests…</span>
      </div>
    );
  }

  if (error) {
    return (
      <div className="rounded-lg bg-red-50 border border-red-200 p-4 text-sm text-red-700">
        {error}
      </div>
    );
  }

  return (
    <div>
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-sm font-semibold text-gray-700 uppercase tracking-wider">
          Shift Swap Requests
        </h3>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm text-gray-700 focus:outline-none focus:ring-2 focus:ring-brand-500 focus:border-brand-500"
        >
          <option value="">All statuses</option>
          <option value="PENDING">Pending</option>
          <option value="APPROVED">Approved</option>
          <option value="REJECTED">Rejected</option>
          <option value="CANCELLED">Cancelled</option>
        </select>
      </div>

      {swaps.length === 0 ? (
        <div className="text-center py-10">
          <svg
            className="mx-auto w-10 h-10 text-gray-200"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            strokeWidth={1}
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              d="M7.5 21L3 16.5m0 0L7.5 12M3 16.5h13.5m0-13.5L21 7.5m0 0L16.5 12M21 7.5H7.5"
            />
          </svg>
          <p className="mt-2 text-sm text-gray-400">No swap requests found.</p>
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b-2 border-gray-100">
                <th className="text-left py-2.5 px-3 text-xs font-medium text-gray-500 uppercase">
                  Status
                </th>
                <th className="text-left py-2.5 px-3 text-xs font-medium text-gray-500 uppercase">
                  Requester
                </th>
                <th className="text-left py-2.5 px-3 text-xs font-medium text-gray-500 uppercase">
                  Target
                </th>
                <th className="text-left py-2.5 px-3 text-xs font-medium text-gray-500 uppercase">
                  Compliance
                </th>
                <th className="text-left py-2.5 px-3 text-xs font-medium text-gray-500 uppercase">
                  Fatigue Impact
                </th>
                <th className="text-left py-2.5 px-3 text-xs font-medium text-gray-500 uppercase">
                  Requested
                </th>
                <th className="text-left py-2.5 px-3 text-xs font-medium text-gray-500 uppercase">
                  Actions
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-50">
              {swaps.map((swap) => (
                <tr key={swap.id} className="hover:bg-gray-50 transition-colors">
                  <td className="py-2.5 px-3">{statusBadge(swap.status)}</td>
                  <td className="py-2.5 px-3 font-mono text-xs text-gray-600">
                    {swap.requesting_doctor_id.slice(0, 8)}…
                  </td>
                  <td className="py-2.5 px-3 font-mono text-xs text-gray-600">
                    {swap.target_doctor_id.slice(0, 8)}…
                  </td>
                  <td className="py-2.5 px-3">
                    {swap.compliance_check_passed === true && (
                      <span className="inline-flex items-center gap-1 text-risk-low text-xs font-medium">
                        <svg
                          className="w-3.5 h-3.5"
                          fill="none"
                          viewBox="0 0 24 24"
                          stroke="currentColor"
                          strokeWidth={2.5}
                        >
                          <path
                            strokeLinecap="round"
                            strokeLinejoin="round"
                            d="M4.5 12.75l6 6 9-13.5"
                          />
                        </svg>
                        Pass
                      </span>
                    )}
                    {swap.compliance_check_passed === false && (
                      <span className="inline-flex items-center gap-1 text-risk-high text-xs font-medium">
                        <svg
                          className="w-3.5 h-3.5"
                          fill="none"
                          viewBox="0 0 24 24"
                          stroke="currentColor"
                          strokeWidth={2.5}
                        >
                          <path
                            strokeLinecap="round"
                            strokeLinejoin="round"
                            d="M6 18L18 6M6 6l12 12"
                          />
                        </svg>
                        Fail
                      </span>
                    )}
                    {swap.compliance_check_passed == null && (
                      <span className="text-gray-400 text-xs">—</span>
                    )}
                  </td>
                  <td className="py-2.5 px-3 text-xs text-gray-500">
                    {swap.fatigue_impact ? (
                      <span>
                        Req:{" "}
                        {swap.fatigue_impact.requesting_doctor?.projected_score_after_swap ?? "—"}
                        {" | "}
                        Tgt: {swap.fatigue_impact.target_doctor?.projected_score_after_swap ?? "—"}
                      </span>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td className="py-2.5 px-3 text-xs text-gray-500">
                    {swap.created_at ? new Date(swap.created_at).toLocaleDateString() : "—"}
                  </td>
                  <td className="py-2.5 px-3">
                    {swap.status === "PENDING" && (
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={() => handleAction(swap.id, "APPROVED")}
                          disabled={actionLoading === swap.id}
                          className="inline-flex items-center px-2.5 py-1 rounded-md text-xs font-medium bg-green-600 text-white hover:bg-green-700 disabled:opacity-50 transition-colors focus:outline-none focus:ring-2 focus:ring-green-500 focus:ring-offset-1"
                        >
                          Approve
                        </button>
                        <button
                          type="button"
                          onClick={() => handleAction(swap.id, "REJECTED")}
                          disabled={actionLoading === swap.id}
                          className="inline-flex items-center px-2.5 py-1 rounded-md text-xs font-medium bg-red-600 text-white hover:bg-red-700 disabled:opacity-50 transition-colors focus:outline-none focus:ring-2 focus:ring-red-500 focus:ring-offset-1"
                        >
                          Reject
                        </button>
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

/* --------------------------------------------------------------------------
 * Reassign Modal (sub-component)
 * ----------------------------------------------------------------------- */

interface ReassignModalProps {
  scheduleId: string;
  assignmentId: string;
  shiftLabel: string;
  onClose: () => void;
  onDone: () => void;
}

function ReassignModal({
  scheduleId,
  assignmentId,
  shiftLabel,
  onClose,
  onDone,
}: ReassignModalProps) {
  const [doctorId, setDoctorId] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async () => {
    if (!doctorId.trim()) {
      setError("Doctor ID is required");
      return;
    }
    try {
      setLoading(true);
      setError(null);
      await api.put(`/schedules/${scheduleId}/assignments/${assignmentId}`, {
        doctor_id: doctorId.trim(),
      });
      onDone();
    } catch {
      setError("Failed to reassign shift");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
      <div className="bg-white rounded-2xl shadow-xl w-full max-w-md mx-4 p-6">
        <h3 className="text-lg font-bold text-gray-900 mb-1">Reassign Shift</h3>
        <p className="text-sm text-gray-500 mb-5">{shiftLabel}</p>

        <label className="block text-sm font-medium text-gray-700 mb-1">New Doctor ID</label>
        <input
          value={doctorId}
          onChange={(e) => setDoctorId(e.target.value)}
          placeholder="Enter doctor UUID"
          className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:ring-2 focus:ring-brand-500 focus:border-brand-500 mb-4"
        />

        {error && (
          <div className="mb-4 rounded-lg bg-red-50 border border-red-200 p-3 text-sm text-red-700">
            {error}
          </div>
        )}

        <div className="flex justify-end gap-3">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 rounded-lg border border-gray-300 text-sm font-medium text-gray-700 hover:bg-gray-50"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={loading}
            onClick={handleSubmit}
            className="px-4 py-2 rounded-lg bg-brand-600 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50 transition-colors"
          >
            {loading ? "Reassigning…" : "Reassign"}
          </button>
        </div>
      </div>
    </div>
  );
}

/* --------------------------------------------------------------------------
 * Main Page
 * ----------------------------------------------------------------------- */

export default function ScheduleManager() {
  // Schedule list
  const [schedules, setSchedules] = useState<ScheduleSummary[]>([]);
  const [listLoading, setListLoading] = useState(true);
  const [listStatusFilter, setListStatusFilter] = useState<string>("");

  // Selected schedule
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<"view" | "swaps">("view");

  // Generate
  const [generating, setGenerating] = useState(false);
  const [genResult, setGenResult] = useState<{
    schedule_id: string;
    status: string;
    solver_duration_ms?: number;
  } | null>(null);
  const [genError, setGenError] = useState<string | null>(null);

  // Status action
  const [statusLoading, setStatusLoading] = useState<string | null>(null);
  const [statusError, setStatusError] = useState<string | null>(null);

  // Reassign
  const [reassignTarget, setReassignTarget] = useState<{
    scheduleId: string;
    assignmentId: string;
    shiftLabel: string;
  } | null>(null);

  /* ---- Fetch schedule list ---- */

  const fetchSchedules = async () => {
    try {
      setListLoading(true);
      const params: Record<string, string> = {};
      if (listStatusFilter) params.status = listStatusFilter;
      const res = await api.get(`/hospitals/${getHospitalId()}/schedules`, { params });
      setSchedules(res.data.data ?? res.data ?? []);
    } catch {
      /* ignore */
    } finally {
      setListLoading(false);
    }
  };

  useEffect(() => {
    fetchSchedules();
  }, [listStatusFilter]);

  /* ---- Status actions ---- */

  const updateStatus = async (scheduleId: string, newStatus: "PUBLISHED" | "ARCHIVED") => {
    try {
      setStatusLoading(scheduleId);
      setStatusError(null);
      await api.put(`/schedules/${scheduleId}/status`, { status: newStatus });
      await fetchSchedules();
    } catch {
      setStatusError(`Failed to ${newStatus.toLowerCase()} schedule`);
    } finally {
      setStatusLoading(null);
    }
  };

  /* ---- Generate ---- */

  const handleGenerate = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const periodStart = form.get("period_start") as string;
    const periodEnd = form.get("period_end") as string;

    if (!periodStart || !periodEnd) {
      setGenError("Start and end dates are required");
      return;
    }

    try {
      setGenerating(true);
      setGenError(null);
      const res = await api.post(`/hospitals/${getHospitalId()}/schedules/generate`, {
        period_start: periodStart,
        period_end: periodEnd,
        options: { fatigue_weight: 0.7, fairness_weight: 0.2, preference_weight: 0.1 },
      });
      setGenResult(res.data);
      setSelectedId(res.data.schedule_id);
      await fetchSchedules();
    } catch {
      setGenError("Failed to generate schedule");
    } finally {
      setGenerating(false);
    }
  };

  return (
    <div>
      {/* Header */}
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-gray-900">Schedule Manager</h1>
        <p className="mt-1 text-sm text-gray-500">
          Generate optimized schedules, manage assignments, and review shift swap requests.
        </p>
      </div>

      {statusError && (
        <div className="mb-4 rounded-lg bg-red-50 border border-red-200 px-4 py-3 text-sm text-red-700">
          {statusError}
        </div>
      )}

      {/* ─── Generate Schedule Card ─── */}
      <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-6 mb-6">
        <div className="flex items-center gap-2 mb-5">
          <svg
            className="w-5 h-5 text-brand-600"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            strokeWidth={1.5}
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              d="M9.813 15.904L9 18.75l-.813-2.846a4.5 4.5 0 00-3.09-3.09L2.25 12l2.846-.813a4.5 4.5 0 003.09-3.09L9 5.25l.813 2.846a4.5 4.5 0 003.09 3.09L15.75 12l-2.846.813a4.5 4.5 0 00-3.09 3.09zM18.259 8.715L18 9.75l-.259-1.035a3.375 3.375 0 00-2.455-2.456L14.25 6l1.036-.259a3.375 3.375 0 002.455-2.456L18 2.25l.259 1.035a3.375 3.375 0 002.455 2.456L21.75 6l-1.036.259a3.375 3.375 0 00-2.455 2.456zM16.894 20.567L16.5 21.75l-.394-1.183a2.25 2.25 0 00-1.423-1.423L13.5 18.75l1.183-.394a2.25 2.25 0 001.423-1.423l.394-1.183.394 1.183a2.25 2.25 0 001.423 1.423l1.183.394-1.183.394a2.25 2.25 0 00-1.423 1.423z"
            />
          </svg>
          <h2 className="text-base font-semibold text-gray-900">Generate Schedule</h2>
        </div>

        <form onSubmit={handleGenerate} className="grid grid-cols-1 md:grid-cols-3 gap-4 items-end">
          <div>
            <label htmlFor="period_start" className="block text-sm font-medium text-gray-700 mb-1">
              Start Date
            </label>
            <input
              id="period_start"
              name="period_start"
              type="date"
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-brand-500 focus:border-brand-500"
            />
          </div>
          <div>
            <label htmlFor="period_end" className="block text-sm font-medium text-gray-700 mb-1">
              End Date
            </label>
            <input
              id="period_end"
              name="period_end"
              type="date"
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-brand-500 focus:border-brand-500"
            />
          </div>
          <button
            type="submit"
            disabled={generating}
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-brand-700 disabled:opacity-50 transition-colors focus:outline-none focus:ring-2 focus:ring-brand-500 focus:ring-offset-2"
          >
            {generating ? (
              <>
                <svg className="animate-spin h-4 w-4" viewBox="0 0 24 24" fill="none">
                  <circle
                    className="opacity-25"
                    cx="12"
                    cy="12"
                    r="10"
                    stroke="currentColor"
                    strokeWidth="4"
                  />
                  <path
                    className="opacity-75"
                    fill="currentColor"
                    d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"
                  />
                </svg>
                Generating…
              </>
            ) : (
              "Generate Schedule"
            )}
          </button>
        </form>

        {genError && (
          <div className="mt-4 rounded-lg bg-red-50 border border-red-200 p-3 text-sm text-red-700">
            {genError}
          </div>
        )}
        {genResult && (
          <div className="mt-4 rounded-lg bg-green-50 border border-green-200 p-3 text-sm text-green-700 flex items-center gap-2">
            <svg
              className="w-4 h-4 shrink-0"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
              strokeWidth={2}
            >
              <path strokeLinecap="round" strokeLinejoin="round" d="M4.5 12.75l6 6 9-13.5" />
            </svg>
            Schedule created:{" "}
            <code className="font-mono text-xs bg-green-100 px-1.5 py-0.5 rounded">
              {genResult.schedule_id}
            </code>
            {genResult.solver_duration_ms != null && (
              <span className="text-green-500">({genResult.solver_duration_ms}ms)</span>
            )}
          </div>
        )}
      </div>

      {/* ─── Schedule List ─── */}
      <div className="bg-white rounded-xl border border-gray-200 shadow-sm mb-6">
        <div className="px-5 py-4 border-b border-gray-100 flex items-center justify-between">
          <h2 className="text-base font-semibold text-gray-900">Schedules</h2>
          <select
            value={listStatusFilter}
            onChange={(e) => setListStatusFilter(e.target.value)}
            className="rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm text-gray-700 focus:outline-none focus:ring-2 focus:ring-brand-500 focus:border-brand-500"
          >
            <option value="">All statuses</option>
            <option value="DRAFT">Draft</option>
            <option value="PUBLISHED">Published</option>
            <option value="ACTIVE">Active</option>
            <option value="ARCHIVED">Archived</option>
          </select>
        </div>

        {listLoading ? (
          <div className="flex items-center justify-center py-10">
            <div className="w-5 h-5 border-2 border-brand-500 border-t-transparent rounded-full animate-spin" />
          </div>
        ) : schedules.length === 0 ? (
          <div className="px-5 py-10 text-center text-sm text-gray-400">No schedules found.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-100 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  <th className="px-5 py-3">Period</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3">Compliance</th>
                  <th className="px-5 py-3">Avg Fatigue</th>
                  <th className="px-5 py-3">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-50">
                {schedules.map((s) => (
                  <tr
                    key={s.id}
                    className={`hover:bg-gray-50/60 cursor-pointer transition-colors ${selectedId === s.id ? "bg-brand-50/40" : ""}`}
                    onClick={() => setSelectedId(s.id)}
                  >
                    <td className="px-5 py-3 font-medium text-gray-900">
                      {formatDate(s.period_start)} — {formatDate(s.period_end)}
                    </td>
                    <td className="px-5 py-3">{statusBadge(s.status)}</td>
                    <td className="px-5 py-3">{complianceBadge(s.compliance_status)}</td>
                    <td className="px-5 py-3 tabular-nums text-gray-600">
                      {s.aggregate_fatigue_score != null ? s.aggregate_fatigue_score : "—"}
                    </td>
                    <td className="px-5 py-3">
                      <div className="flex gap-2" onClick={(e) => e.stopPropagation()}>
                        {s.status === "DRAFT" && (
                          <button
                            type="button"
                            disabled={statusLoading === s.id}
                            onClick={() => updateStatus(s.id, "PUBLISHED")}
                            className="px-2.5 py-1 rounded-md text-xs font-medium bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50 transition-colors"
                          >
                            {statusLoading === s.id ? "…" : "Publish"}
                          </button>
                        )}
                        {(s.status === "PUBLISHED" || s.status === "ACTIVE") && (
                          <button
                            type="button"
                            disabled={statusLoading === s.id}
                            onClick={() => updateStatus(s.id, "ARCHIVED")}
                            className="px-2.5 py-1 rounded-md text-xs font-medium bg-gray-600 text-white hover:bg-gray-700 disabled:opacity-50 transition-colors"
                          >
                            {statusLoading === s.id ? "…" : "Archive"}
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* ─── Selected Schedule Detail ─── */}
      {selectedId && (
        <div className="mb-6">
          {/* Tabs */}
          <div className="flex gap-1 mb-4">
            <button
              type="button"
              onClick={() => setActiveTab("view")}
              className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
                activeTab === "view"
                  ? "bg-brand-600 text-white"
                  : "bg-white text-gray-700 border border-gray-200 hover:bg-gray-50"
              }`}
            >
              Schedule View
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("swaps")}
              className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
                activeTab === "swaps"
                  ? "bg-brand-600 text-white"
                  : "bg-white text-gray-700 border border-gray-200 hover:bg-gray-50"
              }`}
            >
              Swap Requests
            </button>
          </div>

          {activeTab === "view" && (
            <ScheduleView
              scheduleId={selectedId}
              onDoctorClick={() => {
                /* navigate to doctor detail, no-op for now */
              }}
            />
          )}

          {activeTab === "swaps" && (
            <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-6">
              <SwapRequestPanel scheduleId={selectedId} />
            </div>
          )}
        </div>
      )}

      {/* Reassign Modal */}
      {reassignTarget && (
        <ReassignModal
          scheduleId={reassignTarget.scheduleId}
          assignmentId={reassignTarget.assignmentId}
          shiftLabel={reassignTarget.shiftLabel}
          onClose={() => setReassignTarget(null)}
          onDone={() => {
            setReassignTarget(null);
            // Force ScheduleView re-render by toggling selectedId
            const id = selectedId;
            setSelectedId(null);
            setTimeout(() => setSelectedId(id), 0);
          }}
        />
      )}
    </div>
  );
}
