# Sensor analytics

Start the Flask API and visit /api/analytics for the channel list, units, supported views and options. Requests use the same start, end, label, condition and limit filters as the dashboard. The limit selects the latest matching rows after other filters. Duplicate or unrelated parameters return HTTP 400.

    curl "http://127.0.0.1:5000/api/analytics/profile/temperature?limit=144"
    curl "http://127.0.0.1:5000/api/analytics/rolling/pm25?width=6"
    curl "http://127.0.0.1:5000/api/analytics/episodes?start=2026-01-01"

## Per-channel routes

Append a view and channel to /api/analytics, for example /api/analytics/daily/co2.

| View | Meaning |
|---|---|
| profile | Min and max with timestamps, mean, percentiles, spread, slope and first-to-last change |
| hourly, daily | Calendar buckets with low, mean, high and sample count |
| diurnal | Median grouped by hour of day across dates |
| jumps | Five largest absolute changes between consecutive ten-minute samples |
| rolling | Trailing mean over width samples, default 6, range 2–144 |
| comparison | Recent and preceding windows of width samples each, default 6 |
| flatlines | Runs of identical readings at ten-minute spacing, minimum defaults to 6 |
| histogram | Equal-width bins, default 10, allowed 2–40, final bin includes the upper edge |
| exceedance | Number and percentage strictly above the required numeric threshold |
| contrast | Difference between model-flagged and unflagged channel means |
| outliers | Absolute modified Z-score above 3.5, omitted when median absolute deviation is zero |

## Selection-wide routes

Use /api/analytics/density or /api/analytics/gaps to check continuity. Density counts selected records against a ten-minute grid between the first and last timestamps. A partial day can have full density. Off-grid spans give null density. Filters can remove samples, so a visible gap does not establish network loss.

The episodes view joins flagged samples only when they are ten minutes apart. Span is the elapsed time between endpoints. A single flag has zero elapsed span. Agreement reports counts by rule-based condition and model label. Neither label establishes ground truth.

Correlations uses Pearson correlation on at least three observations. Constant channels give null. Strongest lists channel pairs by absolute correlation without self-pairs. Shared daily cycles may drive correlations. A slope is a linear fit per elapsed hour. Percent change divides by the absolute first reading and is null at a zero baseline. For Celsius readings, use the absolute delta for physical interpretation.

## Offline reports

    python -m scripts.sensor_report --start 2026-01-01 --end 2026-01-02 --channels pm25 co2
    python -m scripts.sensor_report --format json --input imports/example/anomaly_result.csv
    python -m scripts.sensor_report --format quality --min-density 95

Output formats are markdown, daily CSV, quality CSV and JSON. Use --output with a new file in an existing private directory. The optional density gate returns 1 after writing the report when density is undefined or below the target. Invalid requests return 2. The quality CSV highlights gaps and repeated values for investigation.
