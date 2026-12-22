"""Exercise dashboard interactions in Chrome without an API server or CDN."""
import csv
import shutil
from pathlib import Path

import pandas as pd
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def exercise(browser, width, rows):
    page = browser.new_page(viewport={"width": width, "height": 900})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.route("https://cdn.jsdelivr.net/**", lambda route: route.abort())
    summary = {"source": "imported" if width == 390 else "synthetic",
               "total_data": len(rows), "total_normal": 950, "total_anomaly": 50,
               "average_temperature": 29, "average_co2": 500, "average_humidity": 79,
               "average_pm25": 40, "average_noise": 50}
    headers = {"Access-Control-Allow-Origin": "*"}
    page.route("http://127.0.0.1:5000/api/**", lambda route: route.fulfill(
        json=summary if "summary" in route.request.url else rows, headers=headers))
    page.goto((ROOT / "frontend/index.html").as_uri())
    page.wait_for_selector('#apiStatus[data-state="connected"]', timeout=8000)
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    expected_source = "Imported sensor capture · UTC" if width == 390 else "Full dataset summary · Simulated readings"
    assert page.inner_text("#sourceLabel") == expected_source
    assert page.is_visible("#chartNotice")
    assert page.is_visible("#trendPlot")
    assert page.locator("#trendPlot polyline").count() == 1
    assert page.locator("#trendStats dd").count() == 4
    latest = [r["temperature"] for r in rows[-50:]]
    assert page.locator("#trendStats dd").first.inner_text() == f"{min(latest):.2f}"
    page.select_option("#channel", "pm25")
    assert "PM2.5" in page.inner_text("#trendDetail")
    original_stats = page.inner_text("#trendStats")
    page.select_option("#smoothing", "6")
    assert "6-sample mean" in page.inner_text("#trendScale")
    assert page.inner_text("#trendStats") == original_stats
    points = page.locator("#trendPlot polyline").get_attribute("points")
    assert len(points.split()) == 45
    page.click("#dailyBreakdown summary")
    counts = page.locator("#dailyBody tr td:nth-child(2)").all_text_contents()
    assert sum(map(int, counts)) == 50
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    page.click("#older")
    assert "Page 2/" in page.inner_text("#tableCount")
    page.select_option("#label", "Anomaly")
    page.select_option("#dataLimit", "all")
    assert page.locator("#dataTable tr").count() == 20
    with page.expect_download() as download:
        page.click("#export")
    with download.value.path().open(encoding="utf-8", newline="") as handle:
        exported = list(csv.DictReader(handle))
    expected = [r["timestamp"] for r in rows if r["anomaly_label"] == "Anomaly"]
    assert [r["timestamp"] for r in exported] == expected
    page.fill("#start", "2026-01-03")
    page.fill("#end", "2026-01-01")
    assert page.is_disabled("#export")
    assert page.is_hidden("#trends")
    assert page.locator("#dailyBody tr").count() == 0
    page.click("[type=reset]")
    page.wait_for_selector("#dataTable tr")
    assert page.input_value("#start") == page.input_value("#end") == ""
    assert page.input_value("#dataLimit") == "50"
    assert page.input_value("#label") == ""
    assert "50 readings" in page.inner_text("#selection")
    assert page.is_visible("#trends")
    assert page.input_value("#channel") == "temperature"
    assert page.input_value("#smoothing") == "1"
    assert page.is_hidden("#dailyBody")
    page.route("**/api/summary", lambda route: route.fulfill(status=503, headers=headers))
    page.click("#refresh")
    page.wait_for_selector('#apiStatus[data-state="error"]', timeout=8000)
    assert page.inner_text("#apiStatus") == "Summary unavailable"
    assert page.inner_text("#sourceLabel") == "Source unavailable"
    assert page.inner_text("#totalData") == "—"
    assert page.is_visible("#dataTable tr")
    assert page.is_visible("#trendPlot")
    page.route("**/api/visualization", lambda route: route.fulfill(status=503, headers=headers))
    page.click("#refresh")
    page.wait_for_function("document.getElementById('apiStatus').textContent === 'API unavailable'", timeout=8000)
    assert page.is_hidden("#trends")
    assert page.locator("#trendPlot polyline").count() == 0
    assert page.is_disabled("#export")
    assert not errors, errors
    page.close()
    print(f"Dashboard smoke test passed at {width}px")


if __name__ == "__main__":
    data = pd.read_csv(ROOT / "ai_model/anomaly_result.csv").to_dict("records")
    with sync_playwright() as playwright:
        executable = shutil.which("google-chrome") or shutil.which("chromium")
        browser = playwright.chromium.launch(executable_path=executable)
        for viewport in (390, 1280):
            exercise(browser, viewport, data)
        browser.close()
