# راهنمای نصب و اجرای Demo — Digital-Twine-Gas-Turbine

نسخهٔ ارائه: شاخهٔ `fix/phase2-critical-algorithm-corrections`
حالت اجرا: **Simulation فقط** — هیچ اتصالی به توربین واقعی برقرار نمی‌شود و تمام داده‌ها در UI با برچسب Simulation نمایش داده می‌شوند.

## پیش‌نیازها

| ابزار | نسخه | برای |
|---|---|---|
| Docker + Docker Compose | هر نسخه با compose v2 | اجرای کامل یک‌مرحله‌ای (MySQL، Kafka، InfluxDB، Backend) |
| Python | 3.10 – 3.12 | اجرای محلی Backend |
| Node.js | 18+ | اجرای Frontend |
| حافظه | حداقل 4GB آزاد | سرویس‌های زیرساخت + مدل‌ها |

## راه یک‌مرحله‌ای (Full Stack)

```bash
git clone https://github.com/Parsel-Official/digital-twine-gas-turbine.git
cd digital-twine-gas-turbine
git checkout fix/phase2-critical-algorithm-corrections
./scripts/run_demo.sh
```

این اسکریپت به‌ترتیب:
1. `.env` را از `.env.example` می‌سازد (در صورت نبود).
2. کل استک را بالا می‌آورد: `kafka`، `influxdb`، `mysql`، `db-importer` (بارگذاری `datasets/MASTER_DATASET.csv`، 100,000 رکورد)، `db-streamer`، `influx-writer`، `dvr-consumer`، `rtm-consumer`، `rto-consumer`، `pdm-batch-runner` و `backend` (gunicorn روی پورت 5000).
3. سلامت Backend را polling می‌کند (`curl localhost:5000/`).
4. با `scripts/init_demo_db.py` جداول `users` و `user_sessions` را می‌سازد و یک ادمین Demo می‌سازد (idempotent — اجرای تکراری امن است).
5. Frontend را با `npm ci && npm run dev` روی پورت 5173 اجرا می‌کند.

**آدرس‌ها:** API: `http://localhost:5000` — UI: `http://localhost:5173`
**ورود Demo:** `demo_admin` / `DemoAdmin2026!` (فقط برای Demo؛ در Production حتماً با متغیرهای `DEMO_ADMIN_USER` / `DEMO_ADMIN_PASSWORD` عوض شود.)

## راه محلی (بدون Docker — فقط Backend و مدل‌ها)

برای ارائهٔ سریع API و مدل‌ها بدون زیرساخت:

```bash
./scripts/run_demo.sh --local
```

- Backend با gunicorn روی `127.0.0.1:5000` بالا می‌آید و **همهٔ مدل‌های ONNX تولیدی** (RTM، RUL، RTO، Status، Vibration، DVR) را از `artifacts/` بارگذاری می‌کند.
- مسیرهای وابسته به DB (مثل `/api/auth/login` و `/api/status/overview`) بدون MySQL پاسخ fail-closed می‌دهند — این رفتار صحیح و عمدی است؛ برای ورود، استک کامل را اجرا کنید.

## نصب دستی (اگر اسکریپت را نمی‌خواهید)

```bash
# Backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
gunicorn --worker-class eventlet --workers 1 --bind 127.0.0.1:5000 backend.api.app:app

# Frontend (ترمینال دوم)
cd frontend && npm ci && npm run dev   # http://localhost:5173

# Demo DB (پس از اجرای MySQL)
python scripts/init_demo_db.py
```

## ایمنی اجرا (بسیار مهم)

- `OPCUA_PHYSICAL_WRITE_ENABLED=false` (پیش‌فرض `.env.example`): هر write فیزیکی — هم setpoint و هم write خام نود — **رد می‌شود** و پیام هشدار ثبت می‌گردد. این فلگ را **هرگز** در برابر تجهیز واقعی true نکنید.
- تمام سرویس‌های داده از دیتاست شبیه‌سازی‌شده می‌خوانند؛ هیچ مسیر اتصال به PLC/توربین واقعی در Demo فعال نیست.
- در UI، وقتی دادهٔ زنده موجود نباشد، نشانگر «Simulation (demo data)» نمایش داده می‌شود؛ هیچ دادهٔ ساختگی به‌عنوان دادهٔ زنده معرفی نمی‌شود.
- اگر مدل یا داده معتبر در دسترس نباشد، سرویس‌ها fail-closed عمل می‌کنند (`model_loaded=false` گزارش می‌شود، خروجی ساختگی تولید نمی‌شود).

## عیب‌یابی

- لاگ‌ها: `docker compose logs -f backend` (یا خروجی gunicorn در حالت محلی).
- اگر backend بالا نیامد: `pip install -r requirements.txt` را جدا اجرا کنید و خطا را ببینید (پین‌ها با pip 2026 اعتبارسنجی شده‌اند).
- اگر login خطا داد: `docker compose exec backend python scripts/init_demo_db.py` را یک‌بار اجرا کنید (خروجی `Demo DB ready` باید دیده شود).
- وضعیت مدل‌ها: `curl localhost:5000/api/models` — هر مدل باید `model_loaded: true` بدهد.
