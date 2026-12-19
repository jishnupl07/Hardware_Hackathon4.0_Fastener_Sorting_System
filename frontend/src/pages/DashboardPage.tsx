import { StatusBadge, type BadgeTone } from "../components/StatusBadge";
import type { BackendHealthResult } from "../hooks/useBackendHealth";
import { API_BASE_URL } from "../services/api";

interface DashboardPageProps {
  backend: BackendHealthResult;
  onOpenCommunication: () => void;
}

function getBackendBadge(state: BackendHealthResult["connectionState"]): {
  label: string;
  tone: BadgeTone;
} {
  switch (state) {
    case "connected":
      return { label: "REACHABLE", tone: "success" };
    case "unreachable":
      return { label: "UNREACHABLE", tone: "danger" };
    default:
      return { label: "CHECKING", tone: "warning" };
  }
}

export function DashboardPage({ backend, onOpenCommunication }: DashboardPageProps) {
  const { connectionState, health, systemInfo, error, lastChecked, refresh } = backend;
  const backendBadge = getBackendBadge(connectionState);

  const machineConnected = systemInfo?.machine_connected ?? false;
  const machineStatus = systemInfo?.machine_status ?? "NOT CONNECTED";
  const developmentPhase = systemInfo?.development_phase ?? "STAGE 2 — DEVICE COMMUNICATION";

  return (
    <div className="page">
      <section className="page-intro">
        <p className="page-intro__text">
          Central operator interface for the Intelligent Fastener Sorting and Kitting
          System. This dashboard displays live connectivity to the FastAPI backend and
          ESP32-CAM device communication status.
        </p>
      </section>

      <section className="status-grid" aria-label="System Status Overview">
        <article className="card">
          <div className="card__header">
            <span className="card__label">Backend Connection</span>
            <StatusBadge label={backendBadge.label} tone={backendBadge.tone} />
          </div>
          <p className="card__value">
            {connectionState === "connected"
              ? "FastAPI Online"
              : connectionState === "unreachable"
                ? "Cannot Reach API"
                : "Checking API..."}
          </p>
          <p className="card__meta mono">{API_BASE_URL}/api/v1/health</p>
          {error && <p className="card__error">{error}</p>}
        </article>

        <article className="card">
          <div className="card__header">
            <span className="card__label">Machine Status</span>
            <StatusBadge
              label={machineStatus}
              tone={machineConnected ? "success" : "neutral"}
            />
          </div>
          <p className="card__value">
            {machineConnected ? "ESP32-CAM Online" : "ESP32-CAM Offline"}
          </p>
          <p className="card__meta">
            {machineConnected
              ? "Recent heartbeat received (communication only — no actuator control)."
              : "No recent heartbeat received from ESP32-CAM."}
          </p>
          <button
            type="button"
            className="btn btn--secondary card__action"
            onClick={onOpenCommunication}
          >
            Open Machine Communication
          </button>
        </article>

        <article className="card">
          <div className="card__header">
            <span className="card__label">Development Status</span>
            <StatusBadge label="STAGE 2" tone="info" />
          </div>
          <p className="card__value">Device Communication</p>
          <p className="card__meta">{developmentPhase}</p>
        </article>
      </section>

      <section className="details-grid">
        <article className="panel">
          <div className="panel__header">
            <h2 className="panel__title">Live Backend Health Response</h2>
            <button
              type="button"
              className="btn btn--primary"
              onClick={refresh}
              disabled={connectionState === "checking"}
            >
              {connectionState === "checking" ? "Checking..." : "Check Again"}
            </button>
          </div>

          <dl className="kv-list">
            <div className="kv-list__row">
              <dt>Application Name</dt>
              <dd>{health?.app_name ?? "—"}</dd>
            </div>
            <div className="kv-list__row">
              <dt>API Status</dt>
              <dd className="mono">{health?.status ?? "—"}</dd>
            </div>
            <div className="kv-list__row">
              <dt>API Version</dt>
              <dd className="mono">{health?.version ?? "—"}</dd>
            </div>
            <div className="kv-list__row">
              <dt>Server Timestamp (UTC)</dt>
              <dd className="mono">{health?.timestamp ?? "—"}</dd>
            </div>
            <div className="kv-list__row">
              <dt>Storage Backend</dt>
              <dd className="mono">{systemInfo?.storage_backend ?? "csv"}</dd>
            </div>
            <div className="kv-list__row">
              <dt>Last Checked</dt>
              <dd className="mono">{lastChecked ?? "—"}</dd>
            </div>
          </dl>
        </article>

        <article className="panel">
          <div className="panel__header">
            <h2 className="panel__title">Confirmed Hardware Profile</h2>
          </div>
          <ul className="spec-list">
            <li>1× ESP32-CAM (camera, motor driver &amp; servo control)</li>
            <li>1× BO DC motor with TB motor driver</li>
            <li>1× Buck converter for regulated power</li>
            <li>1× Hopper with rotary dispensing disc</li>
            <li>1× MG90S inspection shutter servo</li>
            <li>1× Chute-direction servo</li>
          </ul>
          <p className="panel__note">
            Pin assignments, servo angles, and motor timings are intentionally marked{" "}
            <span className="mono">TBD</span> until hardware integration. No actuator
            commands are exposed in Stage 2.
          </p>
        </article>
      </section>
    </div>
  );
}
