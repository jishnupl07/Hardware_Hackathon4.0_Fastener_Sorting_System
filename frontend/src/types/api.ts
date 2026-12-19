export interface HealthResponse {
  app_name: string;
  status: string;
  version: string;
  timestamp: string;
}

export interface SystemInfoResponse {
  app_name: string;
  api_version: string;
  environment: string;
  development_phase: string;
  host: string;
  port: number;
  storage_backend: string;
  machine_connected: boolean;
  machine_status: string;
  timestamp: string;
}

export interface DeviceStatusResponse {
  device_id: string;
  connection_state: "online" | "offline";
  is_online: boolean;
  last_heartbeat: string | null;
  heartbeat_timeout_seconds: number;
  firmware_version: string | null;
  wifi_rssi: number | null;
  camera_initialized: boolean | null;
  last_image_upload: string | null;
  last_error: string | null;
  images_count: number;
  safety_note: string;
}

export interface ImageMetadataResponse {
  image_id: string;
  device_id: string;
  cycle_id: string;
  relative_path: string;
  image_url: string;
  content_type: string;
  size_bytes: number;
  sha256: string;
  source_endpoint: string;
  received_at: string;
}

export interface ImageListResponse {
  device_id: string;
  total: number;
  images: ImageMetadataResponse[];
}

export interface ClassificationResultResponse {
  classification_id: string;
  cycle_id: string;
  image_id: string;
  device_id: string;
  classification: string;
  confidence_note: string;
  classification_status: string;
  destination_bin: string;
  processing_time: number;
  method: string;
  total_detected: number;
  counts: Record<string, number>;
  classified_at: string;
}

export interface ClassificationListResponse {
  device_id: string;
  total: number;
  classifications: ClassificationResultResponse[];
}

export type CommandType = "PING" | "CAPTURE_TEST" | "DISPENSE_PERMISSION";
export type CommandStatus = "PENDING" | "DELIVERED" | "ACKNOWLEDGED" | "FAILED";

export interface CommandResponse {
  command_id: string;
  device_id: string;
  cycle_id: string | null;
  command_type: CommandType;
  classification: string | null;
  destination_bin: string | null;
  payload: Record<string, unknown>;
  status: CommandStatus;
  delivery_attempts: number;
  created_at: string;
  delivered_at: string | null;
  acknowledged_at: string | null;
  ack_message: string | null;
  result_image_id: string | null;
  cycle_completed: boolean;
}

export interface CommandListResponse {
  device_id: string;
  total: number;
  commands: CommandResponse[];
}

export interface SortingEventResponse {
  sorting_event_id: string;
  cycle_id: string | null;
  device_id: string;
  image_id: string | null;
  command_id: string | null;
  classification: string | null;
  destination_bin: string | null;
  outcome: string;
  reported_by_firmware: boolean;
  notes: string | null;
  timestamp: string;
}

export interface SortingEventListResponse {
  device_id: string;
  total: number;
  events: SortingEventResponse[];
}

export interface MachineStateResponse extends DeviceStatusResponse {
  current_cycle_id: string | null;
  machine_state: string;
  bo_motor_state: string;
  inspection_shutter_state: string;
  chute_destination: string | null;
  current_classification: ClassificationResultResponse | null;
  last_captured_image: ImageMetadataResponse | null;
  last_command: CommandResponse | null;
  last_acknowledgement: CommandResponse | null;
  cycle_completion_status: string;
  faults: string[];
}

export type BackendConnectionState = "checking" | "connected" | "unreachable";

export interface NavItem {
  id: string;
  label: string;
  description: string;
}
