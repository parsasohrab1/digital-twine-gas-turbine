# Daily product watch

Scheduled (and manually triggered) health + market watch for **digital-twin-gas-turbine**.

## What it does
1. **Smoke:** `compileall` on `backend/`, critical file checks, optional pytest subset + flake8 if installed.
2. **Dependencies:** `pip list --outdated` and `pip-audit` when available; otherwise fingerprints `requirements.txt`.
3. **Competitor / tech watch:** reads public RSS feeds and homepage reachability from `config.json` (no API key required).
4. **Maturity scorecard:** refreshes `maturity-scorecard.md` (TRL 4 / not OEM-ready posture).
5. **Publish:** writes `ops/daily-watch/out/daily-report-YYYY-MM-DD.md` + `latest.json` as a workflow artifact and upserts a single GitHub issue titled `Daily product watch` with label `daily-watch`.

## Local run
```bash
python3 ops/daily-watch/run_daily_watch.py --dry-run
```
`--dry-run` skips GitHub issue updates.

## Optional secrets
| Name | Purpose |
|------|---------|
| `GITHUB_TOKEN` / `GH_TOKEN` | Upsert the `daily-watch` issue (provided automatically in Actions). |
| `NEWS_API_KEY` | Reserved for richer news search; **not required** for basic mode. |

Documented in `config.json` → `optional_secrets`. Basic mode never fails solely because secrets are missing.

## Config
Edit competitor homes/feeds/keywords in `config.json`. Keep feeds public and polite (User-Agent set; small payloads).

## Honesty
This job does **not** claim field deployment or OEM-ready status. Scorecard defaults match `docs/TRL.md` (TRL 4 research component).
