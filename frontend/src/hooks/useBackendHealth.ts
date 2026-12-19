import { useCallback, useEffect, useState } from "react";
import { fetchHealth, fetchSystemInfo } from "../services/api";
import type {
  BackendConnectionState,
  HealthResponse,
  SystemInfoResponse,
} from "../types/api";

export interface BackendHealthResult {
  connectionState: BackendConnectionState;
  health: HealthResponse | null;
  systemInfo: SystemInfoResponse | null;
  error: string | null;
  lastChecked: string | null;
  refresh: () => void;
}

export function useBackendHealth(): BackendHealthResult {
  const [connectionState, setConnectionState] = useState<BackendConnectionState>("checking");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [systemInfo, setSystemInfo] = useState<SystemInfoResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [lastChecked, setLastChecked] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  const refresh = useCallback(() => {
    setAttempt((prev) => prev + 1);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    const checkBackend = async () => {
      setConnectionState("checking");
      setError(null);

      try {
        const healthData = await fetchHealth(controller.signal);
        if (!active) return;

        setHealth(healthData);
        setConnectionState("connected");
        setLastChecked(new Date().toLocaleTimeString());

        try {
          const infoData = await fetchSystemInfo(controller.signal);
          if (active) {
            setSystemInfo(infoData);
          }
        } catch {
          if (active) {
            setSystemInfo(null);
          }
        }
      } catch (err) {
        if (!active || controller.signal.aborted) return;

        setHealth(null);
        setSystemInfo(null);
        setConnectionState("unreachable");
        setLastChecked(new Date().toLocaleTimeString());
        setError(err instanceof Error ? err.message : "Unable to reach backend");
      }
    };

    void checkBackend();

    return () => {
      active = false;
      controller.abort();
    };
  }, [attempt]);

  return {
    connectionState,
    health,
    systemInfo,
    error,
    lastChecked,
    refresh,
  };
}
