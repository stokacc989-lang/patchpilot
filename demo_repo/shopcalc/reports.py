"""Plain-text sales reporting helpers."""


def format_money(amount: float, currency: str = "USD") -> str:
    """Format an amount like ``USD 1,234.50``."""
    return f"{currency} {amount:,.2f}"


def sales_summary(rows: list[tuple[str, int, float]]) -> str:
    """Build a small text summary from (sku, units, revenue) rows."""
    if not rows:
        return "No sales."
    lines = ["SKU        Units   Revenue"]
    total_units = 0
    total_revenue = 0.0
    for sku, units, revenue in sorted(rows):
        lines.append(f"{sku:<10} {units:>5}   {format_money(revenue)}")
        total_units += units
        total_revenue += revenue
    lines.append(f"TOTAL      {total_units:>5}   {format_money(total_revenue)}")
    return "\n".join(lines)
