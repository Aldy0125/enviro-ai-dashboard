const API_BASE_URL = (window.ENVIRO_API_BASE_URL || "http://127.0.0.1:5000").replace(/\/+$/, "");

let visualizationData = [];
let tempHumidityChart;
let airQualityChart;
let anomalyChart;

async function fetchJson(path) {
    const response = await fetch(`${API_BASE_URL}${path}`, { signal: AbortSignal.timeout(12000) });
    if (!response.ok) {
        throw new Error(`API request failed (${response.status}) for ${path}`);
    }
    return response.json();
}

function setApiStatus(state, message) {
    const status = document.getElementById("apiStatus");
    if (!status) return;
    status.dataset.state = state;
    status.textContent = message;
}

async function fetchSummary() {
    try {
        const summary = await fetchJson("/api/summary");

        document.getElementById("totalData").textContent = summary.total_data;
        document.getElementById("totalNormal").textContent = summary.total_normal;
        document.getElementById("totalAnomaly").textContent = summary.total_anomaly;
        document.getElementById("avgTemperature").textContent = summary.average_temperature;
        document.getElementById("avgHumidity").textContent = summary.average_humidity;
        document.getElementById("avgPm25").textContent = summary.average_pm25;
        document.getElementById("avgCo2").textContent = summary.average_co2;
        document.getElementById("avgNoise").textContent = summary.average_noise;

        generateInsight(summary);
        return true;
    } catch (error) {
        console.error("Failed to fetch summary:", error);
        document.querySelectorAll(".card [id]").forEach(node => { node.textContent = "—"; });
        document.getElementById("insightText").textContent =
            "Environmental summary is unavailable. Check that the Flask API is running and the dataset is valid.";
        return false;
    }
}

async function fetchVisualizationData() {
    try {
        visualizationData = await fetchJson("/api/visualization");
        const start = document.getElementById("start");
        const end = document.getElementById("end");
        if (visualizationData.length) {
            start.min = end.min = visualizationData[0].timestamp.slice(0, 10);
            start.max = end.max = visualizationData.at(-1).timestamp.slice(0, 10);
        }
        updateDashboard();
        return true;
    } catch (error) {
        console.error("Failed to fetch visualization data:", error);
        visualizationData = [];
        updateDashboard();
        return false;
    }
}

function getLimitedData() {
    return readings.selectReadings(visualizationData, {
        start: document.getElementById("start").value,
        end: document.getElementById("end").value,
        label: document.getElementById("label").value,
        condition: document.getElementById("condition").value,
        limit: document.getElementById("dataLimit").value
    });
}

function updateDashboard() {
    const data = getLimitedData();

    const selection = document.getElementById("selection");
    const start = document.getElementById("start").value;
    const end = document.getElementById("end").value;
    selection.textContent = data.length
        ? data.length + " readings · " + data[0].timestamp + " — " + data.at(-1).timestamp
        : start && end && end < start ? "The end date precedes the start date." : "No readings match these filters.";
    if (data.length) {
        const stats = readings.metrics(data);
        selection.textContent += " · " + stats.count + " flagged (" + stats.percent + "%) · Peak PM2.5 " + stats.peak;
    }
    document.getElementById("export").disabled = !data.length;
    renderTable(data);
    const available = typeof Chart === "function";
    const notice = document.getElementById("chartNotice");
    notice.hidden = available || data.length === 0;
    notice.textContent = available ? "" : "Charts could not load. The readings table remains available.";
    for (const id of ["charts", "anomaly"]) {
        document.getElementById(id).hidden = !available || !data.length;
    }
    if (available && data.length) {
        renderTempHumidityChart(data);
        renderAirQualityChart(data);
        renderAnomalyChart(data);
    }
}

function renderTempHumidityChart(data) {
    const labels = data.map(item => item.timestamp);
    const temperature = data.map(item => item.temperature);
    const humidity = data.map(item => item.humidity);

    if (tempHumidityChart) {
        tempHumidityChart.destroy();
    }

    tempHumidityChart = new Chart(document.getElementById("tempHumidityChart"), {
        type: "line",
        data: {
            labels,
            datasets: [
                {
                    label: "Temperature (°C)",
                    data: temperature,
                    borderWidth: 2,
                    tension: 0
                },
                {
                    label: "Humidity (%)",
                    data: humidity,
                    borderWidth: 2,
                    tension: 0
                }
            ]
        },
        options: {
            responsive: true,
            animation: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? false : { duration: 250 },
            plugins: {
                legend: { position: "top" }
            },
            scales: {
                x: {
                    ticks: { maxTicksLimit: 8 }
                }
            }
        }
    });
}

function renderAirQualityChart(data) {
    const labels = data.map(item => item.timestamp);
    const pm25 = data.map(item => item.pm25);
    const co2 = data.map(item => item.co2);

    if (airQualityChart) {
        airQualityChart.destroy();
    }

    airQualityChart = new Chart(document.getElementById("airQualityChart"), {
        type: "line",
        data: {
            labels,
            datasets: [
                {
                    label: "PM2.5",
                    data: pm25,
                    borderWidth: 2,
                    tension: 0
                },
                {
                    label: "CO2 (ppm)",
                    data: co2,
                    borderWidth: 2,
                    tension: 0,
                    yAxisID: "y1"
                }
            ]
        },
        options: {
            responsive: true,
            animation: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? false : { duration: 250 },
            plugins: {
                legend: { position: "top" }
            },
            scales: {
                x: {
                    ticks: { maxTicksLimit: 8 }
                },
                y: { beginAtZero: true },
                y1: {
                    beginAtZero: true,
                    position: "right",
                    grid: { drawOnChartArea: false }
                }
            }
        }
    });
}

function renderAnomalyChart(data) {
    const labels = data.map(item => item.timestamp);
    const temperature = data.map(item => item.temperature);
    const anomalyPoints = data.map(item =>
        item.anomaly_label === "Anomaly" ? item.temperature : null
    );

    if (anomalyChart) {
        anomalyChart.destroy();
    }

    anomalyChart = new Chart(document.getElementById("anomalyChart"), {
        type: "line",
        data: {
            labels,
            datasets: [
                {
                    label: "Temperature Trend",
                    data: temperature,
                    borderWidth: 2,
                    tension: 0
                },
                {
                    label: "Detected Anomaly",
                    data: anomalyPoints,
                    type: "scatter",
                    pointRadius: 6,
                    pointHoverRadius: 8,
                    showLine: false
                }
            ]
        },
        options: {
            responsive: true,
            animation: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? false : { duration: 250 },
            plugins: {
                legend: { position: "top" }
            },
            scales: {
                x: {
                    ticks: { maxTicksLimit: 8 }
                }
            }
        }
    });
}

function appendTextCell(row, value) {
    const cell = document.createElement("td");
    cell.textContent = value == null ? "—" : String(value);
    row.appendChild(cell);
}

let page = 0;
document.getElementById("older").addEventListener("click", () => renderTable(getLimitedData(), page + 1));
document.getElementById("newer").addEventListener("click", () => renderTable(getLimitedData(), page - 1));

function renderTable(data, requestedPage = 0) {
    const tableBody = document.getElementById("dataTable");
    tableBody.replaceChildren();

    const pages = Math.max(1, Math.ceil(data.length / 20));
    page = Math.max(0, Math.min(requestedPage, pages - 1));
    const end = data.length - page * 20;
    const latestData = data.slice(Math.max(0, end - 20), end).reverse();
    document.getElementById("newer").disabled = page === 0;
    document.getElementById("older").disabled = page + 1 === pages;
    document.querySelector(".table-wrapper").scrollTop = 0;
    document.getElementById("tableCount").textContent = "Page " + (page + 1) + "/" + pages + " · " + latestData.length + " of " + data.length + " readings · Newest first";

    latestData.forEach(item => {
        const row = document.createElement("tr");
        [
            item.timestamp,
            item.temperature,
            item.humidity,
            item.pm25,
            item.co2,
            item.noise,
            item.environment_condition
        ].forEach(value => appendTextCell(row, value));

        const badgeCell = document.createElement("td");
        const badge = document.createElement("span");
        const isAnomaly = item.anomaly_label === "Anomaly";
        badge.className = isAnomaly ? "badge-anomaly" : "badge-normal";
        badge.textContent = isAnomaly ? "Anomaly" : "Normal";
        badgeCell.appendChild(badge);
        row.appendChild(badgeCell);
        tableBody.appendChild(row);
    });
}

function generateInsight(summary) {
    const anomalyPercentage = summary.total_data > 0
        ? ((summary.total_anomaly / summary.total_data) * 100).toFixed(2)
        : "0.00";

    let conditionText = "";

    if (summary.average_pm25 > 75 || summary.average_co2 > 1000) {
        conditionText = "The environmental condition requires serious attention because the average air quality indicator is relatively high.";
    } else if (summary.average_pm25 > 35 || summary.average_co2 > 800) {
        conditionText = "The environmental condition is generally acceptable, but several indicators show moderate air quality levels.";
    } else {
        conditionText = "The environmental condition is generally good based on the average sensor readings.";
    }

    document.getElementById("insightText").textContent =
        `The system analyzed ${summary.total_data} environmental data records. ` +
        `A total of ${summary.total_anomaly} records were detected as anomalies, representing ${anomalyPercentage}% of the dataset. ` +
        `The average temperature is ${summary.average_temperature}°C, average humidity is ${summary.average_humidity}%, ` +
        `average PM2.5 is ${summary.average_pm25}, and average CO2 is ${summary.average_co2} ppm. ` +
        conditionText;
}

document.getElementById("filters").addEventListener("reset", () => queueMicrotask(updateDashboard));
const filters = ["start", "end", "dataLimit", "label", "condition"];
filters.forEach(id => document.getElementById(id).addEventListener("change", updateDashboard));

async function refreshDashboard() {
    const refresh = document.getElementById("refresh");
    refresh.disabled = true;
    setApiStatus("loading", "Connecting…");
    const [summary, series] = await Promise.all([fetchSummary(), fetchVisualizationData()]);
    refresh.disabled = false;
    if (summary && series) setApiStatus("connected", "API connected");
    else if (summary || series) setApiStatus("error", summary ? "Readings unavailable" : "Summary unavailable");
    else setApiStatus("error", "API unavailable");
}

document.getElementById("refresh").addEventListener("click", refreshDashboard);
refreshDashboard();

document.getElementById("export").addEventListener("click", () => {
    const blob = new Blob([readings.csv(getLimitedData())], { type: "text/csv;charset=utf-8" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "enviro-readings.csv";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
});
