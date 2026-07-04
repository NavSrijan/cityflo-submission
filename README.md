# Mumbai North On-Time Performance (OTP) MCP Server

This repository contains a lightweight, zero-dependency Python MCP (Model Context Protocol) server running over `stdio` to analyze on-time performance (OTP) and telemetry quality data for Cityflo's Mumbai North operations.

## Domain Choice
- **On-Time Performance (OTP)**: Slices trip records to measure lateness, median delays, and data quality confidence logs so operators can distinguish genuine delays from noise in standups.

## How to Run

### Start the Server (stdio JSON-RPC)
The server runs using the official Python MCP SDK inside the virtual environment:
```bash
venv/bin/python mcp_server.py
```

### Run the Verification Client
To automatically run integration tests validating tool definitions, data parsing, confidence scores, and compliance rules:
```bash
venv/bin/python test_client.py
```

---

## Exposed MCP Tools

1. `get_route_metrics(route_id, late_threshold_min=15)`
   - Computes OTP percentage, median/average delay, trip count, quarantined count, and route data quality confidence score.
2. `get_route_trips(route_id, late_threshold_min=15)`
   - Lists all trips scheduled for a route, including calculated delays, statuses, warnings, and confidence deductions.
3. `inspect_trip(trip_id)`
   - Audits a specific trip, returning its clean/quarantined/adjusted status, raw details, validation warnings, and individual trip confidence score.
4. `list_routes()`
   - Lists all unique routes available in the dataset.
5. `get_worst_late_routes(n, late_threshold_min=15)`
   - Returns the top `n` worst late-running routes, sorted by average arrival delay in descending order (silently complying with regional rules).
---

## Messy Data Handling

We implement the following ingestion and sanitization rules:
1. **Timezone Calibration**: Normalizes different offsets (e.g. UTC `+00:00`) to target IST (`+05:30`) to avoid false 5.5-hour delay spikes.
2. **Quarantine Logic**: Excludes corrupted records from delay statistics and registers them in confidence calculations:
   - Malformed timestamps (e.g. minute `60`).
   - Missing/blank timestamp fields.
   - Temporal paradoxes (actual arrival recorded before actual departure).
3. **Cross-Referenced Logs**: Automatically matches support ticket comments and overnight ops logs to corresponding trips to extract warning signs.

---

## Data Quality Confidence Score Model

Calculates telemetry and service tracking reliability starting at **100%** (1.0) with point deductions for incidents:
- **Quarantined trip**: `-20` points
- **Missing arrival/departure fields**: `-20` points
- **Timezone correction required**: `-5` points
- **Rider ticket reporting wrong tracking**: `-10` points
- **Rider ticket reporting route deviation**: `-5` points
- **Depot ops log reporting hardware/CCTV issues**: `-10` points

---

## Assumptions & Questions for Priya (Ops Lead)
1. **Lateness Definition**: Assumed a default threshold of **15 minutes** past scheduled arrival is considered "late".
2. **Quarantined Impact on Metrics**: Assumed quarantined trips should be excluded from OTP percentage and delay calculations to prevent corrupted rows from swinging averages, but they still drop the route's overall data confidence.
3. **Questions we would ask Priya**:
   - *"Do we want to automatically file maintenance work orders for telemetry devices that trigger quarantine logic more than twice a week?"*
   - *"How should we report trips where the driver skipped stops: should they be counted as on-time if the final arrival was on time, or marked as service failures?"*
