const test = require("node:test");
const assert = require("node:assert/strict");
const readings = require("../frontend/readings.js");

const rows = [
    { timestamp: "2026-01-01 23:50:00", temperature: 28, anomaly_label: "Normal", environment_condition: "Warning" },
    { timestamp: "2026-01-02 00:00:00", temperature: 34, anomaly_label: "Anomaly", environment_condition: "Unsafe" },
    { timestamp: "2026-01-02 00:10:00", temperature: 30, anomaly_label: "Normal", environment_condition: "Normal" }
];

test("filter before selecting the last sample", () => {
    assert.deepEqual(readings.selectReadings(rows, { limit: 1, label: "Anomaly" }), [rows[1]]);
    assert.deepEqual(readings.selectReadings(rows, { limit: "all", condition: "Unsafe", label: "Normal" }), []);
});

test("date boundaries include both midnight and the final sample", () => {
    const date = "2026-01-02";
    assert.deepEqual(readings.selectReadings(rows, { start: date, end: date, limit: "all" }), rows.slice(1));
});

test("no samples is distinct from zero anomalies", () => {
    assert.deepEqual(readings.metrics([]), { count: 0, percent: null, peak: null });
    assert.equal(readings.metrics([{ pm25: 0, anomaly_label: "Normal" }]).percent, "0.0");
    assert.equal(readings.metrics(rows).percent, "33.3");
});

test("CSV quotes cells, preserves negative numbers and neutralizes formulas", () => {
    const text = readings.csv([{ temperature: -2, status: 'a,"b"', anomaly_label: " =1+1" }]);
    assert.ok(text.includes('"-2"'));
    assert.ok(text.includes('"a,""b"""'));
    assert.ok(text.includes("\"' =1+1\""));
    assert.equal(text.split("\r\n").length, 2);
});

test("summary retains peak time and handles empty selections", () => {
    assert.equal(readings.summarize(rows, "temperature").peak, rows[1].timestamp);
    assert.equal(readings.summarize([], "temperature"), null);
    assert.throws(() => readings.summarize(rows, "missing"), TypeError);
});

test("median and upper percentile interpolation leave source order intact", () => {
    assert.equal(readings.quantile(rows, "temperature", .5), 30);
    assert.equal(readings.quantile(rows, "temperature", .95), 33.6);
    assert.equal(rows[1].temperature, 34);
});

test("continuity spans midnight but splits across missing samples", () => {
    assert.equal(readings.runs(rows).length, 1);
    assert.equal(readings.runs([rows[0], rows[2]]).length, 2);
    assert.deepEqual(readings.runs([]), []);
});

test("trailing averages restart after a gap", () => {
    assert.deepEqual(readings.moving(rows, "temperature", 2).map(r => r.temperature), [31, 32]);
    assert.deepEqual(readings.moving([rows[0],rows[2]], "temperature", 2), []);
});

test("day buckets retain flag counts and actual sample sizes", () => {
    const days = readings.daily(rows, "temperature");
    assert.equal(days[1].count, 2);
    assert.equal(days[1].mean, 32);
    assert.equal(days[1].flags, 1);
});

test("plot uses stable midpoints for constant and singleton selections", () => {
    const single = readings.plot(rows.slice(1, 2), "temperature")[0][0];
    assert.deepEqual([single.x, single.y], [360, 80]);
    assert.equal(readings.plot(rows, "temperature")[0][1].x, 360);
});

test("constant readings separated by a gap do not form a single run", () => {
    const same = rows.map(r => ({ ...r, temperature: 0 }));
    assert.equal(readings.longest(same, "temperature"), 3);
    assert.equal(readings.longest([same[0],same[2]], "temperature"), 1);
});

test("flagged runs use the selected chronology", () => {
    assert.equal(readings.episodes(rows)[0].first, rows[1].timestamp);
    assert.deepEqual(readings.episodes(rows.slice(2)), []);
});
