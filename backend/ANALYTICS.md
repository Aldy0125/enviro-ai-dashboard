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
