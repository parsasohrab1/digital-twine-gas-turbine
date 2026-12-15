# Intended Use — Digital Twin Gas Turbine

## Purpose
Decision-support and monitoring for gas-turbine / compressor digital twin workflows:
real-time monitoring (RTM), predictive maintenance (PdM), and optimization suggestions (RTO).

## In scope
- Simulation / demo replay of historical datasets into Kafka → InfluxDB / TimescaleDB
- Dashboard visualization and alerting UX
- Offline model inference and Digital Twin *validation* of proposed setpoints
- MLflow experiment tracking with **local** artifact storage by default

## Out of scope (until independent validation)
- Closed-loop write commands to live plant equipment (`ENABLE_EQUIPMENT_WRITE=false`)
- Safety-instrumented system (SIS) replacement
- Regulatory certification as a physics digital twin without site-specific validation

## Operating modes
| Mode | Env | Behavior |
|------|-----|----------|
| `simulation` | `DATA_MODE=simulation` | Dataset replay via `db_streamer` (default) |
| `demo` | `DATA_MODE=demo` / `VITE_DATA_MODE=demo` | Explicit synthetic UI seeds |
| `live` | `DATA_MODE=live` | Real ingest paths only; streamer refuses to run |

## Acceptance criteria (minimum)
1. Auth rejects refresh tokens as access tokens; logout revokes sessions
2. Incomplete twin inputs fail closed (no silent Ambient_Temperature=25)
3. Import does not drop schema unless `--force-replace`
4. Equipment write remains disabled by default
5. UI labels distinguish demo / schematic vs live / GLTF 3D
