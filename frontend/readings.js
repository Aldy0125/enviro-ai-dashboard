// Pure transformations shared by the dashboard and the Node test suite.
function selectReadings(rows, { limit, label, condition, start, end }) {
    const matches = rows.filter(row =>
        (!start || row.timestamp.slice(0, 10) >= start) &&
        (!end || row.timestamp.slice(0, 10) <= end) &&
        (!label || row.anomaly_label === label) &&
        (!condition || row.environment_condition === condition)
    );
    return limit === "all" ? matches : matches.slice(-Number(limit));
}

function metrics(rows) {
    const count = rows.filter(row => row.anomaly_label === "Anomaly").length;
    return {
        count,
        percent: rows.length ? (100 * count / rows.length).toFixed(1) : null,
        peak: rows.reduce((peak, row) => peak === null ? row.pm25 : Math.max(peak, row.pm25), null)
    };
}

const readings = { selectReadings, metrics };
if (typeof module !== "undefined") module.exports = readings;
