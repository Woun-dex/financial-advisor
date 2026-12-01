# Pricing and revenue intelligence

Intelligence version **1.0.0**. Code: `backend/intelligence/`. Results are deterministic: the same files and request give the same response.

## Linked files

Upload each file with `?dataset_type=` set to `sales` (default), `products`, `costs`, `customers`, `competitors` or `marketing`. Files join on the exact product ID and customer ID. Column names are auto-detected or set per file with `config.column_mapping`.

| File | Required columns | Optional |
|---|---|---|
| sales | revenue (see FINANCIAL_FORMULAS.md) | date, product, customer, quantity, costs |
| products | product | category, list_price |
| costs | product + unit_cost, or amount (operating expense) | effective_date, expense_category |
| customers | customer, segment | acquisition_date (not used yet) |
| competitors | product, price | competitor, observed_date (not used yet) |

- A sale without its own COGS takes the unit cost in force on its date. Sales COGS wins over the costs file.
- Unmatched records and sales without an applicable cost produce warnings.
- Operating expenses are totalled by category, without date filtering, and are not allocated to products or customers.
- Competitor price is the median of all observations, whatever their date. All linked files are assumed to use the sales currency.
- `marketing` files can be uploaded but no analysis uses them.

## Endpoints

All are `POST /api/v1/intelligence/...` with a body naming the datasets:

```json
{"sales_dataset_id": 1, "sales": {"currency": "USD"}, "costs": {"dataset_id": 2}}
```

| Path | Extra fields | Returns |
|---|---|---|
| `pricing` | | price distribution, price changes, elasticity |
| `pricing/simulate` | `product`, `price_change_pct`, `assumed_elasticity`, `constraints` | scenario |
| `pricing/optimize` | `product`, `assumed_elasticity`, `constraints` | recommended price |
| `revenue` | `forecast_months`, `constraints` | customers, segments, trend, forecast, opportunities |

## Pricing

- **Realised price** is net revenue / units. Returns and rows without quantity are ignored.
- **Price changes** compare consecutive observed months where average price moved at least 1%. They are before/after observations.
- **Elasticity** is the slope of ln(monthly units) on ln(monthly average price), by least squares. It needs 6 complete months, 3 distinct prices and a 5% price range. It is `estimated` only if the 95% interval is below zero. Confidence is at most `medium` (12+ months and R² of 0.5 or more).
- **Correlation, not causation:** seasonality, promotions, mix and competitors are not controlled for. Average price can also move because mix or discounts changed. Run a price test before relying on an estimate.
- **Simulation:** units × (new price / current price) ^ elasticity, from the last 3 complete months. Without an established or user-assumed elasticity, no volume forecast is given.
- **Optimisation:** searches 0.25% price steps for the highest monthly profit (net revenue less COGS and variable cost), for one product at a time.

| Constraint | Default |
|---|---|
| `max_increase_pct`, `max_decrease_pct` | 10 |
| `max_extrapolation_pct` beyond observed prices | 10 |
| `min_price`, `max_price`, `min_margin_pct`, `max_volume_loss_pct`, `max_competitor_premium_pct` | off |

A constraint that cannot be checked (unknown cost or competitor price) counts as violated.

## Revenue

- **Value tiers:** A = top 80% of revenue, B = next 15%, C = rest. **Lapsed:** no purchase for over 90 days before the latest sale.
- **Incomplete month:** the last month is excluded from trend, forecast and pricing unless the data reaches its final day.
- **Seasonality:** descriptive monthly index, needs 24 consecutive months.
- **Forecast:** compares naive, 3-month average, linear trend and seasonal naive (when enough history) by rolling-origin backtest; lowest mean absolute error wins. Needs 6 complete months without gaps. The range uses the 80th percentile of backtest errors and is not a calibrated confidence interval.

## Opportunities

| Type | Mid-case assumption |
|---|---|
| `price_change` | optimiser result at central elasticity |
| `discount_reduction` | 25% of discount above the product median is recovered |
| `loss_making_product` | half of the observed loss is removed |
| `customer_win_back` | 10% of the customer's last active year returns |

Rates are planning assumptions, not measurements. Impacts are annual and may overlap, so do not add them up. Score = mid impact (revenue scaled by gross margin) × confidence weight (low 0.3, medium 0.6) / effort (low 1, medium 2, high 3).
