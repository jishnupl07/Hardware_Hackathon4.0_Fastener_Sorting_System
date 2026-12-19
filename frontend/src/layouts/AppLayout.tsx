import { useState, type ReactNode } from "react";
import { StatusBadge, type BadgeTone } from "../components/StatusBadge";
import type { BackendConnectionState, NavItem } from "../types/api";

interface AppLayoutProps {
  navItems: NavItem[];
  activeNavId: string;
  onSelectNav: (id: string) => void;
  connectionState: BackendConnectionState;
  machineStatus?: string;
  onRefreshBackend: () => void;
  children: ReactNode;
}

function getConnectionBadge(state: BackendConnectionState): {
  label: string;
  tone: BadgeTone;
} {
  switch (state) {
    case "connected":
      return { label: "Backend Online", tone: "success" };
    case "unreachable":
      return { label: "Backend Offline", tone: "danger" };
    default:
      return { label: "Checking Backend...", tone: "warning" };
  }
}

export function AppLayout({
  navItems,
  activeNavId,
  onSelectNav,
  connectionState,
  machineStatus = "NOT CONNECTED",
  onRefreshBackend,
  children,
}: AppLayoutProps) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const badge = getConnectionBadge(connectionState);

  const handleNavClick = (id: string) => {
    onSelectNav(id);
    setMobileMenuOpen(false);
  };

  return (
    <div className="app-shell">
      {mobileMenuOpen && (
        <div
          className="sidebar-backdrop"
          aria-hidden="true"
          onClick={() => setMobileMenuOpen(false)}
        />
      )}

      <aside
        className={`sidebar ${mobileMenuOpen ? "sidebar--open" : ""}`}
        aria-label="Primary Navigation"
      >
        <div className="brand">
          <div className="brand__mark" aria-hidden="true">
            FS
          </div>
          <div className="brand__text">
            <span className="brand__title">Fastener Sorting</span>
            <span className="brand__subtitle">&amp; Kitting System</span>
          </div>
        </div>

        <nav className="sidebar__nav">
          <ul className="nav-list">
            {navItems.map((item) => {
              const isActive = item.id === activeNavId;
              return (
                <li key={item.id}>
                  <button
                    type="button"
                    className={`nav-item ${isActive ? "nav-item--active" : ""}`}
                    aria-current={isActive ? "page" : undefined}
                    onClick={() => handleNavClick(item.id)}
                  >
                    <span className="nav-item__indicator" aria-hidden="true" />
                    <span className="nav-item__label">{item.label}</span>
                  </button>
                </li>
              );
            })}
          </ul>
        </nav>

        <div className="sidebar__footer">
          <div className="sidebar__meta-row">
            <span className="sidebar__meta-label">Phase</span>
            <span className="sidebar__meta-value">STAGE 2</span>
          </div>
          <div className="sidebar__meta-row">
            <span className="sidebar__meta-label">Machine</span>
            <span className="sidebar__meta-value">{machineStatus}</span>
          </div>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar__left">
            <button
              type="button"
              className="menu-button"
              aria-label="Toggle navigation menu"
              aria-expanded={mobileMenuOpen}
              onClick={() => setMobileMenuOpen((prev) => !prev)}
            >
              <span className="menu-button__bar" />
              <span className="menu-button__bar" />
              <span className="menu-button__bar" />
            </button>
            <div className="topbar__title-group">
              <span className="topbar__eyebrow">Intelligent Automation Console</span>
              <h1 className="topbar__title">
                {navItems.find((item) => item.id === activeNavId)?.label ?? "Dashboard"}
              </h1>
            </div>
          </div>

          <div className="topbar__right">
            <StatusBadge label={badge.label} tone={badge.tone} />
            <button
              type="button"
              className="btn btn--secondary"
              onClick={onRefreshBackend}
              disabled={connectionState === "checking"}
            >
              {connectionState === "checking" ? "Checking..." : "Refresh Status"}
            </button>
          </div>
        </header>

        <main className="content">{children}</main>
      </div>
    </div>
  );
}
