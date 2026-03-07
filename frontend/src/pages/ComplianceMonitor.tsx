import { useEffect, useRef, useState } from "react";

import api from "../services/api";
import { getHospitalId } from "../services/auth";

/* --------------------------------------------------------------------------
 * Types
 * ----------------------------------------------------------------------- */

interface OverrideStatus {
  is_active: boolean;
  activated_at: string | null;
  estimated_end: string | null;
  elapsed_hours: number | null;
  reason: string | null;
}

interface Alert {
  id: string;
  alert_type: string;
  severity: string;
  status: string;
  title: string;
  description: string;
  recommended_action?: string | null;
  doctor_id?: string | null;
  created_at: string;
}

interface ComplianceRule {
  id: string;
  rule_type: string;
  threshold_value: number;
  threshold_unit: string;
  severity: string;
  description: string;
  is_active: boolean;
}

/* --------------------------------------------------------------------------
 * Constants
 * ----------------------------------------------------------------------- */

const ALERT_TYPES = [
  "COMPLIANCE_VIOLATION",
  "FATIGUE_HIGH_RISK",
  "UNDERSTAFFING",
  "SCHEDULE_CONFLICT",
];
const ALERT_STATUSES = ["ACTIVE", "ACKNOWLEDGED", "RESOLVED", "DISMISSED"];
const SEVERITIES = ["CRITICAL", "WARNING", "INFO"];
const RULE_TYPES = [
  "MAX_CONSECUTIVE_HOURS",
  "MIN_REST_BETWEEN_SHIFTS",
  "MAX_WEEKLY_HOURS",
  "MAX_NIGHT_SHIFTS_PER_WEEK",
  "MAX_EXTENDED_SHIFTS_PER_WEEK",
];

/* --------------------------------------------------------------------------
 * Helpers
 * ----------------------------------------------------------------------- */

function severityBadge(sev: string) {
  const styles: Record<string, string> = {
    CRITICAL: "bg-risk-high/10 text-risk-high",
    WARNING: "bg-risk-moderate/10 text-risk-moderate",
    INFO: "bg-brand-50 text-brand-700",
  };
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold ${styles[sev] ?? "bg-gray-100 text-gray-500"}`}
    >
      {sev}
    </span>
  );
}

function statusBadge(s: string) {
  const styles: Record<string, string> = {
    ACTIVE: "bg-red-50 text-red-700",
    ACKNOWLEDGED: "bg-yellow-50 text-yellow-700",
    RESOLVED: "bg-green-50 text-green-700",
    DISMISSED: "bg-gray-100 text-gray-500",
  };
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold ${styles[s] ?? "bg-gray-100 text-gray-500"}`}
    >
      {s}
    </span>
  );
}

function formatDate(iso: string | null) {
  if (!iso) return "—";
  return new Date(iso).toLocaleString();
}

function useCountdown(targetIso: string | null, active: boolean) {
  const [remaining, setRemaining] = useState("");
  const ref = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    if (!active || !targetIso) {
      setRemaining("");
      return;
    }
    const tick = () => {
      const diff = new Date(targetIso).getTime() - Date.now();
      if (diff <= 0) {
        setRemaining("Expired");
        return;
      }
      const h = Math.floor(diff / 3_600_000);
      const m = Math.floor((diff % 3_600_000) / 60_000);
      const s = Math.floor((diff % 60_000) / 1_000);
      setRemaining(`${h}h ${m}m ${s}s`);
    };
    tick();
    ref.current = setInterval(tick, 1_000);
    return () => {
      if (ref.current) clearInterval(ref.current);
    };
  }, [targetIso, active]);

  return remaining;
}

/* --------------------------------------------------------------------------
 * Rule Form Modal
 * ----------------------------------------------------------------------- */

interface RuleFormProps {
  rule?: ComplianceRule | null;
  onClose: () => void;
  onSaved: () => void;
}

function RuleFormModal({ rule, onClose, onSaved }: RuleFormProps) {
  const isEdit = !!rule;
  const [ruleType, setRuleType] = useState(rule?.rule_type ?? RULE_TYPES[0]);
  const [thresholdValue, setThresholdValue] = useState(rule?.threshold_value ?? 0);
  const [thresholdUnit, setThresholdUnit] = useState(rule?.threshold_unit ?? "hours");
  const [severity, setSeverity] = useState(rule?.severity ?? "WARNING");
  const [description, setDescription] = useState(rule?.description ?? "");
  const [isActive, setIsActive] = useState(rule?.is_active ?? true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async () => {
    if (!description.trim()) {
      setError("Description is required");
      return;
    }
    try {
      setLoading(true);
      setError(null);
      const body = {
        rule_type: ruleType,
        threshold_value: thresholdValue,
        threshold_unit: thresholdUnit,
        severity,
        description: description.trim(),
        ...(isEdit ? { is_active: isActive } : {}),
      };
      if (isEdit) {
        await api.put(`/compliance-rules/${rule!.id}`, body);
      } else {
        await api.post(`/hospitals/${getHospitalId()}/compliance-rules`, body);
      }
      onSaved();
    } catch {
      setError(`Failed to ${isEdit ? "update" : "create"} rule`);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
      <div className="bg-white rounded-2xl shadow-xl w-full max-w-lg mx-4 p-6">
        <h3 className="text-lg font-bold text-gray-900 mb-4">
          {isEdit ? "Edit Rule" : "Create Compliance Rule"}
        </h3>

        <div className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Rule Type</label>
            <select
              value={ruleType}
              onChange={(e) => setRuleType(e.target.value)}
              disabled={isEdit}
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:ring-2 focus:ring-brand-500 focus:border-brand-500 disabled:bg-gray-100"
            >
              {RULE_TYPES.map((t) => (
                <option key={t} value={t}>
                  {t.replace(/_/g, " ")}
                </option>
              ))}
            </select>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">
                Threshold Value
              </label>
              <input
                type="number"
                min={0}
                value={thresholdValue}
                onChange={(e) => setThresholdValue(Number(e.target.value))}
                className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:ring-2 focus:ring-brand-500 focus:border-brand-500"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Unit</label>
              <select
                value={thresholdUnit}
                onChange={(e) => setThresholdUnit(e.target.value)}
                className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:ring-2 focus:ring-brand-500 focus:border-brand-500"
              >
                <option value="hours">Hours</option>
                <option value="shifts">Shifts</option>
                <option value="days">Days</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Severity</label>
            <select
              value={severity}
              onChange={(e) => setSeverity(e.target.value)}
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:ring-2 focus:ring-brand-500 focus:border-brand-500"
            >
              {SEVERITIES.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Description</label>
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              rows={2}
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:ring-2 focus:ring-brand-500 focus:border-brand-500"
              placeholder="e.g. Maximum 24 consecutive work hours"
            />
          </div>

          {isEdit && (
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={isActive}
                onChange={(e) => setIsActive(e.target.checked)}
                className="rounded border-gray-300 text-brand-600 focus:ring-brand-500"
              />
              <span className="font-medium text-gray-700">Active</span>
            </label>
          )}
        </div>

        {error && (
          <div className="mt-4 rounded-lg bg-red-50 border border-red-200 p-3 text-sm text-red-700">
            {error}
          </div>
        )}

        <div className="flex justify-end gap-3 mt-6">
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
            {loading ? "Saving…" : isEdit ? "Update Rule" : "Create Rule"}
          </button>
        </div>
      </div>
    </div>
  );
}

/* --------------------------------------------------------------------------
 * Main Component
 * ----------------------------------------------------------------------- */

export default function ComplianceMonitor() {
  // Override state
  const [override, setOverride] = useState<OverrideStatus | null>(null);
  const [showConfirm, setShowConfirm] = useState(false);
  const [reason, setReason] = useState("");
  const [duration, setDuration] = useState(24);
  const [overrideLoading, setOverrideLoading] = useState(false);

  // Alerts
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [alertsTotal, setAlertsTotal] = useState(0);
  const [alertsPage, setAlertsPage] = useState(1);
  const [alertStatusFilter, setAlertStatusFilter] = useState<string>("");
  const [alertSeverityFilter, setAlertSeverityFilter] = useState<string>("");
  const [alertTypeFilter, setAlertTypeFilter] = useState<string>("");
  const [alertActionLoading, setAlertActionLoading] = useState<string | null>(null);

  // Rules
  const [rules, setRules] = useState<ComplianceRule[]>([]);
  const [showRuleForm, setShowRuleForm] = useState(false);
  const [editingRule, setEditingRule] = useState<ComplianceRule | null>(null);

  // Loading / error
  const [error, setError] = useState<string | null>(null);

  const countdown = useCountdown(override?.estimated_end ?? null, override?.is_active ?? false);

  /* ---- Fetch data ---- */

  const fetchOverrideStatus = async () => {
    try {
      const res = await api.get<{ data: OverrideStatus }>(
        `/hospitals/${getHospitalId()}/emergency-override/status`
      );
      setOverride(res.data.data);
    } catch {
      /* ignore */
    }
  };

  const fetchAlerts = async (page = 1) => {
    try {
      const params: Record<string, string | number> = { page, page_size: 10 };
      if (alertStatusFilter) params.status = alertStatusFilter;
      if (alertSeverityFilter) params.severity = alertSeverityFilter;
      if (alertTypeFilter) params.alert_type = alertTypeFilter;
      const res = await api.get<{ data: Alert[]; meta: { total_count: number } }>(
        `/hospitals/${getHospitalId()}/alerts`,
        { params }
      );
      setAlerts(res.data.data);
      setAlertsTotal(res.data.meta.total_count);
      setAlertsPage(page);
    } catch {
      /* ignore */
    }
  };

  const fetchRules = async () => {
    try {
      const res = await api.get<{ data: ComplianceRule[] }>(
        `/hospitals/${getHospitalId()}/compliance-rules`
      );
      setRules(res.data.data);
    } catch {
      /* ignore */
    }
  };

  useEffect(() => {
    fetchOverrideStatus();
    fetchRules();
  }, []);

  useEffect(() => {
    fetchAlerts(1);
  }, [alertStatusFilter, alertSeverityFilter, alertTypeFilter]);

  /* ---- Alert actions ---- */

  const handleAlertAction = async (
    alertId: string,
    newStatus: "ACKNOWLEDGED" | "RESOLVED" | "DISMISSED"
  ) => {
    try {
      setAlertActionLoading(alertId);
      await api.patch(`/alerts/${alertId}`, { status: newStatus });
      await fetchAlerts(alertsPage);
    } catch {
      setError(`Failed to ${newStatus.toLowerCase()} alert`);
    } finally {
      setAlertActionLoading(null);
    }
  };

  /* ---- Override actions ---- */

  const activateOverride = async () => {
    setOverrideLoading(true);
    setError(null);
    try {
      await api.post(`/hospitals/${getHospitalId()}/emergency-override`, {
        reason,
        estimated_duration_hours: duration,
      });
      setShowConfirm(false);
      setReason("");
      setDuration(24);
      await fetchOverrideStatus();
    } catch (err: unknown) {
      const msg =
        err && typeof err === "object" && "response" in err
          ? (err as { response?: { data?: { detail?: string } } }).response?.data?.detail
          : undefined;
      setError(msg ?? "Failed to activate override");
    } finally {
      setOverrideLoading(false);
    }
  };

  const deactivateOverride = async () => {
    setOverrideLoading(true);
    setError(null);
    try {
      await api.delete(`/hospitals/${getHospitalId()}/emergency-override`);
      await fetchOverrideStatus();
    } catch {
      setError("Failed to deactivate override");
    } finally {
      setOverrideLoading(false);
    }
  };

  /* ---- Render ---- */

  return (
    <div>
      {/* Header */}
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-gray-900">Compliance Monitor</h1>
        <p className="mt-1 text-sm text-gray-500">
          Manage compliance rules, alerts, and emergency override mode.
        </p>
      </div>

      {error && (
        <div className="mb-4 rounded-lg bg-red-50 border border-red-200 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {/* ─── Active Override Banner ─── */}
      {override?.is_active && (
        <div className="mb-6 rounded-xl border-2 border-red-400 bg-red-50 p-5 shadow-sm">
          <div className="flex items-start justify-between">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-full bg-red-100 flex items-center justify-center">
                <svg
                  className="w-5 h-5 text-red-600"
                  fill="none"
                  viewBox="0 0 24 24"
                  stroke="currentColor"
                  strokeWidth={2}
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    d="M12 9v3.75m-9.303 3.376c-.866 1.5.217 3.374 1.948 3.374h14.71c1.73 0 2.813-1.874 1.948-3.374L13.949 3.378c-.866-1.5-3.032-1.5-3.898 0L2.697 16.126zM12 15.75h.007v.008H12v-.008z"
                  />
                </svg>
              </div>
              <div>
                <h2 className="text-base font-bold text-red-800">Emergency Override Active</h2>
                <p className="text-sm text-red-700 mt-0.5">{override.reason}</p>
              </div>
            </div>
            <button
              type="button"
              disabled={overrideLoading}
              onClick={deactivateOverride}
              className="px-4 py-2 rounded-lg border border-red-300 bg-white text-sm font-semibold text-red-700 hover:bg-red-50 transition-colors disabled:opacity-50"
            >
              Deactivate
            </button>
          </div>
          <div className="mt-4 grid grid-cols-3 gap-4 text-sm">
            <div>
              <span className="text-red-500 font-medium">Activated</span>
              <p className="text-red-800 font-semibold">{formatDate(override.activated_at)}</p>
            </div>
            <div>
              <span className="text-red-500 font-medium">Estimated End</span>
              <p className="text-red-800 font-semibold">{formatDate(override.estimated_end)}</p>
            </div>
            <div>
              <span className="text-red-500 font-medium">Countdown</span>
              <p className="text-red-800 font-bold text-lg tabular-nums">{countdown || "—"}</p>
            </div>
          </div>
        </div>
      )}

      {/* ─── Override Toggle ─── */}
      {!override?.is_active && (
        <div className="mb-6 bg-white rounded-xl border border-gray-200 p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-gray-900">Emergency Override</h2>
              <p className="text-sm text-gray-500">
                Relax soft scheduling constraints for mass-casualty or crisis events.
              </p>
            </div>
            <button
              type="button"
              onClick={() => setShowConfirm(true)}
              className="px-4 py-2 rounded-lg bg-red-600 text-sm font-semibold text-white hover:bg-red-700 transition-colors"
            >
              Activate Override
            </button>
          </div>
        </div>
      )}

      {/* ─── Confirmation Dialog ─── */}
      {showConfirm && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
          <div className="bg-white rounded-2xl shadow-xl w-full max-w-md mx-4 p-6">
            <h3 className="text-lg font-bold text-gray-900 mb-1">Activate Emergency Override?</h3>
            <p className="text-sm text-gray-500 mb-5">
              This will relax soft scheduling constraints (MAX_WEEKLY_HOURS, fairness, preference
              weights). Hard safety limits (24h consecutive, 8h rest) remain enforced.
            </p>

            <label className="block text-sm font-medium text-gray-700 mb-1">
              Reason <span className="text-red-500">*</span>
            </label>
            <textarea
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              rows={3}
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:ring-2 focus:ring-brand-500 focus:border-brand-500 mb-4"
              placeholder="e.g. Mass casualty event — bus accident with 30+ patients"
            />

            <label className="block text-sm font-medium text-gray-700 mb-1">
              Estimated duration (hours)
            </label>
            <input
              type="number"
              min={1}
              max={168}
              value={duration}
              onChange={(e) => setDuration(Number(e.target.value))}
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:ring-2 focus:ring-brand-500 focus:border-brand-500 mb-6"
            />

            <div className="flex justify-end gap-3">
              <button
                type="button"
                onClick={() => {
                  setShowConfirm(false);
                  setReason("");
                }}
                className="px-4 py-2 rounded-lg border border-gray-300 text-sm font-medium text-gray-700 hover:bg-gray-50"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={!reason.trim() || overrideLoading}
                onClick={activateOverride}
                className="px-4 py-2 rounded-lg bg-red-600 text-sm font-semibold text-white hover:bg-red-700 disabled:opacity-50 transition-colors"
              >
                {overrideLoading ? "Activating…" : "Confirm Activation"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ─── Alerts Table ─── */}
      <div className="mb-6 bg-white rounded-xl border border-gray-200 shadow-sm">
        <div className="px-5 py-4 border-b border-gray-100">
          <div className="flex items-center justify-between flex-wrap gap-3">
            <h2 className="text-base font-semibold text-gray-900">
              Compliance Alerts
              {alertsTotal > 0 && (
                <span className="ml-2 text-xs font-normal text-gray-400">
                  ({alertsTotal} total)
                </span>
              )}
            </h2>
            <div className="flex gap-2">
              <select
                value={alertStatusFilter}
                onChange={(e) => setAlertStatusFilter(e.target.value)}
                className="rounded-lg border border-gray-300 bg-white px-2 py-1.5 text-xs text-gray-700 focus:outline-none focus:ring-2 focus:ring-brand-500"
              >
                <option value="">All statuses</option>
                {ALERT_STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
              <select
                value={alertSeverityFilter}
                onChange={(e) => setAlertSeverityFilter(e.target.value)}
                className="rounded-lg border border-gray-300 bg-white px-2 py-1.5 text-xs text-gray-700 focus:outline-none focus:ring-2 focus:ring-brand-500"
              >
                <option value="">All severities</option>
                {SEVERITIES.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
              <select
                value={alertTypeFilter}
                onChange={(e) => setAlertTypeFilter(e.target.value)}
                className="rounded-lg border border-gray-300 bg-white px-2 py-1.5 text-xs text-gray-700 focus:outline-none focus:ring-2 focus:ring-brand-500"
              >
                <option value="">All types</option>
                {ALERT_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {t.replace(/_/g, " ")}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </div>

        {alerts.length === 0 ? (
          <div className="px-5 py-10 text-center text-sm text-gray-400">No alerts found.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-100 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  <th className="px-5 py-3">Title</th>
                  <th className="px-5 py-3">Severity</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3">Type</th>
                  <th className="px-5 py-3">Created</th>
                  <th className="px-5 py-3">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-50">
                {alerts.map((a) => (
                  <tr key={a.id} className="hover:bg-gray-50/60">
                    <td className="px-5 py-3">
                      <div>
                        <p className="font-medium text-gray-900">{a.title}</p>
                        {a.description && (
                          <p className="text-xs text-gray-400 mt-0.5 max-w-xs truncate">
                            {a.description}
                          </p>
                        )}
                      </div>
                    </td>
                    <td className="px-5 py-3">{severityBadge(a.severity)}</td>
                    <td className="px-5 py-3">{statusBadge(a.status)}</td>
                    <td className="px-5 py-3 text-gray-500 text-xs">
                      {a.alert_type.replace(/_/g, " ")}
                    </td>
                    <td className="px-5 py-3 text-gray-400 tabular-nums text-xs">
                      {formatDate(a.created_at)}
                    </td>
                    <td className="px-5 py-3">
                      <div className="flex gap-1.5">
                        {a.status === "ACTIVE" && (
                          <>
                            <button
                              type="button"
                              disabled={alertActionLoading === a.id}
                              onClick={() => handleAlertAction(a.id, "ACKNOWLEDGED")}
                              className="px-2 py-1 rounded text-[10px] font-medium bg-yellow-100 text-yellow-800 hover:bg-yellow-200 disabled:opacity-50 transition-colors"
                            >
                              Ack
                            </button>
                            <button
                              type="button"
                              disabled={alertActionLoading === a.id}
                              onClick={() => handleAlertAction(a.id, "RESOLVED")}
                              className="px-2 py-1 rounded text-[10px] font-medium bg-green-100 text-green-800 hover:bg-green-200 disabled:opacity-50 transition-colors"
                            >
                              Resolve
                            </button>
                            <button
                              type="button"
                              disabled={alertActionLoading === a.id}
                              onClick={() => handleAlertAction(a.id, "DISMISSED")}
                              className="px-2 py-1 rounded text-[10px] font-medium bg-gray-100 text-gray-600 hover:bg-gray-200 disabled:opacity-50 transition-colors"
                            >
                              Dismiss
                            </button>
                          </>
                        )}
                        {a.status === "ACKNOWLEDGED" && (
                          <button
                            type="button"
                            disabled={alertActionLoading === a.id}
                            onClick={() => handleAlertAction(a.id, "RESOLVED")}
                            className="px-2 py-1 rounded text-[10px] font-medium bg-green-100 text-green-800 hover:bg-green-200 disabled:opacity-50 transition-colors"
                          >
                            Resolve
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

        {/* Pagination */}
        {alertsTotal > 10 && (
          <div className="flex items-center justify-between px-5 py-3 border-t border-gray-100 text-xs text-gray-500">
            <span>
              Page {alertsPage} of {Math.ceil(alertsTotal / 10)}
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={alertsPage <= 1}
                onClick={() => fetchAlerts(alertsPage - 1)}
                className="px-3 py-1 rounded border border-gray-300 hover:bg-gray-50 disabled:opacity-40"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={alertsPage >= Math.ceil(alertsTotal / 10)}
                onClick={() => fetchAlerts(alertsPage + 1)}
                className="px-3 py-1 rounded border border-gray-300 hover:bg-gray-50 disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        )}
      </div>

      {/* ─── Compliance Rules ─── */}
      <div className="bg-white rounded-xl border border-gray-200 shadow-sm">
        <div className="px-5 py-4 border-b border-gray-100 flex items-center justify-between">
          <h2 className="text-base font-semibold text-gray-900">Compliance Rules</h2>
          <button
            type="button"
            onClick={() => {
              setEditingRule(null);
              setShowRuleForm(true);
            }}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-brand-600 text-xs font-semibold text-white hover:bg-brand-700 transition-colors"
          >
            <svg
              className="w-3.5 h-3.5"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
              strokeWidth={2}
            >
              <path strokeLinecap="round" strokeLinejoin="round" d="M12 4.5v15m7.5-7.5h-15" />
            </svg>
            Add Rule
          </button>
        </div>

        {rules.length === 0 ? (
          <div className="px-5 py-10 text-center text-sm text-gray-400">
            No compliance rules configured.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-100 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  <th className="px-5 py-3">Rule Type</th>
                  <th className="px-5 py-3">Threshold</th>
                  <th className="px-5 py-3">Severity</th>
                  <th className="px-5 py-3">Description</th>
                  <th className="px-5 py-3">Active</th>
                  <th className="px-5 py-3">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-50">
                {rules.map((r) => (
                  <tr key={r.id} className="hover:bg-gray-50/60">
                    <td className="px-5 py-3 font-medium text-gray-900">
                      {r.rule_type.replace(/_/g, " ")}
                    </td>
                    <td className="px-5 py-3 text-gray-700 tabular-nums">
                      {r.threshold_value} {r.threshold_unit.toLowerCase()}
                    </td>
                    <td className="px-5 py-3">{severityBadge(r.severity)}</td>
                    <td className="px-5 py-3 text-gray-500 max-w-xs truncate">{r.description}</td>
                    <td className="px-5 py-3">
                      {r.is_active ? (
                        <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold bg-green-50 text-green-700">
                          Active
                        </span>
                      ) : (
                        <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold bg-gray-100 text-gray-400">
                          Inactive
                        </span>
                      )}
                    </td>
                    <td className="px-5 py-3">
                      <button
                        type="button"
                        onClick={() => {
                          setEditingRule(r);
                          setShowRuleForm(true);
                        }}
                        className="px-2 py-1 rounded text-xs font-medium text-brand-700 hover:bg-brand-50 transition-colors"
                      >
                        Edit
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Rule Form Modal */}
      {showRuleForm && (
        <RuleFormModal
          rule={editingRule}
          onClose={() => {
            setShowRuleForm(false);
            setEditingRule(null);
          }}
          onSaved={() => {
            setShowRuleForm(false);
            setEditingRule(null);
            fetchRules();
          }}
        />
      )}
    </div>
  );
}
