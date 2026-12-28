# Exploded 3D Digital Twin

## UI placement
- The main dashboard (/ and /dashboard) includes a compact interactive 3D turbine panel.
- The sidebar's existing 3D Analysis item (/3d-analysis) opens the full digital-twin workspace.

## Rendering
- The turbine assembly is rendered as a procedural Three.js / WebGL mesh.
- OrbitControls provides pointer rotation and wheel zoom; the exploded slider separates the major assemblies.
- Component selection is supported through mesh raycasting.
- The current geometry is a functional conceptual turbine assembly, not a manufacturer-certified CAD model. A turbine-specific GLB/GLTF can replace the procedural geometry later while preserving component IDs and data bindings.

## Connected product services
The panel polls the existing authenticated backend endpoints every 30 seconds:
- GET /api/predict/rul: RUL prediction and PDM maintenance recommendations.
- GET /api/rto/efficiency_history: recent RTO efficiency history.
- GET /api/data/dvr/latest?limit=1: latest validated DVR record and rule flags.

The UI uses the shared Axios client, so the existing JWT token/interceptor is reused. No new credentials or unauthenticated endpoints are introduced.

## Data-to-component mapping
- Inlet: rule_pressure_in, rule_temperature_in.
- Compressor: rule_flow_rate, rule_pressure_diff.
- Turbine: rule_efficiency.
- Bearings: rule_vibration, rule_vib_roc, plus RUL recommendations that identify a main bearing.
- Exhaust: rule_temp_roc.
- Sensor values shown in the selected-part panel are read from the latest DVR record when those fields exist.

Missing feeds or missing rule flags remain unknown/unavailable. The 3D panel does not fabricate telemetry or infer a healthy state from missing data.
