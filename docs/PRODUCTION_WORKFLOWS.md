# Production Workflows (High-Level)

This document defines the three planned operating modes at a high level. None of these workflows are implemented in the `INITIAL SETUP` phase.

## 1. Automatic Sorting

**Goal:** Sort a mixed batch of fasteners by fastener type into designated chutes/bins and update inventory.

1. Operator selects **Automatic Sorting** and starts a sorting session.
2. ESP32-CAM advances one fastener via the hopper and rotary dispensing disc, holds it at the inspection shutter, and captures an image.
3. Backend classifies the fastener, logs a `classification_id` linked to the saved image, and selects the target chute for that fastener type.
4. ESP32-CAM positions the chute-direction servo and releases the fastener.
5. Backend increments runtime counts and buffers inventory/classification records for CSV persistence.
6. Operator pauses or stops the session; buffered records are flushed to CSV.

## 2. Sequential Kitting

**Goal:** Assemble one complete kit at a time according to a selected product's Bill of Materials (BOM).

1. Operator selects a product (and its BOM) and the number of kits to produce.
2. Backend tracks the required fastener counts for the **current active kit**.
3. As fasteners are dispensed and classified:
   - If the fastener is still needed for the current kit, it is routed to the active kit chute and the remaining requirement decrements.
   - If the fastener is not needed or already complete for the current kit, it is routed to the surplus/return/sorting chute.
4. Once all BOM quantities for the current kit reach zero, the kit is marked complete, a kit record (and future QR label) is generated, and the operator is notified.
5. The system proceeds to the next kit until the requested order quantity is completed.

## 3. Simultaneous Multi-Kitting

**Goal:** Fulfill multiple kits (same or different BOMs) in parallel across multiple output chutes to reduce surplus handling and increase throughput.

1. Operator selects an active batch of kits assigned to available physical chutes (exact chute count **TBD** with hardware confirmation).
2. Backend maintains remaining BOM requirements for each active kit slot.
3. As each fastener is classified, the backend checks which active kit slot requires that fastener and routes it to that slot's chute (using a priority rule such as earliest order or most-complete kit).
4. If no active kit needs that fastener type, it is routed to the surplus/overflow chute.
5. As individual kits complete, the backend emits a completion notification and allows the operator to clear/replace the finished kit slot with the next pending kit.

## 4. Shared Safety & Traceability Rules

- Local motor safety interlocks remain enforced on the ESP32-CAM at all times.
- Every classified fastener retains a traceability record linking timestamp, predicted class, target chute, active order/kit (if any), and captured image path.
