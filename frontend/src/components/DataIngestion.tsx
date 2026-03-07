import { useEffect, useState } from "react";
import api from "../services/api";
import { getHospitalId } from "../services/auth";

interface ErrorDetail {
  error_type: string;
  field: string;
  count: number;
  affected_rows: number[];
}

interface Job {
  id: string;
  status: string;
  data_type: string;
  source_filename: string;
  total_records: number;
  accepted_records: number;
  rejected_records: number;
  quarantined_records: number;
  error_summary: ErrorDetail[] | null;
  started_at: string | null;
  completed_at: string | null;
}

function statusBadge(s: string) {
  const map: Record<string, string> = {
    PROCESSING: "bg-yellow-100 text-yellow-800",
    COMPLETED: "bg-green-100 text-green-800",
    FAILED: "bg-red-100 text-red-800",
    PARTIAL: "bg-amber-100 text-amber-800",
  };
  return (
    <span
      className={`px-2 py-0.5 text-xs font-semibold rounded-full ${map[s] ?? "bg-gray-100 text-gray-700"}`}
    >
      {s}
    </span>
  );
}

function pct(part: number, total: number) {
  if (total === 0) return "0";
  return ((part / total) * 100).toFixed(1);
}

interface DataIngestionProps {
  /** When provided, only show a specific job */
  jobId?: string;
  /** When true, auto-refresh the list every 10s */
  autoRefresh?: boolean;
}

export default function DataIngestion({ jobId, autoRefresh = false }: DataIngestionProps) {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [loading, setLoading] = useState(true);
  const [expandedId, setExpandedId] = useState<string | null>(jobId ?? null);

  const loadJobs = async () => {
    try {
      if (jobId) {
        const res = await api.get(`/ingestion/jobs/${jobId}`);
        setJobs([res.data.data]);
      } else {
        const res = await api.get(`/hospitals/${getHospitalId()}/ingestion/jobs`);
        setJobs(res.data.data ?? []);
      }
    } catch {
      // silent
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadJobs();
    if (autoRefresh) {
      const iv = setInterval(loadJobs, 10_000);
      return () => clearInterval(iv);
    }
  }, [jobId, autoRefresh]);

  if (loading) {
    return (
      <div className="animate-pulse space-y-3">
        {[1, 2, 3].map((i) => (
          <div key={i} className="h-16 bg-gray-200 rounded-lg" />
        ))}
      </div>
    );
  }

  if (jobs.length === 0) {
    return <div className="text-center py-8 text-gray-500 text-sm">No ingestion jobs found.</div>;
  }

  return (
    <div className="space-y-3">
      {jobs.map((job) => {
        const isExpanded = expandedId === job.id;
        return (
          <div key={job.id} className="bg-white border border-gray-200 rounded-lg overflow-hidden">
            {/* Summary row */}
            <button
              type="button"
              onClick={() => setExpandedId(isExpanded ? null : job.id)}
              className="w-full px-4 py-3 flex items-center gap-4 hover:bg-gray-50 transition-colors text-left"
            >
              {/* Expand chevron */}
              <svg
                className={`w-4 h-4 text-gray-400 transition-transform ${isExpanded ? "rotate-90" : ""}`}
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
                strokeWidth={2}
              >
                <path strokeLinecap="round" strokeLinejoin="round" d="M9 5l7 7-7 7" />
              </svg>

              <div className="flex-1 min-w-0">
                <span className="text-sm font-medium text-gray-900 truncate block">
                  {job.source_filename}
                </span>
                <span className="text-xs text-gray-500">{job.data_type.replace(/_/g, " ")}</span>
              </div>

              {statusBadge(job.status)}

              <div className="hidden sm:flex items-center gap-4 text-xs text-gray-500">
                <span>{job.total_records} records</span>
                <span className="text-green-600">{job.accepted_records} accepted</span>
                {job.quarantined_records > 0 && (
                  <span className="text-amber-600">{job.quarantined_records} quarantined</span>
                )}
              </div>

              <span className="text-xs text-gray-400">
                {job.started_at ? new Date(job.started_at).toLocaleDateString() : "—"}
              </span>
            </button>

            {/* Expanded detail */}
            {isExpanded && (
              <div className="px-4 pb-4 pt-1 border-t border-gray-100 space-y-4">
                {/* Record counts bar */}
                <div className="space-y-2">
                  <div className="flex items-center gap-2 text-xs text-gray-600">
                    <span>
                      <strong className="text-green-700">{job.accepted_records}</strong> accepted (
                      {pct(job.accepted_records, job.total_records)}%)
                    </span>
                    <span className="text-gray-300">|</span>
                    <span>
                      <strong className="text-amber-700">{job.quarantined_records}</strong>{" "}
                      quarantined ({pct(job.quarantined_records, job.total_records)}%)
                    </span>
                    <span className="text-gray-300">|</span>
                    <span>
                      <strong className="text-red-700">{job.rejected_records}</strong> rejected
                    </span>
                  </div>

                  {job.total_records > 0 && (
                    <div className="h-2 bg-gray-200 rounded-full flex overflow-hidden">
                      {job.accepted_records > 0 && (
                        <div
                          className="bg-green-500 h-full"
                          style={{ width: `${pct(job.accepted_records, job.total_records)}%` }}
                        />
                      )}
                      {job.quarantined_records > 0 && (
                        <div
                          className="bg-amber-400 h-full"
                          style={{ width: `${pct(job.quarantined_records, job.total_records)}%` }}
                        />
                      )}
                      {job.rejected_records > 0 && (
                        <div
                          className="bg-red-500 h-full"
                          style={{ width: `${pct(job.rejected_records, job.total_records)}%` }}
                        />
                      )}
                    </div>
                  )}
                </div>

                {/* Timing */}
                <div className="grid grid-cols-2 gap-4 text-xs">
                  <div>
                    <span className="text-gray-500">Started</span>
                    <span className="block text-gray-900">
                      {job.started_at ? new Date(job.started_at).toLocaleString() : "—"}
                    </span>
                  </div>
                  <div>
                    <span className="text-gray-500">Completed</span>
                    <span className="block text-gray-900">
                      {job.completed_at ? new Date(job.completed_at).toLocaleString() : "—"}
                    </span>
                  </div>
                </div>

                {/* Error drill-down */}
                {job.error_summary && job.error_summary.length > 0 && (
                  <div>
                    <h4 className="text-xs font-medium text-gray-600 mb-2 uppercase tracking-wide">
                      Validation Errors
                    </h4>
                    <table className="min-w-full text-xs">
                      <thead>
                        <tr className="bg-gray-50">
                          <th className="px-3 py-1.5 text-left font-medium text-gray-600">
                            Error Type
                          </th>
                          <th className="px-3 py-1.5 text-left font-medium text-gray-600">Field</th>
                          <th className="px-3 py-1.5 text-right font-medium text-gray-600">
                            Count
                          </th>
                          <th className="px-3 py-1.5 text-left font-medium text-gray-600">
                            Sample Rows
                          </th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-gray-100">
                        {job.error_summary.map((e, i) => (
                          <tr key={i}>
                            <td className="px-3 py-1.5">
                              <span
                                className={`px-1.5 py-0.5 rounded text-[10px] font-medium ${
                                  e.error_type === "MISSING_REQUIRED"
                                    ? "bg-red-100 text-red-700"
                                    : "bg-orange-100 text-orange-700"
                                }`}
                              >
                                {e.error_type}
                              </span>
                            </td>
                            <td className="px-3 py-1.5 font-mono text-gray-700">{e.field}</td>
                            <td className="px-3 py-1.5 text-right font-medium text-gray-900">
                              {e.count}
                            </td>
                            <td className="px-3 py-1.5 text-gray-500">
                              {e.affected_rows.slice(0, 8).join(", ")}
                              {e.affected_rows.length > 8 && ` +${e.affected_rows.length - 8} more`}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
