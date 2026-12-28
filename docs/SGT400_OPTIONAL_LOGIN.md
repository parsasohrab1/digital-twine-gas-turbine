# Optional login and isolated demo API

The dashboard opens in guest mode. Login is optional; a 401 for the active token clears the session without navigation. Logging out returns to the dashboard. The Control page is a simulated visualization only. Actual control routes keep their existing JWT, RBAC and engineer approval checks.

Unauthenticated dashboard pages GET /api/demo/dvr, /api/demo/rul, /api/demo/rto and /api/demo/pdm. These return fixed, explicitly synthetic fixtures (not plant data) and accept no mutations. No guest token is created and the demo blueprint never imports the industrial pipeline. Missing or invalid responses stay unavailable. Authenticated dashboards retain their existing operational evidence paths; demo data is not used as operational fallback.

Full Flask deployment registers the demo blueprint in the main app. To preview without Kafka, OPC-UA or a database, run from the repository root with Flask installed:

    python -m backend.api.routes.demo_routes

Then in the frontend set TURBINE_DEMO_API_TARGET=http://127.0.0.1:5181 and start Vite. TURBINE_API_TARGET can point to the actual authenticated backend; otherwise only the demo API is guaranteed by the isolated process. The demo server binds loopback only.

Backend test: python -m unittest discover -s tests -p test_twin_demo_api.py
Frontend test: npm test -- --runInBand

## Live illustrative component telemetry

GET /api/demo/components returns nine component models, each with three labeled channels, generated_at, and a simulated health indicator. The browser refreshes every five seconds, marks stale data unavailable, and never uses this model as operational telemetry. Model values and health scores have no OEM calibration. Plant-tag maps, historian access and validated diagnosis remain necessary for actual component measurements.

To build the isolated demo backend in Docker, stop the standalone Python preview first to free loopback port 5181, then run:

    docker compose -p sgt400-demo -f docker-compose.sgt400-demo.yml up --build -d

The Vite preview continues to proxy /api/demo to port 5181. The standard docker-compose.yml full Flask backend exposes the same endpoints after rebuilding. The demo container has no network connection to plant infrastructure configured, no industrial clients or credentials, and no command endpoints.

To build and run the full isolated Docker dashboard (optional UI profile):

    docker compose -p sgt400-demo -f docker-compose.sgt400-demo.yml --profile ui up --build -d

Open http://localhost:5182. This profile is local demo-only and has no operational authentication service. For authenticated operation use the existing full stack and configure the real API target. Do not bind demo preview publicly. Browser smoke check: from frontend, run node scripts/guest-browser-smoke.mjs with CHROME_PATH set to the Chromium executable and SMOKE_URL set to the preview URL.
