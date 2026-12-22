# معماری و جریان داده — Digital-Twine-Gas-Turbine (نسخهٔ Demo)

شاخهٔ ارائه: `fix/phase2-critical-algorithm-corrections` | حالت: Simulation فقط | تاریخ: 2026-12-03

## نمای کلی

```
 datasets/MASTER_DATASET.csv (100,000 رکورد شبیه‌سازی‌شده)
        │
        ├── db-importer ───────────────► MySQL (compressor_db) ──► /api/auth، نشست‌ها، دادهٔ تاریخی
        │
        └── db-streamer ──► Kafka: sensors-raw / sensors-validated
                                   │
        ┌──────────────────────────┼───────────────────────────┐
        ▼                          ▼                           ▼
  influx-writer               dvr-consumer                rtm-consumer
  (measurement:            (اعتبارسنجی/بازپخش)         (Isolation Forest + scaler +
   compressor_metrics)                                    explainer → هشدار ناهنجاری)
        │                                                       │
        ▼                                                       ▼
   InfluxDB ──────────► /api/status/overview ────────► alerts → UI (Alarms/Monitoring)
        │
        ▼
   pdm-batch-runner ──► RUL (rul_model.onnx) + Status (compressor_status.onnx)
                        + Vibration (farid_kaki_vibration_transformer.onnx)

  rto-consumer ──► PPO actor تولیدی (best_ppo_actor.onnx، ورودی 21-بعدی)
        │
        ▼
   Kafka: rto-suggestions ──► app.py listener ──► SocketIO "new_rto_suggestion" ──► UI زنده
```

## اجزای Backend (Flask — `backend/api/app.py`)

- **۱۰ Blueprint با ۳۳ مسیر ثبت‌شده:** auth، data، predict، status/overview، pdm، rto، models (mlops)، control، analysis، governance.
- **احراز هویت:** JWT access/refresh با `python-jose`، نشست‌ها در جدول `user_sessions`، کنترل دسترسی مبتنی بر نقش (admin/engineer/operator/viewer)، rate-limiting روی login، خطای fail-fast اگر `JWT_SECRET_KEY` تنظیم نباشد (حداقل ۳۲ کاراکتر).
- **SocketIO:** async_mode=eventlet؛ رویداد زندهٔ پیشنهاد RTO به فرانت‌اند.
- **Prometheus:** سرور متریک روی پورت 8000 (`backend/core/metrics.py`).
- **مدیریت خطا/بارگذاری مدل:** `BasePredictor` خطای load را می‌گیرد، `session=None` می‌گذارد و `get_status()` وضعیت واقعی را می‌دهد؛ مسیر `/api/models/status` در صورت نبود هر مدل پاسخ 503 می‌دهد (fail-closed). `/api/status/overview` **بدون دادهٔ ساختگی** است: KPI فقط با دسترسی واقعی به InfluxDB برمی‌گردد و در غیر این صورت `status:"unavailable"` + `data_source:"unavailable"` + `simulation:true`.

## جریان کنترل (قفل‌شده در Demo)

- مسیر OPC-UA (`backend/opcua/opcua_client.py`): خواندن آزاد؛ **نوشتن فیزیکی** (هم `write_control_setpoint` و هم `write_node`) با دروازهٔ `OPCUA_PHYSICAL_WRITE_ENABLED=false` رد می‌شود + لیست‌سفید پارامترها + bound checking. پیش‌فرض `.env.example`: خاموش.

## مدل‌های ONNX (`artifacts/`)

| نقش | فایل | وضعیت |
|---|---|---|
| RTO (بهره‌برداری) | best_ppo_actor.onnx | self-contained ✓ load مستقل ✓ |
| RTM (ناهنجاری) | isolation_forest_model.onnx (+ scalerها/explainer) | self-contained ✓ |
| RUL | rul_model.onnx (+ scaler) | self-contained ✓ |
| وضعیت کمپرسور | compressor_status_prediction_model.onnx | self-contained ✓ |
| ارتعاش (Transformer) | farid_kaki_vibration_transformer.onnx | self-contained ✓ (ورودی `(seq, 6)`) |
| DVR | dart_model.onnx | self-contained ✓ |
| Candidate | artifacts/candidates/v1/best_ppo_actor.onnx(+.data) | ایزوله ✓؛ وابستگی به جفت .data (مستند شد) |

جزئیات checksumها و اثبات load مستقل: `download/evidence/p02_onnx_status.md`.

## Frontend (React 19 + Vite + MUI)

- Redux Toolkit (slices: auth، rtm و …)، `apiClient` با axios و interceptor توکن، `socket.io-client` برای رویداد زنده.
- صفحات اصلی: Monitoring، Alarms، Predictive Maintenance، RTO، Control، Governance/Analysis.
- **برچسب صادقانهٔ داده:** `Monitoring.jsx` نشانگر `Live data` یا `Simulation (demo data)` بر اساس منبع واقعی نمایش می‌دهد.
- تست: ۱۴ suite / **۱۶۰ تست PASS** | Build تولیدی Vite موفق.

## لاگ و عیب‌یابی

- Backend: `docker compose logs -f backend` (یا خروجی gunicorn محلی) — سطح INFO با فرمت یکنواخت.
- متریک: `:8000/metrics` (Prometheus)؛ سلامت مدل: `GET /api/models/status`.
- لاگ رد شدن write فیزیکی: پیام `OPC-UA physical writes are disabled; rejecting ... write`.
