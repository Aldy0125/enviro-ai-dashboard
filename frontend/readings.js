// Pure transformations shared by the dashboard and the Node test suite.
function selectReadings(rows, { limit, label, condition }) {
    const matches = rows.filter(row =>
        (!label || row.anomaly_label === label) &&
        (!condition || row.environment_condition === condition)
    );
    return limit === "all" ? matches : matches.slice(-Number(limit));
}

const readings = { selectReadings };
if (typeof module !== "undefined") module.exports = readings;
