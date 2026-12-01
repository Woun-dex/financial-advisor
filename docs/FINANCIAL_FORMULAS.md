# Financial formulas

Calculation version: **1.1.0**. Bump `CALCULATION_VERSION` in `backend/finance/models.py` whenever a formula or data rule changes.

## Metrics

| Metric | Unit | Formula |
|---|---|---|
| `gross_revenue` | money | sum(gross_revenue); gross_revenue = quantity × unit_price when not supplied |
| `total_discounts` | money | sum(discount) |
| `net_revenue` | money | sum(net_revenue); net_revenue = gross_revenue - discount when not supplied |
| `units_sold` | units | sum(quantity) |
| `cogs` | money | sum(cogs); cogs = quantity × unit_cost when not supplied |
| `gross_profit` | money | sum(net_revenue - cogs) over rows with known cogs |
| `gross_margin_pct` | percent | 100 × sum(net_revenue - cogs) / sum(net_revenue) over rows with known cogs |
| `variable_costs` | money | sum(variable_cost), excluding cogs |
| `contribution_margin` | money | sum(net_revenue - cogs - variable_cost) over rows with both costs known |
| `contribution_margin_pct` | percent | 100 × contribution_margin / sum(net_revenue) over rows with both costs known |
| `discount_rate_pct` | percent | 100 × sum(discount) / sum(gross_revenue) over rows with both known |
| `net_revenue_growth_pct` | percent | 100 × (net_revenue - previous net_revenue) / previous net_revenue |
| `net_revenue_yoy_growth_pct` | percent | 100 × (net_revenue - same period last year) / same period last year |
| `revenue_share_pct` | percent | 100 × product net_revenue / total net_revenue |
| `discounted_line_share_pct` | percent | 100 × rows with non-zero discount / rows with known discount |
| `pre_discount_gross_margin_pct` | percent | 100 × sum(gross_revenue - cogs) / sum(gross_revenue) over rows with gross_revenue, discount and cogs |
| `post_discount_gross_margin_pct` | percent | 100 × sum(net_revenue - cogs) / sum(net_revenue) over the same rows |
| `discount_margin_erosion_points` | points | pre_discount_gross_margin_pct - post_discount_gross_margin_pct |

COGS is treated as a variable cost. `variable_cost` must hold only the variable costs that are **not** already in COGS.

## Precision and currency

- Amounts are read as text and calculated with `Decimal`. Excel numbers are read at 15 significant digits.
- Rounding (half up) happens only on final values: money to the currency's minor units (USD 2, JPY 0, KWD 3), percentages and points to 4 places.
- Values are returned as strings so clients do not convert them to floats by accident.
- One report has one currency, taken from the request or a currency column. Mixed currencies are rejected; there is no FX conversion.
- Numbers use `.` as the decimal mark, with optional `,` thousands separators. Currency symbols and `1.234,56` style are rejected.
- Dates are ISO 8601 unless `date_format` is given. Periods are calendar months, quarters and years.

## Input fields

Columns are auto-detected by exact name (ignoring case and punctuation), or set with `column_mapping`.

| Field | Detected names |
|---|---|
| `customer` | customer, customerid, customername, clientid |
| `date` | date, transactiondate, orderdate, salesdate, invoicedate, postingdate |
| `product` | product, productname, productid, sku, item |
| `quantity` | quantity, qty, units, unitssold |
| `unit_price` | unitprice, listprice |
| `gross_revenue` | grossrevenue, grosssales |
| `discount` | discount, discountamount, discounts |
| `net_revenue` | netrevenue, netsales, revenue, sales |
| `cogs` | cogs, costofgoodssold, costofgoods |
| `unit_cost` | unitcost, unitcogs |
| `variable_cost` | variablecost, variablecosts |
| `currency` | currency, currencycode |

A revenue source is required: `net_revenue`, `gross_revenue`, or `quantity` with `unit_price`.
A column named `revenue` or `sales` is read as **net** revenue. A column named `amount` is not auto-detected.

## Metric status

| Status | Meaning |
|---|---|
| `ok` | All rows in scope had the required inputs |
| `assumed` | Depends on a missing discount being treated as zero |
| `partial` | Some rows lacked inputs or were excluded |
| `unavailable` | Cannot be calculated; `value` is null, never zero |

`partial` takes precedence over `assumed`. If any row is excluded, every calculated metric is `partial`, because the excluded row could belong to any period or product.

## Row rules and warnings

| Code | Effect |
|---|---|
| `INVALID_REVENUE_INPUT`, `MISSING_REVENUE` | Row excluded |
| `GROSS_REVENUE_MISMATCH`, `REVENUE_MISMATCH` | Row excluded (tolerance: one minor unit) |
| `INVALID_DISCOUNT` | Row excluded |
| `MISSING_CURRENCY` | Row excluded |
| `INVALID_NUMBER` | Value treated as unknown |
| `COGS_MISMATCH`, `NEGATIVE_COST` | Cost treated as unknown |
| `MISSING_COGS`, `MISSING_VARIABLE_COST`, `MISSING_QUANTITY` | Row left out of the metrics needing it |
| `INVALID_DATE` | Row left out of period metrics |
| `MISSING_PRODUCT` | Row grouped as unassigned |
| `DISCOUNT_ASSUMED_ZERO` | Net equals gross; row left out of discount analysis |
| `NEGATIVE_REVENUE` | Included as a return or credit |
| `POSSIBLE_DUPLICATE` | Included, flagged |
| `MISSING_COLUMN` | Related analysis unavailable |
| `EXTRA_SHEETS_IGNORED` | Only the first Excel sheet is used |

Each warning reports the affected row count and up to 20 source row numbers (the header is row 1).

## Provenance

Each metric carries `formula_id`, `rows_used` and `rows_total`. Each report records the dataset ID, source file name and SHA-256, calculation version, configuration hash, column mapping, rounding rule, row counts and formula texts. Stored reports are not modified; identical inputs return the stored report. Deleting a dataset deletes its reports.

Provenance is traced to the file, columns and row counts. It does not list every contributing row for each metric.

## Using the engine

```bash
cd backend
python -m finance tests/golden/sales.csv --currency USD
python -m finance data.csv --currency EUR --map net_revenue=amount --date-format %d/%m/%Y --format json
```

| Endpoint | Purpose |
|---|---|
| `POST /api/v1/analytics/datasets/{dataset_id}/reports` | Calculate. Body: `{"currency": "USD", "column_mapping": {}, "date_format": null}` |
| `GET /api/v1/analytics/datasets/{dataset_id}/reports` | List stored reports |
| `GET /api/v1/analytics/reports/{report_id}?format=json\|markdown` | Fetch a report |
