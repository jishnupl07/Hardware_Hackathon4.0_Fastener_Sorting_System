import { useCallback, useEffect, useState } from "react";
import {
  fetchDeviceCommands,
  fetchDeviceImages,
  fetchDeviceStatus,
  resolveApiUrl,
  sendDeviceCommand,
} from "../services/api";
import { StatusBadge, type BadgeTone } from "../components/StatusBadge";
import type {
  CommandResponse,
  CommandStatus,
  CommandType,
  DeviceStatusResponse,
  ImageMetadataResponse,
} from "../types/api";

const DEFAULT_DEVICE_ID = "esp32-cam-01";

function commandStatusTone(status: CommandStatus): BadgeTone {
  switch (status) {
    case "ACKNOWLEDGED":
      return "success";
    case "DELIVERED":
      return "info";
    case "PENDING":
      return "warning";
    case "FAILED":
      return "danger";
  }
}

function formatTimestamp(ts: string | null): string {
  if (!ts) return "—";
  const date = new Date(ts);
  if (Number.isNaN(date.getTime())) return ts;
  return date.toLocaleString();
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  return `${(bytes / 1024).toFixed(1)} KB`;
}

export function MachineCommunicationPage() {
  const [deviceId, setDeviceId] = useState(DEFAULT_DEVICE_ID);
  const [deviceIdInput, setDeviceIdInput] = useState(DEFAULT_DEVICE_ID);

  const [statusData, setStatusData] = useState<DeviceStatusResponse | null>(null);
  const [images, setImages] = useState<ImageMetadataResponse[]>([]);
  const [commands, setCommands] = useState<CommandResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [sendingType, setSendingType] = useState<CommandType | null>(null);
  const [actionMessage, setActionMessage] = useState<{
    tone: "info" | "danger";
    text: string;
  } | null>(null);

  const loadData = useCallback(
    async (targetDeviceId: string, signal?: AbortSignal) => {
      setLoading(true);
      setError(null);
      try {
        const [statusRes, imagesRes, commandsRes] = await Promise.all([
          fetchDeviceStatus(targetDeviceId, signal),
          fetchDeviceImages(targetDeviceId, 20, signal),
          fetchDeviceCommands(targetDeviceId, 25, signal),
        ]);
        setStatusData(statusRes);
        setImages(imagesRes.images);
        setCommands(commandsRes.commands);
      } catch (err) {
        if (signal?.aborted) return;
        setStatusData(null);
        setImages([]);
        setCommands([]);
        setError(
          err instanceof Error
            ? `Unable to reach backend for device '${targetDeviceId}': ${err.message}`
            : "Unable to load device communication status.",
        );
      } finally {
        if (!signal?.aborted) {
          setLoading(false);
        }
      }
    },
    [],
  );

  useEffect(() => {
    const controller = new AbortController();
    void loadData(deviceId, controller.signal);
    const interval = window.setInterval(() => {
      void loadData(deviceId);
    }, 5000);
    return () => {
      controller.abort();
      window.clearInterval(interval);
    };
  }, [deviceId, loadData]);

  const handleApplyDeviceId = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = deviceIdInput.trim();
    if (!trimmed) return;
    setActionMessage(null);
    setDeviceId(trimmed);
  };

  const handleSendCommand = async (commandType: CommandType) => {
    setSendingType(commandType);
    setActionMessage(null);
    try {
      const created = await sendDeviceCommand(deviceId, commandType);
      setActionMessage({
        tone: "info",
        text: `Queued ${created.command_type} command (${created.command_id}). Waiting for ESP32-CAM to poll and acknowledge.`,
      });
      await loadData(deviceId);
    } catch (err) {
      setActionMessage({
        tone: "danger",
        text:
          err instanceof Error
            ? `Failed to queue ${commandType}: ${err.message}`
            : `Failed to queue ${commandType}.`,
      });
    } finally {
      setSendingType(null);
    }
  };

  const isOnline = statusData?.is_online ?? false;
  const latestImage = images[0] ?? null;

  return (
    <div className="page">
      <section className="toolbar panel">
        <form className="device-selector" onSubmit={handleApplyDeviceId}>
          <label htmlFor="device-id-input" className="device-selector__label">
            Device ID
          </label>
          <input
            id="device-id-input"
            type="text"
            className="text-input mono"
            value={deviceIdInput}
            onChange={(e) => setDeviceIdInput(e.target.value)}
            placeholder="esp32-cam-01"
          />
          <button type="submit" className="btn btn--secondary">
            Load Device
          </button>
        </form>

        <div className="toolbar__actions">
          <button
            type="button"
            className="btn btn--secondary"
            onClick={() => void handleSendCommand("PING")}
            disabled={sendingType !== null}
          >
            {sendingType === "PING" ? "Sending..." : "Send PING"}
          </button>
          <button
            type="button"
            className="btn btn--primary"
            onClick={() => void handleSendCommand("CAPTURE_TEST")}
            disabled={sendingType !== null}
          >
            {sendingType === "CAPTURE_TEST"
              ? "Requesting..."
              : "Request Test Capture"}
          </button>
          <button
            type="button"
            className="btn btn--secondary"
            onClick={() => void loadData(deviceId)}
            disabled={loading}
          >
            {loading ? "Refreshing..." : "Refresh"}
          </button>
        </div>
      </section>

      {error && (
        <div className="alert alert--danger" role="alert">
          {error}
        </div>
      )}

      {actionMessage && (
        <div
          className={`alert alert--${actionMessage.tone}`}
          role="status"
        >
          {actionMessage.text}
        </div>
      )}

      {!error && statusData && !isOnline && (
        <div className="alert alert--warning" role="status">
          ESP32-CAM <strong>{deviceId}</strong> is currently <strong>OFFLINE</strong> (no
          heartbeat within {statusData.heartbeat_timeout_seconds}s). Commands can be queued
          and will be delivered when the device polls next.
        </div>
      )}

      <section className="status-grid" aria-label="Device Communication Status">
        <article className="card">
          <div className="card__header">
            <span className="card__label">Device Connection</span>
            <StatusBadge
              label={isOnline ? "ONLINE" : "OFFLINE"}
              tone={isOnline ? "success" : "danger"}
            />
          </div>
          <p className="card__value mono">{deviceId}</p>
          <p className="card__meta">
            Last heartbeat: {formatTimestamp(statusData?.last_heartbeat ?? null)}
          </p>
        </article>

        <article className="card">
          <div className="card__header">
            <span className="card__label">Camera &amp; Signal</span>
            <StatusBadge
              label={
                statusData?.camera_initialized === true
                  ? "CAMERA OK"
                  : statusData?.camera_initialized === false
                    ? "CAMERA ERR"
                    : "UNKNOWN"
              }
              tone={
                statusData?.camera_initialized === true
                  ? "success"
                  : statusData?.camera_initialized === false
                    ? "danger"
                    : "neutral"
              }
            />
          </div>
          <p className="card__value">
            {statusData?.wifi_rssi != null ? `${statusData.wifi_rssi} dBm` : "—"}
          </p>
          <p className="card__meta">
            Firmware: <span className="mono">{statusData?.firmware_version ?? "—"}</span>
          </p>
        </article>

        <article className="card">
          <div className="card__header">
            <span className="card__label">Images Received</span>
            <StatusBadge label="STAGE 2" tone="info" />
          </div>
          <p className="card__value">{statusData?.images_count ?? images.length}</p>
          <p className="card__meta">
            Last upload: {formatTimestamp(statusData?.last_image_upload ?? null)}
          </p>
        </article>
      </section>

      {statusData?.last_error && (
        <div className="alert alert--danger" role="alert">
          <strong>Last Communication Error:</strong> {statusData.last_error}
        </div>
      )}

      {statusData?.safety_note && (
        <p className="safety-note">{statusData.safety_note}</p>
      )}

      <section className="details-grid">
        <article className="panel">
          <div className="panel__header">
            <h2 className="panel__title">Latest Captured Image</h2>
            {latestImage && (
              <span className="mono text-muted">{latestImage.image_id}</span>
            )}
          </div>
          {latestImage ? (
            <div className="image-preview">
              <img
                src={resolveApiUrl(latestImage.image_url)}
                alt={`Captured by ${latestImage.device_id} (${latestImage.cycle_id})`}
                className="image-preview__img"
              />
              <dl className="kv-list">
                <div className="kv-list__row">
                  <dt>Cycle ID</dt>
                  <dd className="mono">{latestImage.cycle_id}</dd>
                </div>
                <div className="kv-list__row">
                  <dt>Size</dt>
                  <dd className="mono">{formatBytes(latestImage.size_bytes)}</dd>
                </div>
                <div className="kv-list__row">
                  <dt>Received</dt>
                  <dd className="mono">{formatTimestamp(latestImage.received_at)}</dd>
                </div>
                <div className="kv-list__row">
                  <dt>Storage Path</dt>
                  <dd className="mono">{latestImage.relative_path}</dd>
                </div>
              </dl>
            </div>
          ) : (
            <p className="empty-state">
              No JPEG images received from <span className="mono">{deviceId}</span> yet.
            </p>
          )}
        </article>

        <article className="panel">
          <div className="panel__header">
            <h2 className="panel__title">Image Capture History</h2>
            <span className="text-muted">{images.length} shown</span>
          </div>
          {images.length > 0 ? (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Image ID</th>
                    <th>Cycle</th>
                    <th>Size</th>
                    <th>Received</th>
                  </tr>
                </thead>
                <tbody>
                  {images.map((img) => (
                    <tr key={img.image_id}>
                      <td className="mono">{img.image_id}</td>
                      <td className="mono">{img.cycle_id}</td>
                      <td className="mono">{formatBytes(img.size_bytes)}</td>
                      <td>{formatTimestamp(img.received_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="empty-state">No image uploads recorded yet.</p>
          )}
        </article>
      </section>

      <article className="panel">
        <div className="panel__header">
          <h2 className="panel__title">Command History (Test Commands Only)</h2>
          <span className="text-muted">{commands.length} shown</span>
        </div>
        {commands.length > 0 ? (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Command ID</th>
                  <th>Type</th>
                  <th>Status</th>
                  <th>Created</th>
                  <th>Acknowledged</th>
                  <th>Message</th>
                </tr>
              </thead>
              <tbody>
                {commands.map((cmd) => (
                  <tr key={cmd.command_id}>
                    <td className="mono">{cmd.command_id}</td>
                    <td className="mono">{cmd.command_type}</td>
                    <td>
                      <StatusBadge
                        label={cmd.status}
                        tone={commandStatusTone(cmd.status)}
                      />
                    </td>
                    <td>{formatTimestamp(cmd.created_at)}</td>
                    <td>{formatTimestamp(cmd.acknowledged_at)}</td>
                    <td>{cmd.ack_message ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="empty-state">
            No test commands sent to <span className="mono">{deviceId}</span> yet.
          </p>
        )}
      </article>
    </div>
  );
}
