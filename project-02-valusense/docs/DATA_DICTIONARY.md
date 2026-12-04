# ValuSense AI — Data Dictionary & API Reference

> **Synthetic Data Notice:** All generated datasets (`data/sample/sample_illiquid_bonds.json`) are synthetic fixed-income observations.

## Input Schema (`BondObservation`)

| Field | Type | Unit / Range | Notes |
| :--- | :--- | :--- | :--- |
| `instrument_id`, `issuer_id`, `sector` | `string` | 1–64 chars | Identifiers & sector |
| `observation_date`, `maturity_date` | `date` | `maturity > observation` | Chronological split boundary |
| `coupon_rate_pct`, `benchmark_yield_pct` | `float` | `%` (`[0,30]`, `[-2,25]`) | Rate features |
| `credit_rating` | `enum` | `AAA`..`CCC` | Mapped to ordinal `1..7` |
| `credit_spread_bps`, `bid_ask_spread_bps` | `float \| null` | `bps` (`[0,5000]`) | Optional; imputed from train median |
| `days_since_last_trade`, `quote_age_days` | `int` | Days (`>= 0`) | `quote_age_days > 14` triggers stale flag |
| `trade_count_30d` | `int` | Count (`>= 0`) | `0` triggers review recommendation |
| `observed_price` | `float \| null` | `% of Par` (`(0, 500]`) | Target fair value |

## REST API (`src/api/app.py`)

- `GET /health` — Service & model/data version status
- `POST /value` — Prices a `BondObservation` payload with `80%/90%/95%` intervals, comparables, feature attributions, and OOD/stale flags
- `GET /metrics` — Returns latest `reports/metrics.json`
