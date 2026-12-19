import { useCallback, useEffect, useState } from "react";
import {
  classifyDeviceImage,
  fetchDeviceClassifications,
  fetchDeviceCommands,
  fetchDeviceImages,
  fetchMachineState,
  fetchSortingEvents,
  resolveApiUrl,
  sendDeviceCommand,
} from "../services/api";
import { StatusBadge, type BadgeTone } from "../components/StatusBadge";
import type {
  ClassificationResultResponse,
  CommandResponse,
  CommandStatus,
  ImageMetadataResponse,
  MachineStateResponse,
  SortingEventResponse,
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

function classTone(label: string | null | undefined): BadgeTone {
  if (label === "M3" || label === "M4") return "success";
  if (label === "UNCERTAIN") return "warning";
  return "neutral";
}

function formatTimestamp(ts: string | null | undefined): string {
  if (!ts) return "—";
  const date = new Date(ts);
  if (Number.isNaN(date.getTime())) return ts;
  return date.toLocaleString();
}

export function AutomaticSortingPage() {
  const [deviceId] = useState(DEFAULT_DEVICE_ID);
  const [machineState, setMachineState] = useState<MachineStateResponse | null>(null);
  const [images, setImages] = useState<ImageMetadataResponse[]>([]);
  const [classifications, setClassifications] = useState<ClassificationResultResponse[]>([]);
  const [commands, setCommands] = useState<CommandResponse[]>([]);
  const [sortingEvents, setSortingEvents] = useState<SortingEventResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<{ tone: "info" | "danger"; text: string } | null>(
    null,
  );
  const [working, setWorking] = useState(false);

  const loadData = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    try {
      const [stateRes, imgRes, clsRes, cmdRes, srtRes] = await Promise.all([
        fetchMachineState(deviceId, signal),
        fetchDeviceImages(deviceId, 10, signal),
        fetchDeviceClassifications(deviceId, 15, signal),
        fetchDeviceCommands(deviceId, 15, signal),
        fetchSortingEvents(deviceId, 20, signal),
      ]);
      setMachineState(stateRes);
      setImages(imgRes.images);
      setClassifications(clsRes.classifications);
      setCommands(cmdRes.commands);
      setSortingEvents(srtRes.events);
    } catch (err) {
      if (signal?.aborted) return;
      setError(
        err instanceof Error
          ? `Unable to load sorting telemetry: ${err.message}`
          : "Unable to load sorting telemetry.",
      );
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [deviceId]);

  useEffect(() => {
    const controller = new AbortController();
    void loadData(controller.signal);
    const interval = window.setInterval(() => {
      void loadData();
    }, 5000);
    return () => {
      controller.abort();
      window.clearInterval(interval);
    };
  }, [loadData]);

  const latestImage = images[0] ?? null;
  const latestClass = classifications[0] ?? machineState?.current_classification ?? null;
  const latestCommand = commands[0] ?? machineState?.last_command ?? null;

  const handleClassifyLatest = async () => {
    if (!latestImage) return;
    setWorking(true);
    setActionMsg(null);
    try {
      const res = await classifyDeviceImage(deviceId, latestImage.image_id);
      setActionMsg({
        tone: "info",
        text: `Classified ${res.image_id} as ${res.classification} (${res.destination_bin}) in ${res.processing_time} ms. No physical actuator command was issued.`,
      });
      await loadData();
    } catch (err) {
      setActionMsg({
        tone: "danger",
        text: err instanceof Error ? err.message : "Classification failed.",
      });
    } finally {
      setWorking(false);
    }
  };

  const handleQueueDispensePermission = async () => {
    if (!latestClass) return;
    setWorking(true);
    setActionMsg(null);
    try {
      const cmd = await sendDeviceCommand(deviceId, "DISPENSE_PERMISSION", {
        cycle_id: latestClass.cycle_id,
        classification: latestClass.classification,
        destination_bin: latestClass.destination_bin,
      });
      setActionMsg({
        tone: "info",
        text: `Queued DISPENSE_PERMISSION (${cmd.command_id}) for cycle ${cmd.cycle_id}. Physical sorting is NOT complete until the ESP32-CAM reports cycle completion.`,
      });
      await loadData();
    } catch (err) {
      setActionMsg({
        tone: "danger",
        text: err instanceof Error ? err.message : "Could not queue DISPENSE_PERMISSION.",
      });
    } finally {
      setWorking(false);
    }
  };

  return (
    <div className="page">
      <section className="toolbar panel">
        <div className="device-selector">
          <span className="device-selector__label">Device</span>
          <span className="mono">{deviceId}</span>
          <StatusBadge
            label={machineState?.is_online ? "ONLINE" : "OFFLINE"}
            tone={machineState?.is_online ? "success" : "danger"}
          />
        </div>
        <div className="toolbar__actions">
          <button
            type="button"
            className="btn btn--secondary"
            onClick={() => void handleClassifyLatest()}
            disabled={!latestImage || working}
          >
            Classify Latest Image
          </button>
          <button
            type="button"
            className="btn btn--primary"
            onClick={() => void handleQueueDispensePermission()}
            disabled={!latestClass || working}
          >
            Queue Dispense Permission
          </button>
          <button
            type="button"
            className="btn btn--secondary"
            onClick={() => void loadData()}
            disabled={loading}
          >
            Refresh
          </button>
        </div>
      </section>

      {error && (
        <div className="alert alert--danger" role="alert">
          {error}
        </div>
      )}
      {actionMsg && (
        <div className={`alert alert--${actionMsg.tone}`} role="status">
          {actionMsg.text}
        </div>
      )}
      {machineState && machineState.faults.length > 0 && (
        <div className="alert alert--danger" role="alert">
          <strong>Faults:</strong> {machineState.faults.join(" | ")}
        </div>
      )}

      <section className="status-grid" aria-label="Sorting Status">
        <article className="card">
          <div className="card__header">
            <span className="card__label">Machine State</span>
            <StatusBadge label={machineState?.machine_state ?? "UNKNOWN"} tone="neutral" />
          </div>
          <p className="card__value mono">{machineState?.current_cycle_id ?? "—"}</p>
          <p className="card__meta">
            BO Motor: <span className="mono">{machineState?.bo_motor_state ?? "UNKNOWN"}</span>{" "}
            | Shutter:{" "}
            <span className="mono">{machineState?.inspection_shutter_state ?? "UNKNOWN"}</span>
          </p>
        </article>

        <article className="card">
          <div className="card__header">
            <span className="card__label">Classification</span>
            <StatusBadge
              label={latestClass?.classification ?? "NONE"}
              tone={classTone(latestClass?.classification)}
            />
          </div>
          <p className="card__value mono">{latestClass?.destination_bin ?? "—"}</p>
          <p className="card__meta">
            {latestClass?.confidence_note ?? "No classification run yet."}
          </p>
        </article>

        <article className="card">
          <div className="card__header">
            <span className="card__label">Latest Command</span>
            <StatusBadge
              label={latestCommand?.status ?? "NONE"}
              tone={latestCommand ? commandStatusTone(latestCommand.status) : "neutral"}
            />
          </div>
          <p className="card__value mono">{latestCommand?.command_type ?? "—"}</p>
          <p className="card__meta">
            Cycle status:{" "}
            <span className="mono">{machineState?.cycle_completion_status ?? "IDLE"}</span>
          </p>
        </article>
      </section>

      <section className="details-grid">
        <article className="panel">
          <div className="panel__header">
            <h2 className="panel__title">Latest Captured Image</h2>
            {latestImage && <span className="mono text-muted">{latestImage.cycle_id}</span>}
          </div>
          {latestImage ? (
            <div className="image-preview">
              <img
                src={resolveApiUrl(latestImage.image_url)}
                alt={`Captured ${latestImage.image_id}`}
                className="image-preview__img"
              />
              <dl className="kv-list">
                <div className="kv-list__row">
                  <dt>Image ID</dt>
                  <dd className="mono">{latestImage.image_id}</dd>
                </div>
                <div className="kv-list__row">
                  <dt>Cycle ID</dt>
                  <dd className="mono">{latestImage.cycle_id}</dd>
                </div>
                <div className="kv-list__row">
                  <dt>Destination Bin</dt>
                  <dd className="mono">{latestClass?.destination_bin ?? "—"}</dd>
                </div>
              </dl>
            </div>
          ) : (
            <p className="empty-state">No captured image available yet.</p>
          )}
        </article>

        <article className="panel">
          <div className="panel__header">
            <h2 className="panel__title">Sorting History</h2>
            <span className="text-muted">{sortingEvents.length} events</span>
          </div>
          {sortingEvents.length > 0 ? (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Cycle</th>
                    <th>Class</th>
                    <th>Bin</th>
                    <th>Outcome</th>
                    <th>Source</th>
                    <th>Time</th>
                  </tr>
                </thead>
                <tbody>
                  {sortingEvents.map((evt) => (
                    <tr key={evt.sorting_event_id}>
                      <td className="mono">{evt.cycle_id ?? "—"}</td>
                      <td>
                        <StatusBadge
                          label={evt.classification ?? "—"}
                          tone={classTone(evt.classification)}
                        />
                      </td>
                      <td className="mono">{evt.destination_bin ?? "—"}</td>
                      <td className="mono">{evt.outcome}</td>
                      <td>{evt.reported_by_firmware ? "ESP32" : "Backend"}</td>
                      <td>{formatTimestamp(evt.timestamp)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="empty-state">
              No sorting events recorded yet. Physical completion is only recorded when reported
              by the ESP32 firmware.
            </p>
          )}
        </article>
      </section>
    </div>
  );
}
