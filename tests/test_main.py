import unittest
from unittest.mock import patch

import main


class IntelligenceOrchestrationTests(unittest.TestCase):
    @patch("main.run_weekly_intelligence", return_value={"published": False})
    @patch("main.run_daily_intelligence", return_value={"news": {"sources_checked": 5}, "issues": []})
    def test_daily_intelligence_runs(self, daily, weekly):
        result = main.run(daily_report=True, path="test.db")
        daily.assert_called_once_with("test.db")
        weekly.assert_called_once_with("test.db")
        self.assertEqual(main.exit_status(result), 0)

    @patch("main.run_daily_intelligence", side_effect=RuntimeError("source unavailable"))
    def test_intelligence_failure_is_reported(self, _daily):
        result = main.run(path="test.db")
        self.assertIn("AI intelligence engine failed", result["issues"][0])
        self.assertEqual(main.exit_status(result), 1)

    def test_total_source_outage_fails(self):
        result = {
            "results": {
                "intelligence": {
                    "news": {"sources_checked": 0},
                    "issues": ["every source failed"],
                }
            },
            "issues": ["every source failed"],
        }
        self.assertEqual(main.exit_status(result), 1)


if __name__ == "__main__":
    unittest.main()
