import { useEffect, useState } from "react";

import api from "../services/api";

/* --------------------------------------------------------------------------
 * Types  (aligned with GET /schedules/{id} response)
 * ----------------------------------------------------------------------- */

interface ShiftAssignment {
  doctor_id: string;
  doctor_name: string;
  assignment_source: string;
  fatigue_score_at_assignment: number | null;
}

interface ShiftDetail {
  id: string;
  department: string;
  shift_type: string;
  start_time: string;
  end_time: string;
  required_specialization: string | null;
  assignment: ShiftAssignment | null;
}

interface ScheduleData {
  id: string;
  hospital_id: string;
  period_start: string;
  period_end: string;
  status: string;
  compliance_status: string;
  aggregate_fatigue_score: number | null;
  generated_by: string;
  solver_duration_ms: number | null;
  shifts: ShiftDetail[];
}

interface Props {
  scheduleId: string;
  /** Called when user clicks a doctor name in the grid */
  onDoctorClick?: (doctorId: string) => void;
}

/* --------------------------------------------------------------------------
 * Helpers
 * ----------------------------------------------------------------------- */

const SHIFT_ORDER: Record<string, number> = { DAY: 0, EVENING: 1, NIGHT: 2, EXTENDED: 3 };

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

function fatigueBg(score: number | null): string {
  if (score == null) return "";
  if (score >= 70) return "bg-red-50";
  if (score >= 40) return "bg-amber-50";
  return "bg-green-50";
}

function fatigueDot(score: number | null): string {
  if (score == null) return "bg-gray-300";
  if (score >= 70) return "bg-red-500";
  if (score >= 40) return "bg-amber-500";
  return "bg-green-500";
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

function statusBadge(status: string) {
  const map: Record<string, string> = {
    DRAFT: "bg-gray-50 text-gray-600",
    PUBLISHED: "bg-blue-50 text-blue-700",
    ACTIVE: "bg-green-50 text-green-700",
    ARCHIVED: "bg-gray-100 text-gray-400",
  };
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold ${map[status] ?? map.DRAFT}`}
    >
      {status}
    </span>
  );
}

function formatDate(dateStr: string): string {
  const d = new Date(dateStr);
  return d.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });
}

function formatTime(isoStr: string): string {
  const d = new Date(isoStr);
  return d.toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit", hour12: false });
}

/** Group shifts by date string (YYYY-MM-DD) */
function groupByDate(shifts: ShiftDetail[]): Map<string, ShiftDetail[]> {
  const map = new Map<string, ShiftDetail[]>();
  for (const shift of shifts) {
    const dateKey = shift.start_time.slice(0, 10);
    const arr = map.get(dateKey) ?? [];
    arr.push(shift);
    map.set(dateKey, arr);
  }
  // Sort shifts within each day by shift type order
  for (const arr of map.values()) {
    arr.sort((a, b) => (SHIFT_ORDER[a.shift_type] ?? 9) - (SHIFT_ORDER[b.shift_type] ?? 9));
  }
  return map;
}

/* --------------------------------------------------------------------------
 * Component
 * ----------------------------------------------------------------------- */

export default function ScheduleView({ scheduleId, onDoctorClick }: Props) {
  const [data, setData] = useState<ScheduleData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    setLoading(true);
    setError(null);

    api
      .get<ScheduleData>(`/schedules/${scheduleId}`)
      .then((res) => {
        if (mounted) setData(res.data);
      })
      .catch(() => {
        if (mounted) setError("Unable to load schedule.");
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });

    return () => {
      mounted = false;
    };
  }, [scheduleId]);

  if (loading) {
    return (
      <div className="flex items-center justify-center py-12">
        <div className="w-6 h-6 border-2 border-brand-500 border-t-transparent rounded-full animate-spin" />
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-8 text-center">
        <p className="text-sm text-gray-500">{error ?? "No data available."}</p>
      </div>
    );
  }

  const shiftsByDate = groupByDate(data.shifts);
  const sortedDates = [...shiftsByDate.keys()].sort();

  return (
    <div className="space-y-5">
      {/* Header bar */}
      <div className="bg-white rounded-xl border border-gray-200 shadow-sm px-5 py-4">
        <div className="flex items-center justify-between flex-wrap gap-3">
          <div>
            <div className="flex items-center gap-2">
              <h3 className="text-base font-semibold text-gray-900">
                {formatDate(data.period_start)} &mdash; {formatDate(data.period_end)}
              </h3>
              {statusBadge(data.status)}
              {complianceBadge(data.compliance_status)}
            </div>
            <p className="text-xs text-gray-500 mt-1">
              Generated by {data.generated_by.replace(/_/g, " ")}
              {data.solver_duration_ms != null && (
                <span className="text-gray-400"> &middot; {data.solver_duration_ms}ms</span>
              )}
              {data.aggregate_fatigue_score != null && (
                <span className="text-gray-400">
                  {" "}
                  &middot; Avg fatigue: {data.aggregate_fatigue_score}
                </span>
              )}
            </p>
          </div>
          <p className="text-xs text-gray-400">{data.shifts.length} shifts</p>
        </div>
      </div>

      {/* Weekly grid - one card per day */}
      {sortedDates.map((dateKey) => {
        const shifts = shiftsByDate.get(dateKey) ?? [];
        return (
          <div key={dateKey} className="bg-white rounded-xl border border-gray-200 shadow-sm">
            <div className="px-5 py-3 border-b border-gray-100">
              <h4 className="text-sm font-semibold text-gray-900">{formatDate(dateKey)}</h4>
            </div>
            <div className="divide-y divide-gray-50">
              {shifts.map((shift) => (
                <div
                  key={shift.id}
                  className={`px-5 py-3 flex items-center gap-4 ${fatigueBg(shift.assignment?.fatigue_score_at_assignment ?? null)}`}
                >
                  {/* Shift type */}
                  <span
                    className={`inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-medium w-16 justify-center ${shiftTypeBadge(shift.shift_type)}`}
                  >
                    {shift.shift_type}
                  </span>

                  {/* Time */}
                  <span className="text-xs text-gray-600 font-mono w-28">
                    {formatTime(shift.start_time)} - {formatTime(shift.end_time)}
                  </span>

                  {/* Department */}
                  <span className="text-xs text-gray-500 w-28 truncate">{shift.department}</span>

                  {/* Specialization */}
                  {shift.required_specialization && (
                    <span className="text-[10px] text-gray-400 truncate max-w-[120px]">
                      {shift.required_specialization}
                    </span>
                  )}

                  {/* Spacer */}
                  <span className="flex-1" />

                  {/* Assignment */}
                  {shift.assignment ? (
                    <div className="flex items-center gap-2">
                      {/* Fatigue indicator */}
                      <span
                        className={`w-2 h-2 rounded-full ${fatigueDot(shift.assignment.fatigue_score_at_assignment)}`}
                        title={
                          shift.assignment.fatigue_score_at_assignment != null
                            ? `Fatigue: ${shift.assignment.fatigue_score_at_assignment}`
                            : "No fatigue data"
                        }
                      />
                      <button
                        type="button"
                        className="text-xs font-medium text-gray-900 hover:text-brand-600 transition-colors"
                        onClick={() => onDoctorClick?.(shift.assignment!.doctor_id)}
                      >
                        {shift.assignment.doctor_name}
                      </button>
                      <span className="text-[10px] text-gray-400">
                        ({shift.assignment.assignment_source.replace(/_/g, " ")})
                      </span>
                      {shift.assignment.fatigue_score_at_assignment != null && (
                        <span className="text-[10px] text-gray-400 tabular-nums">
                          F:{shift.assignment.fatigue_score_at_assignment}
                        </span>
                      )}
                    </div>
                  ) : (
                    <span className="text-xs text-gray-400 italic">Unassigned</span>
                  )}
                </div>
              ))}
            </div>
          </div>
        );
      })}

      {sortedDates.length === 0 && (
        <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-8 text-center">
          <p className="text-sm text-gray-400">No shifts in this schedule.</p>
        </div>
      )}
    </div>
  );
}
