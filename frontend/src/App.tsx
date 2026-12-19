import { useState } from "react";
import { useBackendHealth } from "./hooks/useBackendHealth";
import { AppLayout } from "./layouts/AppLayout";
import { AutomaticSortingPage } from "./pages/AutomaticSortingPage";
import { DashboardPage } from "./pages/DashboardPage";
import { MachineCommunicationPage } from "./pages/MachineCommunicationPage";
import { PlaceholderPage } from "./pages/PlaceholderPage";
import type { NavItem } from "./types/api";

const NAV_ITEMS: NavItem[] = [
  {
    id: "dashboard",
    label: "Dashboard",
    description: "System overview and live backend connection monitoring.",
  },
  {
    id: "machine-communication",
    label: "Machine Communication",
    description: "ESP32-CAM heartbeat status, JPEG capture history, and test commands.",
  },
  {
    id: "machine-monitoring",
    label: "Machine Monitoring",
    description: "Real-time ESP32-CAM heartbeat, motor state, servo status, and safety interlocks.",
  },
  {
    id: "automatic-sorting",
    label: "Automatic Sorting",
    description: "Sort mixed fasteners automatically into designated chutes and bins.",
  },
  {
    id: "sequential-kitting",
    label: "Sequential Kitting",
    description: "Assemble one complete fastener kit at a time against a product BOM.",
  },
  {
    id: "simultaneous-kitting",
    label: "Simultaneous Kitting",
    description: "Fulfill multiple fastener kits in parallel across output chutes.",
  },
  {
    id: "products-bom",
    label: "Products and BOM",
    description: "Manage product catalog entries and Bill of Materials specifications.",
  },
  {
    id: "inventory",
    label: "Inventory",
    description: "Track fastener stock counts, adjustments, and transaction history stored in CSV.",
  },
  {
    id: "classification-history",
    label: "Classification History",
    description: "Inspect fastener classification logs linked to captured images.",
  },
  {
    id: "production-orders",
    label: "Production Orders",
    description: "Create, monitor, and complete production orders with future QR labelling.",
  },
  {
    id: "notifications",
    label: "Notifications",
    description: "Review production alerts, kit completion messages, and system events.",
  },
  {
    id: "settings",
    label: "Settings",
    description: "Configure backend connectivity, local network access, and system preferences.",
  },
];

export function App() {
  const [activeNavId, setActiveNavId] = useState<string>("dashboard");
  const backend = useBackendHealth();

  const activeItem =
    NAV_ITEMS.find((item) => item.id === activeNavId) ?? NAV_ITEMS[0];

  return (
    <AppLayout
      navItems={NAV_ITEMS}
      activeNavId={activeNavId}
      onSelectNav={setActiveNavId}
      connectionState={backend.connectionState}
      machineStatus={backend.systemInfo?.machine_status ?? "NOT CONNECTED"}
      onRefreshBackend={backend.refresh}
    >
      {activeNavId === "dashboard" ? (
        <DashboardPage
          backend={backend}
          onOpenCommunication={() => setActiveNavId("machine-communication")}
        />
      ) : activeNavId === "machine-communication" || activeNavId === "machine-monitoring" ? (
        <MachineCommunicationPage />
      ) : activeNavId === "automatic-sorting" ? (
        <AutomaticSortingPage />
      ) : (
        <PlaceholderPage item={activeItem} />
      )}
    </AppLayout>
  );
}

export default App;
