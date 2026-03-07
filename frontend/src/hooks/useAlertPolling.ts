import { useCallback, useEffect, useRef, useState } from "react";

import api from "../services/api";

/* --------------------------------------------------------------------------
 * Types
 * ----------------------------------------------------------------------- */

interface PolledAlert {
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

interface UseAlertPollingOptions {
  /** Hospital UUID to poll alerts for */
  hospitalId: string;
  /** Polling interval in milliseconds (default: 30 000) */
  intervalMs?: number;
  /** Only poll alerts with this status (default: "ACTIVE") */
  status?: string;
  /** Whether polling is enabled (default: true) */
  enabled?: boolean;
}

interface UseAlertPollingResult {
  /** Current list of polled alerts */
  alerts: PolledAlert[];
  /** Number of active alerts */
  count: number;
  /** Whether we have new alerts since last acknowledged check */
  hasNew: boolean;
  /** Mark all current alerts as "seen" (resets hasNew) */
  markSeen: () => void;
  /** Last successful poll timestamp (ISO string) */
  lastPollAt: string | null;
  /** Any error from the last poll */
  error: string | null;
}

/* --------------------------------------------------------------------------
 * Hook
 * ----------------------------------------------------------------------- */

export function useAlertPolling({
  hospitalId,
  intervalMs = 30_000,
  status = "ACTIVE",
  enabled = true,
}: UseAlertPollingOptions): UseAlertPollingResult {
  const [alerts, setAlerts] = useState<PolledAlert[]>([]);
  const [lastPollAt, setLastPollAt] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [hasNew, setHasNew] = useState(false);

  // Track previously seen alert IDs to detect new ones
  const seenIdsRef = useRef<Set<string>>(new Set());
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const poll = useCallback(async () => {
    if (!hospitalId) return;

    try {
      const params: Record<string, string | number> = { page: 1, page_size: 50 };
      if (status) params.status = status;

      const res = await api.get<{ data: PolledAlert[]; meta: { total_count: number } }>(
        `/hospitals/${hospitalId}/alerts`,
        { params }
      );

      const fetched = res.data.data ?? [];
      setAlerts(fetched);
      setLastPollAt(new Date().toISOString());
      setError(null);

      // Check for new alerts not previously seen
      const newIds = fetched.filter((a) => !seenIdsRef.current.has(a.id));
      if (newIds.length > 0) {
        setHasNew(true);
      }
    } catch {
      setError("Alert polling failed");
    }
  }, [hospitalId, status]);

  // Start / stop polling
  useEffect(() => {
    if (!enabled) {
      if (timerRef.current) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }
      return;
    }

    // Initial poll
    poll();

    // Set up interval
    timerRef.current = setInterval(poll, intervalMs);

    return () => {
      if (timerRef.current) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }
    };
  }, [enabled, poll, intervalMs]);

  const markSeen = useCallback(() => {
    seenIdsRef.current = new Set(alerts.map((a) => a.id));
    setHasNew(false);
  }, [alerts]);

  return {
    alerts,
    count: alerts.length,
    hasNew,
    markSeen,
    lastPollAt,
    error,
  };
}
