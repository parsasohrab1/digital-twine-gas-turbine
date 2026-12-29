import unittest
from scripts.offline_replay import Replay, load_rows, project_rules, rule_evidence, SOURCE

class OfflineReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.replay = Replay(load_rows(limit=120), seconds=100000)

    def test_snapshot_original_numeric_channels(self):
        code, response = self.replay.response("/data/real-time", {})
        self.assertEqual(code, 200)
        self.assertEqual(response["source"], SOURCE)
        self.assertEqual(response["signals"], self.replay.rows[0][1])
        self.assertEqual(len(response["signals"]), 41)
        self.assertEqual(response["recorded_timestamp"], self.replay.rows[0][0])

    def test_dvr_checks_and_no_statistical_claim(self):
        code, rows = self.replay.response("/data/dvr/latest", {})
        self.assertEqual(code, 200)
        self.assertIn("rule_pressure_in", rows[0])
        self.assertNotIn("Data_Quality_Score", rows[0])
        checks = rule_evidence(self.replay.rows[0][1], self.replay.rows[0][1], project_rules())
        self.assertEqual(rows[0]["all_rules_pass"], checks["all_rules_pass"])

    def test_benchmark_not_operational_rul(self):
        code, result = self.replay.response("/predict/rul", {})
        self.assertEqual(code, 200)
        self.assertIn("benchmark_predicted_rul", result)
        self.assertNotIn("rul_value", result)

    def test_no_control_route(self):
        self.assertEqual(self.replay.response("/control/start", {})[0], 404)

    def test_unknown_channel_empty(self):
        code, series = self.replay.response("/data/series", {"field": ["missing"]})
        self.assertEqual(code, 200)
        self.assertEqual(series["records"], [])
        self.assertEqual(series["status"], "unavailable")

if __name__ == "__main__":
    unittest.main()
