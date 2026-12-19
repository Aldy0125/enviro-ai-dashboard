import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import requests
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from main import BMKG_TIMEOUT_SECONDS, GempaResponse, HealthResponse, app, parse_gempa_xml


VALID_XML = b"""<?xml version="1.0"?>
<Infogempa>
  <gempa>
    <Tanggal>19 Desember 2026</Tanggal>
    <Jam>10:30:00 WIB</Jam>
    <point><coordinates>2.50, 98.80</coordinates></point>
    <Magnitude>4.8</Magnitude>
    <Kedalaman>10 km</Kedalaman>
    <Wilayah>North Sumatra</Wilayah>
    <Potensi>tidak berpotensi tsunami</Potensi>
    <Dirasakan>III MMI</Dirasakan>
  </gempa>
</Infogempa>
"""


class BmkgApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_response_models_are_published_in_openapi(self):
        schema = app.openapi()
        self.assertIn("GempaResponse", schema["components"]["schemas"])
        self.assertIn("GempaData", schema["components"]["schemas"])
        self.assertIn("HealthResponse", schema["components"]["schemas"])

    def test_response_models_validate_api_payloads(self):
        health = self.client.get("/")
        self.assertEqual(HealthResponse(**health.json()).status, "Online")

        with patch(
            "main.requests.get",
            return_value=SimpleNamespace(content=VALID_XML, raise_for_status=lambda: None),
        ):
            response = self.client.get("/api/v1/gempa-realtime")
        payload = GempaResponse(**response.json())
        self.assertEqual(payload.data.magnitude, "4.8")

    def test_health_endpoint(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "Online")

    def test_parse_valid_bmkg_xml(self):
        data = parse_gempa_xml(VALID_XML)
        self.assertEqual(data["magnitude"], "4.8")
        self.assertEqual(data["koordinat"], "2.50, 98.80")
        self.assertEqual(data["wilayah"], "North Sumatra")

    def test_parse_missing_xml_fields_with_safe_fallback(self):
        data = parse_gempa_xml(b"<Infogempa><gempa><Magnitude>3.2</Magnitude></gempa></Infogempa>")
        self.assertEqual(data["magnitude"], "3.2")
        self.assertEqual(data["tanggal"], "Data tidak tersedia")
        self.assertEqual(data["koordinat"], "Data tidak tersedia")

    def test_parse_malformed_xml_raises_value_error(self):
        with self.assertRaisesRegex(ValueError, "malformed XML"):
            parse_gempa_xml(b"<Infogempa><gempa>")

    def test_parse_xml_without_gempa_element_raises_value_error(self):
        with self.assertRaisesRegex(ValueError, "does not contain"):
            parse_gempa_xml(b"<Infogempa></Infogempa>")

    @patch("main.requests.get")
    def test_realtime_endpoint_returns_normalized_json(self, mocked_get):
        mocked_get.return_value = SimpleNamespace(
            content=VALID_XML,
            raise_for_status=lambda: None,
        )
        response = self.client.get("/api/v1/gempa-realtime")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["source"], "BMKG Indonesia")
        self.assertEqual(response.json()["data"]["magnitude"], "4.8")
        mocked_get.assert_called_once_with(
            "https://data.bmkg.go.id/DataMKG/TEWS/autogempa.xml",
            timeout=BMKG_TIMEOUT_SECONDS,
        )

    @patch("main.requests.get", side_effect=requests.Timeout)
    def test_realtime_endpoint_maps_timeout_to_504(self, _mocked_get):
        response = self.client.get("/api/v1/gempa-realtime")
        self.assertEqual(response.status_code, 504)
        self.assertIn("timeout", response.json()["detail"])

    @patch("main.requests.get", side_effect=requests.ConnectionError("network unavailable"))
    def test_realtime_endpoint_maps_upstream_failure_to_502(self, _mocked_get):
        response = self.client.get("/api/v1/gempa-realtime")
        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json()["detail"], "BMKG data source is currently unavailable.")

    @patch(
        "main.requests.get",
        return_value=SimpleNamespace(content=b"<invalid", raise_for_status=lambda: None),
    )
    def test_realtime_endpoint_maps_invalid_xml_to_502(self, _mocked_get):
        response = self.client.get("/api/v1/gempa-realtime")
        self.assertEqual(response.status_code, 502)
        self.assertIn("invalid earthquake bulletin", response.json()["detail"])


if __name__ == "__main__":
    unittest.main()
