import { useEffect, useState } from "react";

import api from "../services/api";

/* --------------------------------------------------------------------------
 * Types
 * ----------------------------------------------------------------------- */

interface HeatmapCell {
  date: string;
  score: number | null;
  level: string | null;
  on_shift: boolean;
}

interface HeatmapRow {
  doctor_id: string;
  doctor_name: string;
  department: string;
  cells: HeatmapCell[];
}

interface HeatmapLegendEntry {
  range: string;
  color: string;
}

interface HeatmapData {
  rows: HeatmapRow[];
  legend: Record<string, HeatmapLegendEntry>;
}

interface Department {
  id: string;
  name: string;
}

interface Props {
  hospitalId: string;
  /** Called when a doctor cell is clicked */
  onDoctorClick?: (doctorId: string) => void;
}

/* --------------------------------------------------------------------------
 * Helpers
 * ----------------------------------------------------------------------- */

function today(): string {
  return new Date().toISOString().slice(0, 10);
}

function addDays(dateStr: string, days: number): string {
  const d = new Date(dateStr);
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
}

function formatDateShort(dateStr: string): string {
  const d = new Date(dateStr + "T00:00:00");
  return d.toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

function cellBg(level: string | null, onShift: boolean): string {
  if (!level) return onShift ? "bg-gray-200" : "bg-gray-50";
  switch (level) {
    case "HIGH":
      return "bg-red-400";
    case "MODERATE":
      return "bg-amber-400";
    case "LOW":
      return "bg-green-400";
    default:
      return "bg-gray-100";
  }
}

/* --------------------------------------------------------------------------
 * Component
 * ----------------------------------------------------------------------- */

export default function FatigueHeatmap({ hospitalId, onDoctorClick }: Props) {
  const defaultStart = addDays(today(), -13);
  const defaultEnd = today();

  const [periodStart, setPeriodStart] = useState(defaultStart);
  const [periodEnd, setPeriodEnd] = useState(defaultEnd);
  const [departmentId, setDepartmentId] = useState<string>("");
  const [departments, setDepartments] = useState<Department[]>([]);

  const [data, setData] = useState<HeatmapData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Load departments for the filter dropdown
  useEffect(() => {
    api
      .get<{ data: Department[] }>(`/hospitals/${hospitalId}/departments`)
      .then((res) => setDepartments(res.data.data ?? []))
      .catch(() => {
        /* silently ignore — filter just won't show */
      });
  }, [hospitalId]);

  // Fetch heatmap data whenever filters change
  useEffect(() => {
    let mounted = true;
    setLoading(true);
    setError(null);

    const params: Record<string, string> = {
      period_start: periodStart,
      period_end: periodEnd,
    };
    if (departmentId) params.department_id = departmentId;

    api
      .get<{ data: HeatmapData }>(`/hospitals/${hospitalId}/dashboard/heatmap`, { params })
      .then((res) => {
        if (mounted) setData(res.data.data);
      })
      .catch(() => {
        if (mounted) setError("Unable to load heatmap data.");
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });

    return () => {
      mounted = false;
    };
  }, [hospitalId, periodStart, periodEnd, departmentId]);

  return (
    <div className="bg-white rounded-xl border border-gray-200 shadow-sm">
      {/* Header + Controls */}
      <div className="px-5 py-4 border-b border-gray-100 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <h2 className="text-base font-semibold text-gray-900">Fatigue Heatmap</h2>

        <div className="flex items-center gap-3 flex-wrap">
          {/* Period selector */}
          <div className="flex items-center gap-1">
            <label className="text-xs text-gray-500">From</label>
            <input
              type="date"
              value={periodStart}
              onChange={(e) => setPeriodStart(e.target.value)}
              className="border border-gray-300 rounded-md px-2 py-1 text-xs focus:ring-brand-500 focus:border-brand-500"
            />
          </div>
          <div className="flex items-center gap-1">
            <label className="text-xs text-gray-500">To</label>
            <input
              type="date"
              value={periodEnd}
              onChange={(e) => setPeriodEnd(e.target.value)}
              className="border border-gray-300 rounded-md px-2 py-1 text-xs focus:ring-brand-500 focus:border-brand-500"
            />
          </div>

          {/* Department filter */}
          {departments.length > 0 && (
            <select
              value={departmentId}
              onChange={(e) => setDepartmentId(e.target.value)}
              className="border border-gray-300 rounded-md px-2 py-1 text-xs focus:ring-brand-500 focus:border-brand-500"
            >
              <option value="">All departments</option>
              {departments.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
          )}
        </div>
      </div>

      {/* Body */}
      <div className="p-5">
        {loading && (
          <div className="flex items-center justify-center py-12">
            <div className="w-6 h-6 border-2 border-brand-500 border-t-transparent rounded-full animate-spin" />
          </div>
        )}

        {error && !loading && <p className="text-sm text-gray-500 text-center py-8">{error}</p>}

        {!loading && !error && data && data.rows.length === 0 && (
          <p className="text-sm text-gray-400 text-center py-8">
            No fatigue data for the selected period.
          </p>
        )}

        {!loading && !error && data && data.rows.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr>
                  <th className="text-left font-medium text-gray-500 pb-2 pr-3 whitespace-nowrap sticky left-0 bg-white z-10">
                    Doctor
                  </th>
                  <th className="text-left font-medium text-gray-500 pb-2 pr-3 whitespace-nowrap">
                    Dept
                  </th>
                  {data.rows[0]?.cells.map((cell) => (
                    <th
                      key={cell.date}
                      className="text-center font-medium text-gray-500 pb-2 px-0.5 whitespace-nowrap"
                    >
                      {formatDateShort(cell.date)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.rows.map((row) => (
                  <tr key={row.doctor_id} className="group">
                    <td className="py-1 pr-3 whitespace-nowrap sticky left-0 bg-white z-10">
                      <button
                        type="button"
                        className="text-left font-medium text-gray-900 hover:text-brand-600 transition-colors"
                        onClick={() => onDoctorClick?.(row.doctor_id)}
                      >
                        {row.doctor_name}
                      </button>
                    </td>
                    <td className="py-1 pr-3 whitespace-nowrap text-gray-500">{row.department}</td>
                    {row.cells.map((cell) => (
                      <td key={cell.date} className="py-1 px-0.5">
                        <div
                          className={`w-8 h-7 rounded flex items-center justify-center text-[10px] font-medium cursor-default ${cellBg(
                            cell.level,
                            cell.on_shift
                          )} ${cell.level === "HIGH" ? "text-white" : "text-gray-700"}`}
                          title={`${cell.date}: ${cell.score != null ? `Score ${cell.score}` : "No data"}${cell.on_shift ? " (on shift)" : ""}`}
                        >
                          {cell.score != null ? Math.round(cell.score) : ""}
                        </div>
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* Legend */}
        {!loading && !error && data && (
          <div className="flex items-center gap-4 mt-4 pt-3 border-t border-gray-100">
            <span className="text-[10px] text-gray-400 uppercase tracking-wider font-medium">
              Legend
            </span>
            {Object.entries(data.legend).map(([level, entry]) => (
              <span key={level} className="flex items-center gap-1.5">
                <span className="w-3 h-3 rounded-sm" style={{ backgroundColor: entry.color }} />
                <span className="text-[10px] text-gray-500">
                  {level} ({entry.range})
                </span>
              </span>
            ))}
            <span className="flex items-center gap-1.5">
              <span className="w-3 h-3 rounded-sm bg-gray-200 border border-gray-300" />
              <span className="text-[10px] text-gray-500">On shift (no data)</span>
            </span>
          </div>
        )}
      </div>
    </div>
  );
}
