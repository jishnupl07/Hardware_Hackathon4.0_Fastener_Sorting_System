import type {
  ClassificationListResponse,
  ClassificationResultResponse,
  CommandListResponse,
  CommandResponse,
  CommandType,
  DeviceStatusResponse,
  HealthResponse,
  ImageListResponse,
  MachineStateResponse,
  SortingEventListResponse,
  SystemInfoResponse,
} from "../types/api";

const rawBaseUrl = import.meta.env.VITE_API_BASE_URL;
export const API_BASE_URL = (rawBaseUrl || "http://localhost:8000").replace(/\/+$/, "");

async function fetchJson<T>(
  path: string,
  options?: RequestInit,
): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers: {
      Accept: "application/json",
      ...(options?.headers ?? {}),
    },
  });

  if (!response.ok) {
    let detail = `HTTP ${response.status} ${response.statusText}`;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body.detail) {
        detail = `${detail}: ${body.detail}`;
      }
    } catch {
      // Keep HTTP status message
    }
    throw new Error(detail);
  }

  return (await response.json()) as T;
}

export function resolveApiUrl(relativePath: string): string {
  return `${API_BASE_URL}${relativePath}`;
}

export function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return fetchJson<HealthResponse>("/api/v1/health", { signal });
}

export function fetchSystemInfo(signal?: AbortSignal): Promise<SystemInfoResponse> {
  return fetchJson<SystemInfoResponse>("/api/v1/system/info", { signal });
}

export function fetchDeviceStatus(
  deviceId: string,
  signal?: AbortSignal,
): Promise<DeviceStatusResponse> {
  return fetchJson<DeviceStatusResponse>(
    `/api/v1/devices/${encodeURIComponent(deviceId)}/status`,
    { signal },
  );
}

export function fetchMachineState(
  deviceId: string,
  signal?: AbortSignal,
): Promise<MachineStateResponse> {
  return fetchJson<MachineStateResponse>(
    `/api/v1/devices/${encodeURIComponent(deviceId)}/machine-state`,
    { signal },
  );
}

export function fetchDeviceImages(
  deviceId: string,
  limit = 20,
  signal?: AbortSignal,
): Promise<ImageListResponse> {
  return fetchJson<ImageListResponse>(
    `/api/v1/devices/${encodeURIComponent(deviceId)}/images?limit=${limit}`,
    { signal },
  );
}

export function classifyDeviceImage(
  deviceId: string,
  imageId: string,
): Promise<ClassificationResultResponse> {
  return fetchJson<ClassificationResultResponse>(
    `/api/v1/devices/${encodeURIComponent(deviceId)}/images/${encodeURIComponent(imageId)}/classify`,
    { method: "POST" },
  );
}

export function fetchDeviceClassifications(
  deviceId: string,
  limit = 25,
  signal?: AbortSignal,
): Promise<ClassificationListResponse> {
  return fetchJson<ClassificationListResponse>(
    `/api/v1/devices/${encodeURIComponent(deviceId)}/classifications?limit=${limit}`,
    { signal },
  );
}

export function fetchSortingEvents(
  deviceId: string,
  limit = 25,
  signal?: AbortSignal,
): Promise<SortingEventListResponse> {
  return fetchJson<SortingEventListResponse>(
    `/api/v1/devices/${encodeURIComponent(deviceId)}/sorting-events?limit=${limit}`,
    { signal },
  );
}

export function fetchDeviceCommands(
  deviceId: string,
  limit = 25,
  signal?: AbortSignal,
): Promise<CommandListResponse> {
  return fetchJson<CommandListResponse>(
    `/api/v1/devices/${encodeURIComponent(deviceId)}/commands?limit=${limit}`,
    { signal },
  );
}

export function sendDeviceCommand(
  deviceId: string,
  commandType: CommandType,
  extras?: {
    cycle_id?: string;
    classification?: string;
    destination_bin?: string;
  },
): Promise<CommandResponse> {
  return fetchJson<CommandResponse>(
    `/api/v1/devices/${encodeURIComponent(deviceId)}/commands`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        command_type: commandType,
        ...extras,
      }),
    },
  );
}
