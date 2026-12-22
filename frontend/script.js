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

        document.getElementById("sourceLabel").textContent = summary.source === "imported"
            ? "Imported sensor capture · UTC"
            : "Full dataset summary · Simulated readings";
        generateInsight(summary);
        return true;
    } catch (error) {
        document.getElementById("sourceLabel").textContent = "Source unavailable";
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

const sensor = document.getElementById("channel");
sensor.addEventListener("change", () => renderTrends(getLimitedData()));

function svgNode(tag, attributes) {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
    return node;
}

function drawTrend(rows, key) {
    const plot = document.getElementById("trendPlot");
    const range = readings.summarize(rows, key);
    document.getElementById("trendScale").textContent = smoothing.selectedOptions[0].text +
        " · Vertical range " + range.low.toFixed(2) + " – " + range.high.toFixed(2) +
        " · " + rows[0].timestamp + " → " + rows.at(-1).timestamp;
    plot.replaceChildren();
    plot.setAttribute("aria-label", sensor.selectedOptions[0].text + " over elapsed time");
    for (const y of [12, 80, 148]) {
        plot.append(svgNode("line", { x1: 10, x2: 710, y1: y, y2: y, stroke: "#cbd5e1" }));
    }
    for (const group of readings.plot(rows, key)) {
        if (group.length === 1) {
            plot.append(svgNode("circle", { cx: group[0].x, cy: group[0].y, r: 4, fill: "#0f766e" }));
            continue;
        }
        const points = group.map(point => point.x.toFixed(2) + "," + point.y.toFixed(2));
        plot.append(svgNode("polyline", { points: points.join(" "), stroke: "#0f766e",
            "stroke-width": 2.4, "stroke-linejoin": "round", fill: "none" }));
    }
}

const smoothing = document.getElementById("smoothing");
smoothing.addEventListener("change", () => renderTrends(getLimitedData()));

function renderTrends(rows) {
    document.getElementById("trends").hidden = !rows.length;
    document.querySelector('a[href="#trends"]').hidden = !rows.length;
    if (!rows.length) {
        document.getElementById("dailyBody").replaceChildren();
        document.getElementById("trendPlot").replaceChildren();
        return;
    }
    const key = sensor.value;
    const width = Number(smoothing.value);
    const points = width === 1 ? rows : readings.moving(rows, key, width);
    document.getElementById("trendPlot").toggleAttribute("hidden", !points.length);
    document.getElementById("trendEmpty").hidden = Boolean(points.length);
    document.getElementById("trendScale").hidden = !points.length;
    if (points.length) drawTrend(points, key);
    const stats = readings.summarize(rows, key);
    const summary = document.getElementById("trendStats");
    summary.replaceChildren();
    const numbers = [
        ["Minimum", stats.low], ["Median", readings.quantile(rows, key, .5)],
        ["P95", readings.quantile(rows, key, .95)], ["Maximum", stats.high]
    ];
    for (const [title, value] of numbers) {
        const pair = document.createElement("div");
        const dt = document.createElement("dt");
        const dd = document.createElement("dd");
        dt.textContent = title;
        dd.textContent = value.toFixed(2);
        pair.append(dt, dd);
        summary.append(pair);
    }
    const daily = document.getElementById("dailyBody");
    daily.replaceChildren();
    document.getElementById("dailyCaption").textContent = sensor.selectedOptions[0].text + " · Raw selection";
    for (const day of readings.daily(rows, key)) {
        const line = document.createElement("tr");
        [day.day, day.count, day.low.toFixed(2), day.mean.toFixed(2), day.high.toFixed(2), day.flags]
            .forEach(value => appendTextCell(line, value));
        daily.append(line);
    }
    const flagged = readings.episodes(rows);
    const recent = flagged.at(-1);
    document.getElementById("trendEpisodes").textContent = recent
        ? flagged.length + " flagged runs · Most recent " + recent.first + " to " + recent.last
        : "No flagged runs in the selection.";
    const breaks = readings.runs(rows).length - 1;
    const longest = readings.longest(rows, key);
    document.getElementById("trendQuality").textContent =
        breaks + " breaks in the selection · Longest constant run " + longest + " samples" +
        (breaks ? " · Filters can introduce gaps." : "");
    document.getElementById("trendDetail").textContent =
        sensor.selectedOptions[0].text + " · Mean " + stats.mean.toFixed(2) + " · First peak " + stats.peak;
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
    renderTrends(data);
    renderTable(data);
    const available = typeof Chart === "function";
    const notice = document.getElementById("chartNotice");
    notice.hidden = available || data.length === 0;
    notice.textContent = available ? "" : "Chart.js unavailable. Selection trends and the readings table still work.";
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

    document.getElementById("insightText").textContent =
        summary.total_anomaly + " of " + summary.total_data + " readings (" +
        anomalyPercentage + "%) were flagged by Isolation Forest. " +
        "The model considers six sensor features. A marker on the temperature chart " +
        "does not identify temperature as the cause. Use the label and condition filters " +
        "to compare model predictions with the threshold rules.";
}

document.getElementById("filters").addEventListener("reset", () => {
    sensor.selectedIndex = 0;
    smoothing.selectedIndex = 0;
    document.getElementById("dailyBreakdown").open = false;
    setTimeout(updateDashboard, 0);
});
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
