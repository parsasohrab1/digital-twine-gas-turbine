# Digital Twin Model Validation Notes

## Architecture assessment
The current twin (`backend/ml/digital_twin.py`) is a **data-driven RandomForest surrogate**, not a first-principles physics twin. Hybrid physics+ML remains a roadmap item.

## Training & evaluation controls implemented
- Minimum sample gate: `DIGITAL_TWIN_MIN_SAMPLES` (default 100)
- Temporal holdout (last 20%)
- TimeSeriesSplit CV diagnostics
- Residual std + ensemble tree variance → prediction uncertainty (`_uncertainty`)
- Incomplete rows dropped (no silent zero-fill for required features)
- Operational limits loaded from `config/digital_twin_limits.json`
- Feature drift helper: `backend/ml/data_drift.py`

## Known limitations
- Trained from recent Influx windows; not an independent multi-site validation set
- Efficiency gain prefers twin delta; heuristic fallback is labeled `source=heuristic_load_delta`
- Limits are documented placeholders pending OEM/site confirmation
- Independent field validation and acceptance tests are still required (items 44–45, 91, 100–103)

## Evidence classes
| Evidence | Status |
|----------|--------|
| Simulation / synthetic unit tests | Present (`tests/test_digital_twin.py`) |
| Temporal holdout metrics logged at init | Present |
| Independent plant dataset validation | **Pending** |
| Closed-loop equipment trials | **Blocked** (`ENABLE_EQUIPMENT_WRITE=false`) |
