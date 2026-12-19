# Data Structure (Planned Runtime Model)

All runtime application data will be managed in memory inside the FastAPI backend using standard Python **dictionaries**, **lists**, and **queues** (`collections.deque` / `queue.Queue`). No external database or ORM will be introduced.

## 1. Central State Manager (Planned)

A singleton central state manager in `backend/app/core/` will hold the authoritative runtime state:

- `machine_state`: `dict` — connection status, last heartbeat timestamp, active mode, current fault/interlock state.
- `active_job`: `dict | None` — active sorting, sequential kitting, or simultaneous kitting session.
- `products_by_id`: `dict[str, dict]` — product definitions keyed by `product_id`.
- `bom_by_product_id`: `dict[str, list[dict]]` — BOM line items per product.
- `fastener_types_by_id`: `dict[str, dict]` — known fastener classes and metadata.
- `inventory_by_fastener_id`: `dict[str, int]` — current counted stock quantities.
- `orders_by_id`: `dict[str, dict]` — production orders and kitting progress.
- `classification_history`: `deque` — bounded recent classification events for fast UI reads.
- `notifications`: `deque` — recent operator alerts and system events.
- `command_queue`: `deque` — pending outbound commands to the ESP32-CAM (when connected).
- `persistence_buffer`: `dict[str, list[dict]]` — unsaved records queued per CSV entity for periodic flush.

## 2. Unique Identifier Conventions

Each persisted entity will use a deterministic prefix plus a unique short UUID or timestamped sequence ID to keep CSV records easy to trace and debug:

| Entity | Identifier Field | Example Format |
| --- | --- | --- |
| Fastener Type | `fastener_id` | `FST-0001` |
| Product | `product_id` | `PRD-0001` |
| BOM Entry | `bom_id` | `BOM-0001` |
| Production Order | `order_id` | `ORD-20261218-0001` |
| Kit Instance | `kit_id` | `KIT-20261218-0001` |
| Classification Record | `classification_id` | `CLS-20261218-000001` |
| Inventory Transaction | `txn_id` | `TXN-20261218-000001` |
| Notification | `notification_id` | `NTF-20261218-000001` |

Exact field schemas will be formalized in `backend/app/models/` and `backend/app/schemas/` as each stage is implemented.
