# گزارش تست و پوشش — نسخهٔ Demo

تاریخ اجرا: 2026-12-05 (به‌روزرسانی PR #1) | شاخه: `fix/phase2-critical-algorithm-corrections`
محیط: clean venv (Python 3.12.16) + نصب گروهی قطعی (`scripts/install_backend_groups.sh`)

## Backend — pytest (گیت CI: `--cov-fail-under=85`)

```
فرمان:  python -m pytest tests/ --maxfail=10 --tb=short --cov=backend --cov-branch --cov-report=term
نتیجه:  420 passed, 2 skipped, 0 failed   (83.90s)
exit:   0
```

پوشش خط و شاخه (جداگانه، از گزارش coverage با branch mode):

| معیار | مقدار |
|---|---|
| پوشش خط (Line) | **89.85%** (3257/3625 statement) |
| پوشش شاخه (Branch) | **83.38%** (637/764 شاخه پوشش‌یافته؛ 127 شاخه partial) |
| پوشش ترکیبی (Line+Branch) | **87.40%** — بالای گیت 85% ✓ |

اجرای کامل suite پس از ارتقای وابستگی‌های امنیتی (certifi 2026.10.18، cryptography 50.0.0، urllib3 2.8.0، kafka-python 2.3.2، onnx 1.22.0 + onnxruntime 1.32.0، keras 3.12.0 و بقیه pins جدول Trivy) بدون هیچ شکستی تکرار شد؛ هیچ تستی حذف یا غیرفعال نشد.

- شامل: تست‌های collector+GAE (P0-1)، ایمنی OPC-UA (`test_opcua_safety.py`)، مدل‌ها (`test_ml_modules.py`)، APIها و governance، و تست‌های یکپارچگی Kafka/InfluxDB/API (`tests/integration/`).
- دو تست اصلاح‌شده در این نسخه به قراردادهای صحیح جدید ارتقا یافتند:
  - `test_opcua_write_node_paths`: نوشتن خام OPC-UA باید **به‌صورت پیش‌فرض رد شود** و فقط با `OPCUA_PHYSICAL_WRITE_ENABLED=true` و اتصال سالم موفق باشد (قرارداد ایمنی جدید).
  - `test_overview_endpoint`: هیچ KPI ساختگی سرو نمی‌شود؛ بدون منبع دادهٔ واقعی `status:"unavailable"` است (قرارداد fail-closed جدید).
- لاگ کامل: `download/evidence/backend_tests_final.log` (و نسخهٔ قبلی `backend_tests_full2.log`).

## Frontend — jest

```
فرمان:  npm ci && npm test
نتیجه:  Test Suites: 14 passed, 14 total | Tests: 160 passed, 160 total (36.9s)
```

- شامل تست صفحات (branches/gapclosing/industrial/pages)، slices (auth/rtm)، components و ProtectedRoute.
- لاگ کامل: `download/evidence/fe_tests.log`

## Build تولیدی Frontend — Vite (از محیط تمیز npm ci)

```
فرمان:  npm run build
نتیجه:  ✓ built in 17.24s   (فقط هشدار اندازهٔ chunk >500kB — غیرمسدودکننده)
```

## اثبات اجرای تمیز Backend (بدون docker، TESTING=true)

```
فرمان:  gunicorn --worker-class eventlet --workers 1 --bind 127.0.0.1:5000 backend.api.app:app
GET  /                    → 200 {"message":"Compressor Digital Twin API is running."}
GET  /api/models/status   → 200 {"rtm_anomaly_detector":{"model_loaded":true,...},
                               "pdm_rul_predictor":{"model_loaded":true},
                               "rto_optimizer":{"model_loaded":true}}
GET  /api/status/overview → 200 {"status":"unavailable","data_source":"unavailable",
                               "simulation":true,"model_status":{...همه true...}}
POST /api/auth/login      → 401 {"error":"Invalid credentials"} (بدون MySQL — fail-closed، بدون کرش)
مسیرهای ثبت‌شده: 33 (۱۰ blueprint)
```

- همهٔ مدل‌های تولیدی ONNX در همین اجرای تمیز load شدند (مدل‌های self-contained — شاهد P0-2).
- لاگ‌ها: `download/evidence/backend_smoke.log`، `gunicorn2.log`

## تست یکپارچگی زنجیرهٔ اصلی

- `tests/integration/test_kafka_influxdb_api.py` در مجموعهٔ سبز بالا (mock شده — بدون سرویس بیرونی).
- جریان دادهٔ واقعی (dataset→Kafka→consumers→InfluxDB→UI) در استک docker compose اجرا می‌شود؛ روی میزبان Docker با `scripts/run_demo.sh` تأیید نهایی می‌گیرد (محدودیت محیط فعلی: Docker در دسترس نیست — ثبت صادقانه).

## جمع‌بندی گیت‌ها

| گیت | هدف | نتیجه |
|---|---|---|
| Backend pytest+coverage | ≥85% | **87.40% ✓** |
| Frontend jest | all pass | **160/160 ✓** |
| Vite build | success | **✓** |
| Health + models/status | 200 + all loaded | **✓** |
| Fail-closed login/overview بدون زیرساخت | no fake data | **✓** |
