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

const readings = { selectReadings };
if (typeof module !== "undefined") module.exports = readings;
