# CSV Storage Design

Persistent storage uses **CSV files only** under `backend/app/storage/csv_files/`. Captured fastener images are stored separately under `data/images/` and referenced by relative filename/path in CSV records.

No SQLite, PostgreSQL, MongoDB, or other database engine is allowed.

## 1. Planned CSV Files

| File | Purpose | Mode |
| --- | --- | --- |
| `fastener_types.csv` | Known fastener classes and sorting bin references | Full snapshot rewrite |
| `products.csv` | Product catalog | Full snapshot rewrite |
| `bom_items.csv` | Bill of Materials items linked to `product_id` | Full snapshot rewrite |
| `inventory.csv` | Current fastener stock counts | Full snapshot rewrite |
| `inventory_transactions.csv` | Audit trail of additions/consumptions/adjustments | Append-only |
| `production_orders.csv` | Production orders and status | Full snapshot rewrite |
| `kits.csv` | Individual kit records and QR label references | Full snapshot rewrite |
| `classifications.csv` | Classification history with timestamp and image path | Append-only |
| `notifications.csv` | System and production notifications | Append-only |

## 2. Buffered Write Strategy

To keep sorting cycles responsive and avoid excessive disk I/O:

1. API handlers and workflow services update in-memory dictionaries/lists/queues immediately.
2. Modified or newly created records are placed into the persistence manager's in-memory buffer.
3. A background persistence manager periodically flushes buffered records to CSV (and on graceful FastAPI shutdown).
4. Critical state transitions (e.g., completing a production order or kit) may trigger an immediate flush.

## 3. Atomic Writes & Unique Records

- **Snapshot CSVs:** Write the complete updated table to a temporary file in the same directory (e.g., `inventory.csv.tmp`), flush to disk, then atomically replace the target file with `os.replace()`.
- **Append-only CSVs:** Deduplicate against known IDs in memory before appending; ensure header row is written only when the file is created.
- **Unique IDs:** Every row includes a unique primary identifier (see [DATA_STRUCTURE.md](DATA_STRUCTURE.md)).

## 4. Startup Load & Recovery Considerations

- On backend startup, the persistence manager will load existing CSV files into the central state manager.
- Missing CSV files are initialized cleanly with headers only.
- On shutdown (`lifespan` teardown), any remaining buffered records are flushed before exit.
- In the event of an unexpected power loss, only the short unflushed buffer window is at risk; atomic replacement prevents partial/corrupted snapshot CSVs.
- Malformed trailing lines in append-only CSVs will be logged and skipped during recovery rather than crashing startup.
