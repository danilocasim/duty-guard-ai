import { useEffect, useState } from "react";

import api from "../services/api";
import { Doctor } from "../types";

interface CurrentFatigue {
  risk_score: number | null;
  risk_level: "LOW" | "MODERATE" | "HIGH" | null;
  contributing_factors?: unknown[];
}

interface UpcomingShift {
  shift_id: string;
  date: string;
  shift_type: string;
  department: string;
  start_time: string;
  end_time: string;
}

interface MeUser {
  id: string;
  email: string;
  role: string;
}

interface MeResponse {
  user: MeUser;
  doctor: Doctor | null;
  current_fatigue: CurrentFatigue | null;
  upcoming_shifts: UpcomingShift[];
}

function riskBadge(level: string | null) {
  const styles: Record<string, string> = {
    LOW: "bg-risk-low/10 text-risk-low",
    MODERATE: "bg-risk-moderate/10 text-risk-moderate",
    HIGH: "bg-risk-high/10 text-risk-high",
  };
  const cls = level ? (styles[level] ?? "bg-gray-100 text-gray-500") : "bg-gray-100 text-gray-500";
  return (
    <span
      className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold ${cls}`}
    >
      {level ?? "N/A"}
    </span>
  );
}

function MyDashboard() {
  const [data, setData] = useState<MeResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let isMounted = true;
    api
      .get<MeResponse>("/me")
      .then((response) => {
        if (isMounted) {
          setData(response.data);
        }
      })
      .catch(() => {
        if (isMounted) {
          setError("Unable to load your profile.");
        }
      });

    return () => {
      isMounted = false;
    };
  }, []);

  if (error) {
    return (
      <div className="rounded-lg bg-red-50 border border-red-200 p-4 text-red-700 text-sm">
        {error}
      </div>
    );
  }

  if (!data) {
    return (
      <div className="flex items-center justify-center py-20">
        <svg className="animate-spin h-6 w-6 text-brand-600 mr-3" viewBox="0 0 24 24" fill="none">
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
        <span className="text-sm text-gray-500">Loading your dashboard…</span>
      </div>
    );
  }

  // Non-doctor user view (ADMIN / IT_STAFF)
  if (!data.doctor) {
    return (
      <div>
        <div className="mb-8">
          <h1 className="text-2xl font-bold text-gray-900">My Dashboard</h1>
          <p className="mt-1 text-sm text-gray-500">
            {data.user.email} — {data.user.role.replace(/_/g, " ")}
          </p>
        </div>
        <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-8 text-center">
          <svg
            className="mx-auto w-12 h-12 text-gray-200"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            strokeWidth={1}
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              d="M15.75 6a3.75 3.75 0 11-7.5 0 3.75 3.75 0 017.5 0zM4.501 20.118a7.5 7.5 0 0114.998 0A17.933 17.933 0 0112 21.75c-2.676 0-5.216-.584-7.499-1.632z"
            />
          </svg>
          <h2 className="mt-4 text-base font-semibold text-gray-900">No Doctor Profile</h2>
          <p className="mt-1 text-sm text-gray-500">
            You are logged in as{" "}
            <span className="font-medium">{data.user.role.replace(/_/g, " ")}</span>. Fatigue
            tracking and shift schedules are available for doctor accounts.
          </p>
          <p className="mt-4 text-xs text-gray-400">
            Use the admin Dashboard, Schedules, and Compliance pages to manage the platform.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div>
      {/* Header */}
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-gray-900">My Dashboard</h1>
        <p className="mt-1 text-sm text-gray-500">
          Dr. {data.doctor.first_name} {data.doctor.last_name} — Personal overview &amp; fatigue
          status
        </p>
      </div>

      {/* Cards grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-8">
        {/* Fatigue Score Card */}
        <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-6 lg:col-span-1">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold text-gray-700 uppercase tracking-wider">
              Fatigue Status
            </h2>
            <svg
              className="w-5 h-5 text-gray-400"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
              strokeWidth={1.5}
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                d="M3 13.125C3 12.504 3.504 12 4.125 12h2.25c.621 0 1.125.504 1.125 1.125v6.75C7.5 20.496 6.996 21 6.375 21h-2.25A1.125 1.125 0 013 19.875v-6.75zM9.75 8.625c0-.621.504-1.125 1.125-1.125h2.25c.621 0 1.125.504 1.125 1.125v11.25c0 .621-.504 1.125-1.125 1.125h-2.25a1.125 1.125 0 01-1.125-1.125V8.625zM16.5 4.125c0-.621.504-1.125 1.125-1.125h2.25C20.496 3 21 3.504 21 4.125v15.75c0 .621-.504 1.125-1.125 1.125h-2.25a1.125 1.125 0 01-1.125-1.125V4.125z"
              />
            </svg>
          </div>
          {data.current_fatigue ? (
            <div className="space-y-3">
              <div className="flex items-end gap-3">
                <span className="text-4xl font-bold text-gray-900">
                  {data.current_fatigue.risk_score ?? "—"}
                </span>
                <span className="text-sm text-gray-400 pb-1">/ 100</span>
              </div>
              <div>{riskBadge(data.current_fatigue.risk_level)}</div>
              {/* Visual bar */}
              <div className="w-full h-2 bg-gray-100 rounded-full overflow-hidden">
                <div
                  className={`h-full rounded-full transition-all ${
                    data.current_fatigue.risk_level === "HIGH"
                      ? "bg-risk-high"
                      : data.current_fatigue.risk_level === "MODERATE"
                        ? "bg-risk-moderate"
                        : "bg-risk-low"
                  }`}
                  style={{ width: `${Math.min(data.current_fatigue.risk_score ?? 0, 100)}%` }}
                />
              </div>
            </div>
          ) : (
            <div className="text-center py-6">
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
                  d="M3 13.125C3 12.504 3.504 12 4.125 12h2.25c.621 0 1.125.504 1.125 1.125v6.75C7.5 20.496 6.996 21 6.375 21h-2.25A1.125 1.125 0 013 19.875v-6.75zM9.75 8.625c0-.621.504-1.125 1.125-1.125h2.25c.621 0 1.125.504 1.125 1.125v11.25c0 .621-.504 1.125-1.125 1.125h-2.25a1.125 1.125 0 01-1.125-1.125V8.625zM16.5 4.125c0-.621.504-1.125 1.125-1.125h2.25C20.496 3 21 3.504 21 4.125v15.75c0 .621-.504 1.125-1.125 1.125h-2.25a1.125 1.125 0 01-1.125-1.125V4.125z"
                />
              </svg>
              <p className="mt-2 text-sm text-gray-400">No fatigue assessment available yet.</p>
            </div>
          )}
        </div>

        {/* Upcoming Shifts Card */}
        <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-6 lg:col-span-2">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold text-gray-700 uppercase tracking-wider">
              Upcoming Shifts
            </h2>
            <span className="text-xs bg-brand-50 text-brand-700 px-2 py-0.5 rounded-full font-medium">
              {data.upcoming_shifts.length} shift{data.upcoming_shifts.length !== 1 ? "s" : ""}
            </span>
          </div>
          {data.upcoming_shifts.length === 0 ? (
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
                  d="M6.75 3v2.25M17.25 3v2.25M3 18.75V7.5a2.25 2.25 0 012.25-2.25h13.5A2.25 2.25 0 0121 7.5v11.25m-18 0A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75m-18 0v-7.5A2.25 2.25 0 015.25 9h13.5A2.25 2.25 0 0121 11.25v7.5"
                />
              </svg>
              <p className="mt-2 text-sm text-gray-400">No upcoming shifts scheduled.</p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-gray-100">
                    <th className="text-left py-2 px-3 text-xs font-medium text-gray-500 uppercase">
                      Date
                    </th>
                    <th className="text-left py-2 px-3 text-xs font-medium text-gray-500 uppercase">
                      Shift
                    </th>
                    <th className="text-left py-2 px-3 text-xs font-medium text-gray-500 uppercase">
                      Department
                    </th>
                    <th className="text-left py-2 px-3 text-xs font-medium text-gray-500 uppercase">
                      Time
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-50">
                  {data.upcoming_shifts.map((shift) => (
                    <tr key={shift.shift_id} className="hover:bg-gray-50 transition-colors">
                      <td className="py-2.5 px-3 text-gray-900 font-medium">{shift.date}</td>
                      <td className="py-2.5 px-3">
                        <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-brand-50 text-brand-700">
                          {shift.shift_type}
                        </span>
                      </td>
                      <td className="py-2.5 px-3 text-gray-600">{shift.department}</td>
                      <td className="py-2.5 px-3 text-gray-500 text-xs">
                        {shift.start_time} – {shift.end_time}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export default MyDashboard;
