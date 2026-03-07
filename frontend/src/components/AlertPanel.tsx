import { useCallback, useEffect, useState } from "react";

import api from "../services/api";
import type { Alert } from "../types";

/* --------------------------------------------------------------------------
 * Types
 * ----------------------------------------------------------------------- */

interface AlertListMeta {
  page: number;
  page_size: number;
  total_count: number;
}

type StatusFilter = "" | "ACTIVE" | "ACKNOWLEDGED" | "RESOLVED" | "DISMISSED";
type SeverityFilter = "" | "CRITICAL" | "WARNING" | "INFO";

interface Props {
  hospitalId: string;
  /** If provided, show only this alert type */
  alertType?: string;
  /** Maximum alerts to show per page (default 10) */
  pageSize?: number;
}

/* --------------------------------------------------------------------------
 * Helpers
 * ----------------------------------------------------------------------- */

function severityIcon(severity: string) {
  switch (severity) {
    case "CRITICAL":
      return (
        <svg
          className="w-4 h-4 text-red-500 shrink-0"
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
      );
    case "WARNING":
      return (
        <svg
          className="w-4 h-4 text-amber-500 shrink-0"
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
          strokeWidth={2}
        >
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            d="M12 9v3.75m9-.75a9 9 0 11-18 0 9 9 0 0118 0zm-9 3.75h.008v.008H12v-.008z"
          />
        </svg>
      );
    default:
      return (
        <svg
          className="w-4 h-4 text-blue-500 shrink-0"
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
          strokeWidth={2}
        >
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            d="M11.25 11.25l.041-.02a.75.75 0 011.063.852l-.708 2.836a.75.75 0 001.063.853l.041-.021M21 12a9 9 0 11-18 0 9 9 0 0118 0zm-9-3.75h.008v.008H12V8.25z"
          />
        </svg>
      );
  }
}

function statusBadge(status: string) {
  const styles: Record<string, string> = {
    ACTIVE: "bg-red-50 text-red-700 ring-red-600/20",
    ACKNOWLEDGED: "bg-amber-50 text-amber-700 ring-amber-600/20",
    RESOLVED: "bg-green-50 text-green-700 ring-green-600/20",
    DISMISSED: "bg-gray-50 text-gray-600 ring-gray-500/20",
  };
  return (
    <span
      className={`inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-medium ring-1 ring-inset ${styles[status] ?? styles.ACTIVE}`}
    >
      {status}
    </span>
  );
}

function formatRelative(iso: string | undefined): string {
  if (!iso) return "";
  const date = new Date(iso);
  const now = new Date();
  const diffMs = now.getTime() - date.getTime();
  const diffMins = Math.floor(diffMs / 60000);
  if (diffMins < 1) return "just now";
  if (diffMins < 60) return `${diffMins}m ago`;
  const diffHours = Math.floor(diffMins / 60);
  if (diffHours < 24) return `${diffHours}h ago`;
  const diffDays = Math.floor(diffHours / 24);
  return `${diffDays}d ago`;
}

/* --------------------------------------------------------------------------
 * Component
 * ----------------------------------------------------------------------- */

export default function AlertPanel({ hospitalId, alertType, pageSize = 10 }: Props) {
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [meta, setMeta] = useState<AlertListMeta | null>(null);
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("");
  const [severityFilter, setSeverityFilter] = useState<SeverityFilter>("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionLoading, setActionLoading] = useState<string | null>(null);

  const fetchAlerts = useCallback(() => {
    setLoading(true);
    setError(null);

    const params: Record<string, string | number> = { page, page_size: pageSize };
    if (statusFilter) params.status = statusFilter;
    if (severityFilter) params.severity = severityFilter;
    if (alertType) params.alert_type = alertType;

    api
      .get<{ data: Alert[]; meta: AlertListMeta }>(`/hospitals/${hospitalId}/alerts`, { params })
      .then((res) => {
        setAlerts(res.data.data);
        setMeta(res.data.meta);
      })
      .catch(() => setError("Unable to load alerts."))
      .finally(() => setLoading(false));
  }, [hospitalId, page, pageSize, statusFilter, severityFilter, alertType]);

  useEffect(() => {
    fetchAlerts();
  }, [fetchAlerts]);

  // ── Actions ──

  async function handleAction(alertId: string, newStatus: string) {
    // Dismiss requires a mandatory reason
    let note: string | undefined;
    if (newStatus === "DISMISSED") {
      const reason = window.prompt("Reason for dismissal (required):");
      if (!reason?.trim()) return; // user cancelled or empty
      note = reason.trim();
    }

    setActionLoading(alertId);
    try {
      const payload: { status: string; note?: string } = { status: newStatus };
      if (note) payload.note = note;
      const res = await api.patch<{ data: Alert }>(`/alerts/${alertId}`, payload);
      // Update in-place
      setAlerts((prev) => prev.map((a) => (a.id === alertId ? res.data.data : a)));
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Action failed. Please try again.";
      setError(msg);
      fetchAlerts();
    } finally {
      setActionLoading(null);
    }
  }

  // ── Render ──

  const totalPages = meta ? Math.ceil(meta.total_count / meta.page_size) : 1;

  return (
    <div className="bg-white rounded-xl border border-gray-200 shadow-sm">
      {/* Header */}
      <div className="px-5 py-4 border-b border-gray-100 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div className="flex items-center gap-2">
          <h2 className="text-base font-semibold text-gray-900">Alerts</h2>
          {meta && <span className="text-xs text-gray-400">({meta.total_count} total)</span>}
        </div>

        <div className="flex items-center gap-2">
          <select
            value={statusFilter}
            onChange={(e) => {
              setPage(1);
              setStatusFilter(e.target.value as StatusFilter);
            }}
            className="border border-gray-300 rounded-md px-2 py-1 text-xs focus:ring-brand-500 focus:border-brand-500"
          >
            <option value="">All statuses</option>
            <option value="ACTIVE">Active</option>
            <option value="ACKNOWLEDGED">Acknowledged</option>
            <option value="RESOLVED">Resolved</option>
            <option value="DISMISSED">Dismissed</option>
          </select>

          <select
            value={severityFilter}
            onChange={(e) => {
              setPage(1);
              setSeverityFilter(e.target.value as SeverityFilter);
            }}
            className="border border-gray-300 rounded-md px-2 py-1 text-xs focus:ring-brand-500 focus:border-brand-500"
          >
            <option value="">All severities</option>
            <option value="CRITICAL">Critical</option>
            <option value="WARNING">Warning</option>
            <option value="INFO">Info</option>
          </select>
        </div>
      </div>

      {/* Body */}
      <div>
        {loading && (
          <div className="flex items-center justify-center py-12">
            <div className="w-6 h-6 border-2 border-brand-500 border-t-transparent rounded-full animate-spin" />
          </div>
        )}

        {error && !loading && <p className="text-sm text-gray-500 text-center py-8">{error}</p>}

        {!loading && !error && alerts.length === 0 && (
          <p className="text-sm text-gray-400 text-center py-8">No alerts found.</p>
        )}

        {!loading && !error && alerts.length > 0 && (
          <ul className="divide-y divide-gray-100">
            {alerts.map((alert) => (
              <li key={alert.id} className="px-5 py-4 hover:bg-gray-50 transition-colors">
                <div className="flex items-start gap-3">
                  {severityIcon(alert.severity)}

                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-sm font-medium text-gray-900 truncate">
                        {alert.title}
                      </span>
                      {statusBadge(alert.status)}
                    </div>
                    <p className="text-xs text-gray-500 mt-1 line-clamp-2">{alert.description}</p>
                    {alert.recommended_action && (
                      <p className="text-xs text-brand-600 mt-1">
                        <span className="font-medium">Action:</span> {alert.recommended_action}
                      </p>
                    )}
                    <span className="text-[10px] text-gray-400 mt-1 block">
                      {formatRelative(alert.created_at)}
                    </span>
                  </div>

                  {/* Action buttons */}
                  <div className="flex items-center gap-1 shrink-0">
                    {alert.status === "ACTIVE" && (
                      <>
                        <button
                          type="button"
                          disabled={actionLoading === alert.id}
                          onClick={() => handleAction(alert.id, "ACKNOWLEDGED")}
                          className="px-2 py-1 text-[10px] font-medium rounded-md bg-amber-50 text-amber-700 hover:bg-amber-100 transition-colors disabled:opacity-50"
                          title="Acknowledge"
                        >
                          Ack
                        </button>
                        <button
                          type="button"
                          disabled={actionLoading === alert.id}
                          onClick={() => handleAction(alert.id, "DISMISSED")}
                          className="px-2 py-1 text-[10px] font-medium rounded-md bg-gray-50 text-gray-600 hover:bg-gray-100 transition-colors disabled:opacity-50"
                          title="Dismiss"
                        >
                          Dismiss
                        </button>
                      </>
                    )}
                    {alert.status === "ACKNOWLEDGED" && (
                      <button
                        type="button"
                        disabled={actionLoading === alert.id}
                        onClick={() => handleAction(alert.id, "RESOLVED")}
                        className="px-2 py-1 text-[10px] font-medium rounded-md bg-green-50 text-green-700 hover:bg-green-100 transition-colors disabled:opacity-50"
                        title="Resolve"
                      >
                        Resolve
                      </button>
                    )}
                  </div>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* Pagination */}
      {meta && totalPages > 1 && (
        <div className="px-5 py-3 border-t border-gray-100 flex items-center justify-between">
          <span className="text-xs text-gray-500">
            Page {page} of {totalPages}
          </span>
          <div className="flex items-center gap-1">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
              className="px-2.5 py-1 text-xs rounded-md border border-gray-300 text-gray-700 hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
            >
              Prev
            </button>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => p + 1)}
              className="px-2.5 py-1 text-xs rounded-md border border-gray-300 text-gray-700 hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
