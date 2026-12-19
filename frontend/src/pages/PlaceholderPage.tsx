import { StatusBadge } from "../components/StatusBadge";
import type { NavItem } from "../types/api";

interface PlaceholderPageProps {
  item: NavItem;
}

export function PlaceholderPage({ item }: PlaceholderPageProps) {
  return (
    <div className="page">
      <article className="panel placeholder-panel">
        <div className="placeholder-panel__header">
          <StatusBadge label="INITIAL SETUP" tone="info" />
          <StatusBadge label="NOT IMPLEMENTED" tone="neutral" />
        </div>
        <h2 className="placeholder-panel__title">{item.label}</h2>
        <p className="placeholder-panel__description">{item.description}</p>
        <p className="placeholder-panel__note">
          This navigation entry is reserved as part of the project foundation. Feature
          implementation will be added in its designated development stage.
        </p>
      </article>
    </div>
  );
}
