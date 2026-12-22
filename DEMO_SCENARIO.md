# سناریوی نمایش محصول — Digital-Twine-Gas-Turbine (نسخهٔ Demo)

مدت زمان: حدود ۱۲ دقیقه | حالت: فقط Simulation | پیش‌نیاز: اجرای موفق `scripts/run_demo.sh`
نکتهٔ ثابت ارائه: هر جا دادهٔ شبیه‌سازی نمایش داده می‌شود، UI خودش برچسب «Simulation (demo data)» دارد — این را در اسلاید معرفی برجسته کنید (شفافیت داده = نقطهٔ قوت محصول).

## مرحلهٔ ۰ — آماده‌سازی (پیش از شروع، ۵ دقیقه)

1. `./scripts/run_demo.sh` را اجرا کنید تا استک بالا بیاید.
2. اثبات سلامت: `curl localhost:5000/` → پیام «Compressor Digital Twin API is running.»
3. اثبات مدل‌ها: `curl localhost:5000/api/models` → برای هر مدل `model_loaded: true`.
4. اثبات ایمنی: در ترمینال، `docker compose exec backend python -c "..."` برای یک setpoint test — پاسخ باید «physical writes are disabled» باشد (فقط خواندنی).

## مرحلهٔ ۱ — ورود و نقش‌ها (۲ دقیقه)

1. در UI (http://localhost:5173) با `demo_admin / DemoAdmin2026!` وارد شوید.
2. JWT و کنترل دسترسی مبتنی بر نقش (admin/engineer/operator/viewer) را نشان دهید: صفحهٔ مدیریت کاربران فقط برای admin باز است.
3. نشست نامعتبر: یک درخواست با توکن دست‌کاری‌شده → پاسخ 401 (fail-closed احراز هویت).

## مرحلهٔ ۲ — جریان دادهٔ زندهٔ شبیه‌سازی‌شده (۳ دقیقه)

1. صفحهٔ Monitoring: دیتاست 100,000 رکوردی از طریق `db-streamer → Kafka → consumers` جریان می‌یابد؛ نمودارهای زندهٔ فشار/دما/ارتعاش با برچسب Simulation نمایش داده می‌شوند.
2. زنجیرهٔ اصلی را روایت کنید: **سنسور شبیه‌سازی → Kafka (sensors-raw/validated) → Digital Twin + RTM + DVR → InfluxDB → UI**.

## مرحلهٔ ۳ — RTM: تشخیص ناهنجاری زنده (۲ دقیقه)

1. صفحهٔ Alarms/Monitoring: مدل Isolation Forest (مدل تولیدی `artifacts/isolation_forest_model.onnx`) ناهنجاری‌های دیتاست را علامت می‌زند.
2. یک رکورد ناهنجار را باز کنید و توضیح دهید: هشدار ثبت، شفافیت مدل، و اینکه بدون مدل بارگذاری‌شده هیچ هشدار ساختگی تولید نمی‌شود (fail-closed).

## مرحلهٔ ۴ — PdM و RUL (۲ دقیقه)

1. صفحهٔ Predictive Maintenance: پیش‌بینی Remaining Useful Life با `rul_model.onnx`.
2. وضعیت کمپرسور با `compressor_status_prediction_model.onnx` و پیش‌بینی ارتعاش با Transformer (`farid_kaki_vibration_transformer.onnx`).
3. پایش پیشگیرانه‌ی `pdm-batch-runner` را در لاگ‌ها نشان دهید.

## مرحلهٔ ۵ — RTO: پیشنهاد بهینه‌سازی (۲ دقیقه)

1. صفحهٔ RTO: پیشنهاد بهینه‌سازی عملیاتی با عامل PPO تولیدی (`best_ppo_actor.onnx` — فایل ONNX خودکفا).
2. پیشنهاد فقط «پیشنهاد» است: روی page کنترل نشان دهید که تلاش برای اعمال setpoint فیزیکی با پیام «OPC-UA physical writes are disabled; rejecting setpoint write» رد می‌شود — **هیچ کنترل فیزیکی در Demo ممکن نیست**.
3. جریان: `rto-consumer → Kafka (rto-suggestions) → SocketIO → UI` — پیام زندهٔ «new_rto_suggestion» را نشان دهید.

## مرحلهٔ ۶ — بستن ارائه (۱ دقیقه)

- جمع‌بندی: zنجیرهٔ کامل داده در حالت Simulation، امنیت احراز هویت، fail-closed در همهٔ لایه‌ها، مدل‌های ONNX خودکفا و قابل‌بارگذاری مستقل.
- فهرست شفاف محدودیت‌ها و مسیر Production را از `DEMO_GUIDE.md` مرور کنید (صادق بودن دربارهٔ محدودیت‌ها اعتماد می‌سازد).

## چک‌لیست تکرارپذیری (قبل از هر ارائه)

- [ ] `curl localhost:5000/` پاسخ 200
- [ ] `curl localhost:5000/api/models` همه `model_loaded: true`
- [ ] ورود `demo_admin` موفق
- [ ] برچسب Simulation در صفحهٔ Monitoring دیده می‌شود
- [ ] تلاش برای write فیزیکی رد می‌شود (لاگ warning)
