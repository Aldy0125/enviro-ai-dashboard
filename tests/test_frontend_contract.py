import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class FrontendContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
        cls.javascript = (ROOT / "frontend" / "script.js").read_text(encoding="utf-8")

    def test_chartjs_dependency_is_version_pinned(self):
        self.assertIn("chart.js@4.6.3/dist/chart.umd.min.js", self.html)
        self.assertNotIn("cdn.jsdelivr.net/npm/chart.js\"", self.html)

    def test_api_status_is_accessible_and_starts_in_loading_state(self):
        self.assertIn('id="apiStatus"', self.html)
        self.assertIn('data-state="loading"', self.html)
        self.assertIn('aria-live="polite"', self.html)
        self.assertIn('role="status"', self.html)

    def test_frontend_checks_http_status_before_parsing_json(self):
        self.assertIn("if (!response.ok)", self.javascript)
        self.assertIn("return response.json()", self.javascript)

    def test_table_renderer_uses_text_nodes_not_dynamic_html(self):
        self.assertIn("function appendTextCell", self.javascript)
        self.assertIn("cell.textContent", self.javascript)
        self.assertIn("document.createElement", self.javascript)
        self.assertNotIn("innerHTML", self.javascript)

    def test_frontend_api_base_url_can_be_configured(self):
        self.assertIn("window.ENVIRO_API_BASE_URL", self.javascript)

    def test_dashboard_chart_ids_exist_in_html(self):
        for chart_id in ("tempHumidityChart", "airQualityChart", "anomalyChart"):
            with self.subTest(chart_id=chart_id):
                self.assertIn(f'id="{chart_id}"', self.html)
                self.assertIn(f'getElementById("{chart_id}")', self.javascript)


if __name__ == "__main__":
    unittest.main()
