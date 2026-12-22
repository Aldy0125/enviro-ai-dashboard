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

function csv(rows) {
    const columns = ["timestamp", "temperature", "humidity", "pm25", "co2", "light", "noise",
        "status", "air_quality", "environment_condition", "anomaly_label"];
    function quote(value) {
        let text = String(value ?? "");
        if (typeof value === "string" && /^\s*[=+@-]|^[\t\r\n]/.test(text)) text = "'" + text;
        return '"' + text.replaceAll('"', '""') + '"';
    }
    return [columns.join(","), ...rows.map(row => columns.map(key => quote(row[key])).join(","))].join("\r\n");
}

function summarize(rows, key) {
    if (!rows.length) return null;
    let low = rows[0], high = rows[0], total = 0;
    for (const row of rows) {
        if (!Number.isFinite(row[key])) throw new TypeError("Expected a finite sensor value");
        if (row[key] < low[key]) low = row;
        if (row[key] > high[key]) high = row;
        total += row[key];
    }
    return { low: low[key], high: high[key], peak: high.timestamp, mean: total / rows.length };
}

function quantile(rows, key, probability) {
    if (!(probability >= 0 && probability <= 1)) throw new RangeError("Invalid probability");
    if (!rows.length) return null;
    const array = rows.map(row => row[key]).sort((a, b) => a - b);
    const offset = (array.length - 1) * probability;
    const left = Math.floor(offset);
    return array[left] + (array[Math.ceil(offset)] - array[left]) * (offset - left);
}

function runs(rows) {
    const groups = [];
    let previous;
    for (const row of rows) {
        const stamp = Date.parse(row.timestamp.replace(" ", "T") + "Z");
        if (!Number.isFinite(stamp)) throw new TypeError("Invalid timestamp");
        if (stamp - previous !== 600000) groups.push([]);
        groups.at(-1).push(row);
        previous = stamp;
    }
    return groups;
}

function moving(rows, key, width) {
    if (!Number.isInteger(width) || width < 1) throw new RangeError("Invalid width");
    const output = [];
    for (const group of runs(rows)) {
        let total = 0;
        group.forEach((row, i) => {
            total += row[key];
            if (i >= width) total -= group[i - width][key];
            if (i >= width - 1) output.push({ timestamp: row.timestamp, [key]: total / width });
        });
    }
    return output;
}

function daily(rows, key) {
    const groups = new Map();
    for (const row of rows) {
        const day = row.timestamp.slice(0, 10);
        if (!groups.has(day)) groups.set(day, []);
        groups.get(day).push(row);
    }
    return Array.from(groups, ([day, group]) => ({
        day, count: group.length, ...summarize(group, key),
        flags: group.filter(row => row.anomaly_label === "Anomaly").length
    }));
}

function plot(rows, key) {
    if (!rows.length) return [];
    const stats = summarize(rows, key);
    const time = r => Date.parse(r.timestamp.replace(" ", "T") + "Z");
    const first = time(rows[0]), duration = time(rows.at(-1)) - first;
    const span = stats.high - stats.low;
    return runs(rows).map(group => group.map(row => ({
        x: duration ? 10 + 700 * (time(row) - first) / duration : 360,
        y: span ? 148 - 136 * (row[key] - stats.low) / span : 80,
        row
    })));
}

function longest(rows, key) {
    let best = 0;
    for (const group of runs(rows)) {
        let length = 0;
        group.forEach((row, i) => {
            length = i && row[key] === group[i - 1][key] ? length + 1 : 1;
            best = Math.max(best, length);
        });
    }
    return best;
}

function episodes(rows) {
    return runs(rows.filter(row => row.anomaly_label === "Anomaly")).map(group => ({
        first: group[0].timestamp, last: group.at(-1).timestamp, count: group.length
    }));
}

const readings = { episodes, longest, plot, daily, moving, runs, quantile, summarize, selectReadings, metrics, csv };
if (typeof module !== "undefined") module.exports = readings;
