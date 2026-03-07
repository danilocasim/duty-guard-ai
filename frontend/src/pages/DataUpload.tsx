import { useCallback, useEffect, useRef, useState } from "react";
import api from "../services/api";
import { getHospitalId } from "../services/auth";

const DATA_TYPES = [
  {
    value: "HISTORICAL_ROSTER",
    label: "Historical Roster",
    desc: "Doctor shift history (CSV/XLSX/JSON)",
  },
  {
    value: "PATIENT_INFLOW",
    label: "Patient Inflow",
    desc: "Admission & emergency counts per department",
  },
  { value: "REST_COMPLIANCE", label: "Rest Compliance", desc: "Doctor rest-hour compliance logs" },
  { value: "SHIFT_SWAPS", label: "Shift Swaps", desc: "Historical shift swap records" },
  { value: "ABSENCES", label: "Absences", desc: "Doctor absence records" },
] as const;

const FORMAT_GUIDANCE: Record<string, { columns: string[]; example: string }> = {
  HISTORICAL_ROSTER: {
    columns: [
      "doctor_email",
      "shift_date",
      "start_time",
      "end_time",
      "department_name",
      "shift_type (optional)",
    ],
    example: "doctor@hospital.ph,2025-01-15,07:00,19:00,Emergency,DAY",
  },
  PATIENT_INFLOW: {
    columns: [
      "department_name",
      "period_start",
      "period_end",
      "admission_count",
      "emergency_count",
      "average_acuity (optional)",
    ],
    example: "Emergency,2025-01-01 00:00,2025-01-01 08:00,45,12,3.2",
  },
  REST_COMPLIANCE: {
    columns: ["doctor_email", "date", "rest_hours", "compliant", "notes (optional)"],
    example: "doctor@hospital.ph,2025-01-15,10.5,true,",
  },
  SHIFT_SWAPS: {
    columns: [
      "requesting_doctor_email",
      "target_doctor_email",
      "original_shift_date",
      "target_shift_date",
      "status",
      "reason (optional)",
    ],
    example: "doc1@hospital.ph,doc2@hospital.ph,2025-01-15,2025-01-16,APPROVED,Family event",
  },
  ABSENCES: {
    columns: ["doctor_email", "start_date", "end_date", "absence_type", "reason (optional)"],
    example: "doctor@hospital.ph,2025-01-20,2025-01-22,SICK_LEAVE,Flu",
  },
};

interface UploadResult {
  job_id: string;
  status: string;
  filename: string;
  data_type: string;
}

interface JobDetail {
  id: string;
  status: string;
  data_type: string;
  source_filename: string;
  total_records: number;
  accepted_records: number;
  rejected_records: number;
  quarantined_records: number;
  error_summary:
    | { error_type: string; field: string; count: number; affected_rows: number[] }[]
    | null;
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

type DataTypeValue = (typeof DATA_TYPES)[number]["value"];

export default function DataUpload() {
  const [dataType, setDataType] = useState<DataTypeValue>(DATA_TYPES[0].value);
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [result, setResult] = useState<UploadResult | null>(null);
  const [jobDetail, setJobDetail] = useState<JobDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [jobs, setJobs] = useState<JobDetail[]>([]);
  const [loadingJobs, setLoadingJobs] = useState(true);
  const pollingRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // Load job history on mount
  useEffect(() => {
    loadJobs();
  }, []);

  const loadJobs = async () => {
    setLoadingJobs(true);
    try {
      const res = await api.get(`/hospitals/${getHospitalId()}/ingestion/jobs`);
      setJobs(res.data.data ?? []);
    } catch {
      // silent
    } finally {
      setLoadingJobs(false);
    }
  };

  // Poll job status after upload
  const pollJob = useCallback((jobId: string) => {
    if (pollingRef.current) clearInterval(pollingRef.current);
    pollingRef.current = setInterval(async () => {
      try {
        const res = await api.get(`/ingestion/jobs/${jobId}`);
        const job: JobDetail = res.data.data;
        setJobDetail(job);
        if (job.status !== "PROCESSING") {
          if (pollingRef.current) clearInterval(pollingRef.current);
          pollingRef.current = null;
          loadJobs(); // refresh list
        }
      } catch {
        if (pollingRef.current) clearInterval(pollingRef.current);
        pollingRef.current = null;
      }
    }, 2000);
  }, []);

  useEffect(() => {
    return () => {
      if (pollingRef.current) clearInterval(pollingRef.current);
    };
  }, []);

  const handleUpload = async () => {
    if (!file) return;
    setUploading(true);
    setError(null);
    setResult(null);
    setJobDetail(null);
    setUploadProgress(0);

    const formData = new FormData();
    formData.append("file", file);
    formData.append("data_type", dataType);

    try {
      const res = await api.post(`/hospitals/${getHospitalId()}/ingestion/upload`, formData, {
        headers: { "Content-Type": "multipart/form-data" },
        onUploadProgress: (e) => {
          if (e.total) setUploadProgress(Math.round((e.loaded / e.total) * 100));
        },
      });
      const data: UploadResult = res.data.data;
      setResult(data);
      pollJob(data.job_id);
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
        "Upload failed";
      setError(msg);
    } finally {
      setUploading(false);
    }
  };

  const guidance = FORMAT_GUIDANCE[dataType];

  return (
    <div className="space-y-8">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Data Upload</h1>
        <p className="text-sm text-gray-500 mt-1">
          Upload historical data files (CSV, XLSX, or JSON) for ingestion into the platform.
        </p>
      </div>

      {/* Upload Form */}
      <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6 space-y-6">
        <h2 className="text-lg font-semibold text-gray-900">Upload File</h2>

        {/* Data Type selector */}
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-2">Data Type</label>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {DATA_TYPES.map((dt) => (
              <button
                key={dt.value}
                type="button"
                onClick={() => setDataType(dt.value)}
                className={`text-left p-3 rounded-lg border-2 transition-colors ${
                  dataType === dt.value
                    ? "border-brand-500 bg-brand-50"
                    : "border-gray-200 hover:border-gray-300"
                }`}
              >
                <span className="block text-sm font-medium text-gray-900">{dt.label}</span>
                <span className="block text-xs text-gray-500 mt-0.5">{dt.desc}</span>
              </button>
            ))}
          </div>
        </div>

        {/* Format guidance */}
        {guidance && (
          <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
            <h3 className="text-sm font-medium text-blue-900 mb-2">Expected Columns</h3>
            <div className="flex flex-wrap gap-1.5 mb-3">
              {guidance.columns.map((col) => (
                <span
                  key={col}
                  className="px-2 py-0.5 bg-blue-100 text-blue-800 text-xs font-mono rounded"
                >
                  {col}
                </span>
              ))}
            </div>
            <p className="text-xs text-blue-700">
              <span className="font-medium">Example row:</span>{" "}
              <code className="bg-blue-100 px-1 py-0.5 rounded">{guidance.example}</code>
            </p>
          </div>
        )}

        {/* File input */}
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-2">File</label>
          <div className="flex items-center gap-4">
            <label className="flex items-center gap-2 px-4 py-2 bg-white border border-gray-300 rounded-lg cursor-pointer hover:bg-gray-50 transition-colors">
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
                  d="M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5m-13.5-9L12 3m0 0l4.5 4.5M12 3v13.5"
                />
              </svg>
              <span className="text-sm text-gray-600">Choose file</span>
              <input
                type="file"
                className="hidden"
                accept=".csv,.xlsx,.xls,.json"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              />
            </label>
            {file && (
              <span className="text-sm text-gray-700 truncate max-w-xs">
                {file.name} ({(file.size / 1024).toFixed(1)} KB)
              </span>
            )}
          </div>
        </div>

        {/* Upload button + progress */}
        <div className="flex items-center gap-4">
          <button
            type="button"
            disabled={!file || uploading}
            onClick={handleUpload}
            className="px-6 py-2.5 bg-brand-600 text-white text-sm font-medium rounded-lg hover:bg-brand-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
          >
            {uploading ? "Uploading…" : "Upload & Process"}
          </button>
          {uploading && uploadProgress > 0 && (
            <div className="flex-1 max-w-xs">
              <div className="h-2 bg-gray-200 rounded-full overflow-hidden">
                <div
                  className="h-full bg-brand-500 rounded-full transition-all duration-300"
                  style={{ width: `${uploadProgress}%` }}
                />
              </div>
              <span className="text-xs text-gray-500 mt-1">{uploadProgress}%</span>
            </div>
          )}
        </div>

        {/* Error */}
        {error && (
          <div className="p-4 bg-red-50 border border-red-200 rounded-lg">
            <p className="text-sm text-red-800">{error}</p>
          </div>
        )}

        {/* Upload result / Job status */}
        {(result || jobDetail) && (
          <div className="border border-gray-200 rounded-lg p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-gray-900">
                Job: {result?.filename ?? jobDetail?.source_filename}
              </h3>
              {statusBadge(jobDetail?.status ?? result?.status ?? "")}
            </div>

            {jobDetail && (
              <>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  <Stat label="Total Records" value={jobDetail.total_records} />
                  <Stat label="Accepted" value={jobDetail.accepted_records} color="green" />
                  <Stat label="Quarantined" value={jobDetail.quarantined_records} color="amber" />
                  <Stat label="Rejected" value={jobDetail.rejected_records} color="red" />
                </div>

                {/* Error details */}
                {jobDetail.error_summary && jobDetail.error_summary.length > 0 && (
                  <div>
                    <h4 className="text-xs font-medium text-gray-600 mb-2 uppercase tracking-wide">
                      Validation Errors
                    </h4>
                    <div className="bg-gray-50 rounded-lg overflow-hidden">
                      <table className="min-w-full text-xs">
                        <thead>
                          <tr className="bg-gray-100">
                            <th className="px-3 py-2 text-left font-medium text-gray-600">Type</th>
                            <th className="px-3 py-2 text-left font-medium text-gray-600">Field</th>
                            <th className="px-3 py-2 text-right font-medium text-gray-600">
                              Count
                            </th>
                            <th className="px-3 py-2 text-left font-medium text-gray-600">
                              Affected Rows
                            </th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-gray-200">
                          {jobDetail.error_summary.map((e, i) => (
                            <tr key={i}>
                              <td className="px-3 py-2 text-gray-900">{e.error_type}</td>
                              <td className="px-3 py-2 font-mono text-gray-700">{e.field}</td>
                              <td className="px-3 py-2 text-right text-gray-900">{e.count}</td>
                              <td className="px-3 py-2 text-gray-500">
                                {e.affected_rows.slice(0, 10).join(", ")}
                                {e.affected_rows.length > 10 && "…"}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </>
            )}
          </div>
        )}
      </div>

      {/* Job History */}
      <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6">
        <h2 className="text-lg font-semibold text-gray-900 mb-4">Upload History</h2>
        {loadingJobs ? (
          <p className="text-sm text-gray-500">Loading…</p>
        ) : jobs.length === 0 ? (
          <p className="text-sm text-gray-500">No uploads yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm">
              <thead>
                <tr className="border-b border-gray-200">
                  <th className="px-3 py-2 text-left font-medium text-gray-600">File</th>
                  <th className="px-3 py-2 text-left font-medium text-gray-600">Type</th>
                  <th className="px-3 py-2 text-left font-medium text-gray-600">Status</th>
                  <th className="px-3 py-2 text-right font-medium text-gray-600">Total</th>
                  <th className="px-3 py-2 text-right font-medium text-gray-600">Accepted</th>
                  <th className="px-3 py-2 text-right font-medium text-gray-600">Quarantined</th>
                  <th className="px-3 py-2 text-left font-medium text-gray-600">Started</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {jobs.map((j) => (
                  <tr key={j.id} className="hover:bg-gray-50">
                    <td className="px-3 py-2 text-gray-900 font-medium truncate max-w-[200px]">
                      {j.source_filename}
                    </td>
                    <td className="px-3 py-2 text-gray-700">{j.data_type.replace(/_/g, " ")}</td>
                    <td className="px-3 py-2">{statusBadge(j.status)}</td>
                    <td className="px-3 py-2 text-right text-gray-900">{j.total_records}</td>
                    <td className="px-3 py-2 text-right text-green-700">{j.accepted_records}</td>
                    <td className="px-3 py-2 text-right text-amber-700">{j.quarantined_records}</td>
                    <td className="px-3 py-2 text-gray-500 text-xs">
                      {j.started_at ? new Date(j.started_at).toLocaleString() : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

function Stat({ label, value, color }: { label: string; value: number; color?: string }) {
  const textColor = color ? `text-${color}-700` : "text-gray-900";
  return (
    <div className="bg-gray-50 rounded-lg p-3">
      <span className="block text-xs text-gray-500">{label}</span>
      <span className={`block text-lg font-bold ${textColor}`}>{value}</span>
    </div>
  );
}
