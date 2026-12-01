"""Single registry of metric formulas, embedded in every report."""

MONEY, PERCENT, UNITS = "money", "percent", "units"

FORMULAS = {
    "gross_revenue": (MONEY, "sum(gross_revenue); gross_revenue = quantity * unit_price when not supplied"),
    "total_discounts": (MONEY, "sum(discount)"),
    "net_revenue": (MONEY, "sum(net_revenue); net_revenue = gross_revenue - discount when not supplied"),
    "units_sold": (UNITS, "sum(quantity)"),
    "cogs": (MONEY, "sum(cogs); cogs = quantity * unit_cost when not supplied"),
    "gross_profit": (MONEY, "sum(net_revenue - cogs) over rows with known cogs"),
    "gross_margin_pct": (PERCENT, "100 * sum(net_revenue - cogs) / sum(net_revenue) over rows with known cogs"),
    "variable_costs": (MONEY, "sum(variable_cost), excluding cogs"),
    "contribution_margin": (MONEY, "sum(net_revenue - cogs - variable_cost) over rows with both costs known"),
    "contribution_margin_pct": (PERCENT, "100 * contribution_margin / sum(net_revenue) over rows with both costs known"),
    "discount_rate_pct": (PERCENT, "100 * sum(discount) / sum(gross_revenue) over rows with both known"),
    "net_revenue_growth_pct": (PERCENT, "100 * (net_revenue - previous net_revenue) / previous net_revenue"),
    "net_revenue_yoy_growth_pct": (PERCENT, "100 * (net_revenue - same period last year) / same period last year"),
    "revenue_share_pct": (PERCENT, "100 * product net_revenue / total net_revenue"),
    "discounted_line_share_pct": (PERCENT, "100 * rows with non-zero discount / rows with known discount"),
    "pre_discount_gross_margin_pct": (PERCENT, "100 * sum(gross_revenue - cogs) / sum(gross_revenue) over rows with gross_revenue, discount and cogs"),
    "post_discount_gross_margin_pct": (PERCENT, "100 * sum(net_revenue - cogs) / sum(net_revenue) over the same rows"),
    "discount_margin_erosion_points": ("points", "pre_discount_gross_margin_pct - post_discount_gross_margin_pct"),
}
