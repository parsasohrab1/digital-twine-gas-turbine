# محدودیت‌های فعلی و موارد باقی‌مانده برای Production واقعی

تاریخ: 2026-12-03 | شاخه: `fix/phase2-critical-algorithm-corrections`

## الف) محدودیت‌های نسخهٔ Demo (شفاف و عمدی)

1. **دادهٔ شبیه‌سازی‌شده:** تمام داده‌ها از `datasets/MASTER_DATASET.csv` می‌آیند؛ `simulation:true` در API و برچسب «Simulation (demo data)» در UI. هیچ دادهٔ زندهٔ توربین وجود ندارد.
2. **بدون Docker در محیط تأیید فعلی:** مسیر یک‌مرحله‌ای `scripts/run_demo.sh` (docker compose) به‌صورت استاتیک اعتبارسنجی شد (سرویس‌ها، env_file، گیت ایمنی)؛ اجرای کامل استک نیازمند میزبان با Docker است. اجرای محلی Backend و Frontend به‌صورت واقعی اثبات شد.
3. **مسیرهای وابسته به DB بدون استک کامل:** login/overview بدون MySQL/InfluxDB پاسخ fail-closed می‌دهند (401 invalid credentials / `status:"unavailable"`) — این رفتار عمدی است.
4. **حالت local بدون Kafka:** SocketIO/listenerهای Kafka در حالت `--local` غیرفعال‌اند (`TESTING=true`)؛ رویداد زندهٔ RTO فقط در استک کامل فعال است.
5. **overview KPI:** فقط با InfluxDB واقعی پر می‌شود؛ تا آن زمان خالی (بدون مقدار ساختگی).
6. **candidate RTO:** جدا در `artifacts/candidates/v1/` نگه داشته شده و وابستگی جفت `.data` آن مستند است؛ در هیچ مسیر production استفاده نمی‌شود.
7. **پوشش تست:** گیت 85٪ در CI؛ پوشش واقعی پس از اجرای کامل suite در لاگ تست ثبت می‌شود.

## ب) موارد باقی‌مانده برای Production واقعی (به ترتیب اولویت)

1. **تأیید استک کامل روی میزبان Docker** (docker compose up + health check همهٔ سرویس‌ها) — تنها گام باقی‌ماندهٔ اثبات اجرای یک‌مرحله‌ای.
2. **چرخهٔ احراز هویت refresh-token** (endpoint renew) و اتصال `session_manager` به Redis برای TTL/انصراف نشست در مقیاس.
3. **Migrations دیتابیس** (Alembic) به‌جای ساخت دستی جداول در `init_demo_db.py`.
4. **مدیریت Secrets** (Vault/SOPS) — هیچ secret در repo نیست؛ `.env.example` فقط placeholder دارد.
5. **HTTPS/TLS روی ingress** و محدودسازی CORS به دامنهٔ واقعی (الان localhost/5173/3000).
6. **OPC-UA واقعی:** اتصال به سرور واقعی توربین فقط با review امنیتی؛ `OPCUA_PHYSICAL_WRITE_ENABLED` باید در production نیز false بماند مگر با پروتکل تغییر setpoint مصوب.
7. **مانیتورینگ/alerting عملیاتی:** Grafana dashboards + هشدار SLO (الان فقط Prometheus metrics خام).
8. **پایش drift مدل و بازآموزی برنامه‌ریزی‌شده** با MLOps (MLflow نصب است ولی چرخهٔ retrain automation تعریف نشده).
9. **تست بار و مقاومت** (Kafka/consumer lag، timeoutهای Influx) قبل از بهره‌برداری.
10. **بازبینی مجدد پوشش تست** به‌سمت معیار 90٪+ برای ماژول‌های کنترل-نزدیک (opcua، rto-consumer).

## ج) آنچه در این نسخه اصلاح/تثبیت شد (خلاصه)

- پین‌های نصب‌ناپذیر `asyncua==1.0.9` و `arviz==0.19.2` اصلاح شدند (1.0.6 / 0.19.0)، legacy `opcua` حذف شد، `protobuf==5.29.6` و پین‌های gunicorn/eventlet/gevent-websocket/treeinterpreter برای حل‌پذیری قطعی اضافه شدند.
- دروازهٔ ایمنی `write_node` (نوشتن خام OPC-UA) + مستندسازی فلگ در `.env.example`.
- `/api/status/overview` از دادهٔ mock به قرارداد fail-closed واقعی تبدیل شد (+تست).
- Blocker ورود در استقرار تازه: `scripts/init_demo_db.py` (schema + admin demo، idempotent).
- `scripts/run_demo.sh` یک‌مرحله‌ای (full-stack و local) + `DEMO_GUIDE.md` + `DEMO_SCENARIO.md` + `docs/ARCHITECTURE.md`.
