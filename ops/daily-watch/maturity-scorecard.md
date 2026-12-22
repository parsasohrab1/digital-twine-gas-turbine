# Maturity scorecard — Digital Twin Gas Turbine

Last updated by daily-watch: 2026-12-15 07:57:35 UTC

| Criterion | Status | Evidence | Next action |
|-----------|--------|----------|-------------|
| TRL (research `gt_drift`) | 4 | `docs/TRL.md` | Reproduce real-data validation when dataset available in CI |
| Whole-product TRL 5 claim | Not claimed | Assessment + TRL.md | Customer-unit pilot with written KPIs |
| Unit / integration tests | Pass smoke | daily-watch smoke + `tests/` | Keep smoke green in daily-watch |
| Field turbine connection | Not evidenced publicly | — | Advisory pilot on one mechanical-drive unit |
| Closed-loop OPC-UA safety case | Design only | SRS / architecture docs | Engineer-in-loop + twin gate before any write |
| OEM residual-life models | Absent | Competitive gap | Do not market as OEM RUL replacement |
| Market readiness | Not OEM-ready | Assessment | Position as co-development pilot |
| Reference case study | Missing | — | Publish anonymized pilot pack after first site |

## Aggregate
- **TRL posture:** 4 (component) / product not TRL 5
- **Market posture:** pilot / co-development
- **Blockers:** real customer data, safety case, commercial reference
- **Last smoke:** OK at 2026-12-15 07:57:35 UTC
