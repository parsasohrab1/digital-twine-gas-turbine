# SGT-400 class dashboard upgrade — 2026-12-28

## Scope and limitations

This change adds an original, procedural WebGL assembly for a twin-shaft
SGT-400-class gas turbine and makes it the main dashboard. The model is a
schematic only, not a Siemens geometry file, dimensional model, part catalog,
engineering reverse-engineering model, or installation/maintenance instruction.
The illustrated compressor groups, combustor cans, rotor disks and bearings
do not assert the exact stage/blade/can counts or geometry of any serial number.

Public reference for the general twin-shaft configuration:
[Siemens Energy industrial gas turbine portfolio (SGT-400)](https://assets.siemens-energy.com/dam/d7e01f44-f091-44f2-bf71-b20b010483e1/GT-Portfolio-Brochure-2024__FINAL_Low_Resolution-pdf_Original%20file.pdf#page=15).

## Run locally

Node 20.19+ or 22.12+; use the project's lockfile.

```sh
cd frontend
npm ci
npm run dev -- --host 0.0.0.0 --port 5178
```

Open `http://localhost:5178/3d-analysis` (also the Dashboard at `/`).
Access via LAN using the computer's actual address only when permitted and
the local firewall allows it. No public deployment is implied.

The Vite development and preview server proxies `/api` and `/socket.io`
to `http://127.0.0.1:5000`. Override with `TURBINE_API_TARGET` if needed.
For separated frontend/backend hosting set `VITE_API_BASE_URL` and
`VITE_SOCKET_URL` at build time; for production same-origin hosting configure
the reverse proxy to forward those paths including WebSocket upgrade headers.
Add the specific frontend origin(s) to the backend
`CORS_ALLOWED_ORIGINS` allowlist when serving other origins (including LAN).
Do not expose operational services publicly without a security review.

Start the existing backend and data services using the repository's
HOW_TO_RUN.md and docker-compose.yml, only against an isolated test environment.
The 3D dashboard runs without the backend, showing explicit unavailable or
sign-in-required status. It does not issue any control commands.

## Connections

| Module | Existing contract | Scope |
| --- | --- | --- |
| DVR | GET /api/data/dvr/latest?limit=10 | Authenticated, latest timestamped record; 10-second poll; 60-second UI freshness threshold |
| RUL | GET /api/predict/rul | Authenticated, system-level output in model-reported days; 60-second poll; 24-hour displayed freshness threshold |
| PdM | recommendations in RUL response | Rule-derived system recommendations, not confirmed component work orders |
| RTO | Socket.IO new_rto_suggestion | Existing Redux event; fresh, explicit validated status only; 120-second UI threshold; advisory only |

All displayed API values are from the existing pipeline, which is described in
README.md as simulated. UI thresholds are freshness heuristics, not safety
limits. No physical machine source, scale, component identity, or operating
validity is asserted. Missing/stale values remain unavailable or labeled.
Component selections propagate via the URL (e.g. `/dvr?component=comp2`) and
return to the assembly. The generic compressor inlet/outlet channels are
related channels, not exact stage-mounted tags. Other parts stay unmapped until
a verified equipment/sensor tag dictionary is provided. The temperature color
overlay requires a fresh record whose DVR rules explicitly passed.

Legacy DVR/RTO/PdM charts are available under a labeled simulation toggle;
legacy Display is separately labeled demo. The control route now requires
authentication; existing API permissions remain authoritative.

## Validation and remaining work

- Unit tests verify mesh assembly, separation, modes, focus, raycast picking,
  missing/stale data, RTO validation states, authenticated endpoint rendering
  with test fixtures, and component-context navigation.
- No real site historian, OPC-UA controller, Kafka, InfluxDB or MySQL instance
  was accessed or changed during this upgrade.
- For operational validation obtain authorized CAD and BOM, serial/configuration
  identity, plant sensor mapping and units, telemetry quality/lineage, calibrated
  component-level RUL models with validation intervals, and end-to-end evidence
  with a non-production replay or representative test environment.
- This frontend improvement does not establish TRL 5 or certify a control loop.
