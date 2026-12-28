import unittest
from backend.api.routes.demo_routes import create_demo_app

class DemoApiTests(unittest.TestCase):
    def setUp(self):
        self.client = create_demo_app().test_client()

    def test_public_read_only_fixtures(self):
        for module in ("dvr", "rul", "rto", "pdm"):
            with self.subTest(module=module):
                result = self.client.get("/api/demo/" + module)
                self.assertEqual(result.status_code, 200)
                payload = result.get_json()
                self.assertEqual(payload["mode"], "demo")
                self.assertEqual(payload["source"], "static_synthetic_fixture")
                self.assertTrue(payload["read_only"])
                self.assertFalse(payload["plant_data"])
                self.assertTrue(payload["data"])
                self.assertEqual(result.headers["Cache-Control"], "no-store")
                for verb in ("POST", "PUT", "PATCH", "DELETE"):
                    self.assertEqual(self.client.open("/api/demo/" + module, method=verb).status_code, 405)

    def test_live_components_cover_all_assemblies_and_change(self):
        from datetime import datetime, timedelta, timezone
        from backend.api.routes.demo_routes import component_snapshot
        now = datetime.now(timezone.utc)
        a, b = component_snapshot(now), component_snapshot(now + timedelta(seconds=5))
        expected = {"inlet", "comp1", "comp2", "combustion", "turbine1", "turbine2", "exhaust", "shaft", "bearings"}
        self.assertEqual(set(a["components"]), expected)
        for key, row in a["components"].items():
            self.assertIn("temperature", row["channels"])
            self.assertGreaterEqual(len(row["channels"]), 3)
            self.assertNotEqual(row["channels"], b["components"][key]["channels"])
            self.assertTrue(0 <= row["simulation_health"] <= 100)
        result = self.client.get("/api/demo/components")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json["source"], "synthetic_live_model")
        self.assertFalse(result.json["plant_data"])
        self.assertEqual(self.client.post("/api/demo/components").status_code, 405)

    def test_no_command_or_auth_routes_in_isolated_preview(self):
        self.assertEqual(self.client.get("/api/demo/control").status_code, 404)
        for path in ("/api/control/settings", "/api/control/actions/123/approve",
                     "/api/control/actions/123/execute", "/api/auth/login"):
            self.assertEqual(self.client.post(path, json={}).status_code, 404)

if __name__ == "__main__":
    unittest.main()
