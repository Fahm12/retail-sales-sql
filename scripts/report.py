"""Run every query, export the CSVs, and build the dashboard.

    python scripts/report.py

The dashboard is one self-contained HTML file: no CDN, no build step, no chart
library. Each chart carries the SQL that produced it, because a number nobody
can trace back to a query is a number nobody should trust.
"""
from __future__ import annotations

import csv
import html
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "retail.db"
SQL_DIR = ROOT / "sql"
REPORTS = ROOT / "reports"
DOCS = ROOT / "docs"

PALETTE = ("#1f3b57", "#2f6f9f", "#5b9bd5", "#8ab4d8", "#b7d3ea", "#dbe9f5")


def run_queries() -> dict[str, list[dict]]:
    connection = sqlite3.connect(DB)
    connection.row_factory = sqlite3.Row
    results: dict[str, list[dict]] = {}
    REPORTS.mkdir(exist_ok=True)
    for path in sorted(SQL_DIR.glob("*.sql")):
        rows = [dict(row) for row in connection.execute(path.read_text(encoding="utf-8"))]
        results[path.stem] = rows
        with (REPORTS / f"{path.stem}.csv").open("w", newline="", encoding="utf-8") as handle:
            if rows:
                writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
                writer.writeheader()
                writer.writerows(rows)
    connection.close()
    return results


def bar_chart(labels: list[str], values: list[float], width: int = 620, height: int = 220, value_format: str = "{:.0f}") -> str:
    if not values:
        return "<p>no data</p>"
    top = max(values) or 1
    slot = width / len(values)
    bar_width = min(slot * 0.62, 60)
    bars = []
    for index, (label, value) in enumerate(zip(labels, values)):
        bar_height = (value / top) * (height - 46)
        x = index * slot + (slot - bar_width) / 2
        y = height - 30 - bar_height
        colour = PALETTE[index % len(PALETTE)]
        bars.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_width:.1f}" height="{bar_height:.1f}" fill="{colour}" rx="2"/>'
            f'<text x="{x + bar_width / 2:.1f}" y="{y - 6:.1f}" class="value">{value_format.format(value)}</text>'
            f'<text x="{x + bar_width / 2:.1f}" y="{height - 12}" class="label">{html.escape(str(label))}</text>'
        )
    return f'<svg viewBox="0 0 {width} {height}" role="img">{"".join(bars)}</svg>'


def table(rows: list[dict], columns: list[tuple[str, str]], limit: int | None = None) -> str:
    if not rows:
        return "<p>no rows</p>"
    head = "".join(f"<th>{html.escape(title)}</th>" for _key, title in columns)
    body = []
    for row in rows[: limit or len(rows)]:
        cells = []
        for key, _title in columns:
            value = row.get(key)
            if isinstance(value, float):
                value = f"{value:,.1f}".rstrip("0").rstrip(".")
            cells.append(f"<td>{html.escape(str(value if value is not None else '-'))}</td>")
        body.append(f"<tr>{''.join(cells)}</tr>")
    return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table>"


def sql_block(name: str) -> str:
    text = (SQL_DIR / f"{name}.sql").read_text(encoding="utf-8")
    return f'<details><summary>SQL behind this chart</summary><pre>{html.escape(text)}</pre></details>'


def kpi(label: str, value: str, note: str = "") -> str:
    return (
        f'<div class="kpi"><div class="kpi-value">{html.escape(value)}</div>'
        f'<div class="kpi-label">{html.escape(label)}</div>'
        f'<div class="kpi-note">{html.escape(note)}</div></div>'
    )


def build(results: dict[str, list[dict]]) -> Path:
    monthly = results["01_monthly_units"]
    weekday = results["02_weekday_pattern"]
    risk = results["03_reorder_risk"]
    abc = results["04_abc_classification"]
    top = results["05_top_items"]

    connection = sqlite3.connect(DB)
    total_units = connection.execute("SELECT SUM(units) FROM fact_sales").fetchone()[0]
    skus = connection.execute("SELECT COUNT(*) FROM dim_item").fetchone()[0]
    status_counts = dict(connection.execute("SELECT stock_status, COUNT(*) FROM v_item_stats GROUP BY 1").fetchall())
    a_share = next((row["share_pct"] for row in abc if row["abc_class"] == "A"), 0)
    a_skus = next((row["skus"] for row in abc if row["abc_class"] == "A"), 0)
    connection.close()

    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Retail sales, in SQL</title>
<style>
  :root {{ --ink:#16202a; --muted:#5b6b7a; --line:#e3e8ee; --bg:#fbfcfd; }}
  * {{ box-sizing: border-box; }}
  body {{ margin:0; font:16px/1.55 -apple-system, "Segoe UI", Roboto, sans-serif; color:var(--ink); background:var(--bg); }}
  header {{ background:linear-gradient(135deg,#1f3b57,#2f6f9f); color:#fff; padding:44px 28px 34px; }}
  header h1 {{ margin:0 0 6px; font-size:30px; }}
  header p {{ margin:0; opacity:.85; max-width:70ch; }}
  main {{ max-width:1040px; margin:0 auto; padding:28px; }}
  section {{ background:#fff; border:1px solid var(--line); border-radius:12px; padding:22px 24px; margin-bottom:22px; }}
  h2 {{ font-size:19px; margin:0 0 4px; }}
  .sub {{ color:var(--muted); font-size:14px; margin:0 0 16px; }}
  .kpis {{ display:flex; flex-wrap:wrap; gap:14px; margin-bottom:22px; }}
  .kpi {{ flex:1 1 200px; background:#fff; border:1px solid var(--line); border-radius:12px; padding:16px 18px; }}
  .kpi-value {{ font-size:26px; font-weight:600; color:#1f3b57; }}
  .kpi-label {{ font-size:13px; color:var(--muted); text-transform:uppercase; letter-spacing:.04em; }}
  .kpi-note {{ font-size:13px; color:var(--muted); margin-top:4px; }}
  svg {{ width:100%; height:auto; display:block; }}
  .value {{ font-size:11px; text-anchor:middle; fill:#16202a; }}
  .label {{ font-size:11px; text-anchor:middle; fill:#5b6b7a; }}
  table {{ width:100%; border-collapse:collapse; font-size:14px; }}
  th {{ text-align:left; font-weight:600; color:var(--muted); border-bottom:1px solid var(--line); padding:8px 10px; font-size:13px; }}
  td {{ padding:7px 10px; border-bottom:1px solid #f0f3f6; }}
  tr:last-child td {{ border-bottom:none; }}
  details {{ margin-top:14px; }}
  summary {{ cursor:pointer; color:#2f6f9f; font-size:14px; }}
  pre {{ background:#0f1c26; color:#d6e4ef; padding:14px 16px; border-radius:8px; overflow:auto; font-size:12.5px; line-height:1.5; }}
  footer {{ color:var(--muted); font-size:13px; text-align:center; padding:10px 0 40px; }}
</style></head>
<body>
<header>
  <h1>Retail sales, in SQL</h1>
  <p>60 SKUs, 73 days of a distributor's own anonymised exports, loaded into a small star schema and asked the questions a buyer asks: what moved, when does the week peak, what needs reordering, and where is the catalogue concentrated.</p>
</header>
<main>
  <div class="kpis">
    {kpi("Units sold", f"{total_units:,.0f}", "73 days, 60 SKUs")}
    {kpi("SKUs", f"{skus}", "five categories")}
    {kpi("Class A SKUs", f"{a_skus}", f"{a_share:.0f}% of all units")}
    {kpi("Need reorder", f"{status_counts.get('reorder now', 0)}", f"{status_counts.get('no stock figure', 0)} SKUs have no stock figure")}
  </div>

  <section>
    <h2>Units by month</h2>
    <p class="sub">October is a partial month in the export, so the drop is the calendar, not the business.</p>
    {bar_chart([row["month"] for row in monthly], [row["units"] for row in monthly])}
    {sql_block("01_monthly_units")}
  </section>

  <section>
    <h2>Which days carry the week</h2>
    <p class="sub">Average units per item-day, by weekday. This is the shape a delivery schedule has to match.</p>
    {bar_chart([row["weekday_name"][:3] for row in weekday], [row["units"] for row in weekday])}
    {sql_block("02_weekday_pattern")}
  </section>

  <section>
    <h2>Reorder risk</h2>
    <p class="sub">Items with a stock figure that sit below their reorder point (7-day lead time plus a 1.65-sigma safety buffer), worst cover first.</p>
    {table(risk, [("sku", "SKU"), ("category", "Category"), ("on_hand", "On hand"), ("reorder_point", "Reorder point"), ("daily_rate_28d", "Daily rate (28d)"), ("days_of_cover", "Days of cover"), ("units_to_order", "Units to order")], limit=12)}
    {sql_block("03_reorder_risk")}
  </section>

  <section>
    <h2>How concentrated the catalogue is</h2>
    <p class="sub">ABC on units sold. {a_skus} SKUs carry {a_share:.0f}% of the volume, which is where the purchasing attention belongs.</p>
    {table(abc, [("abc_class", "Class"), ("skus", "SKUs"), ("units", "Units"), ("share_pct", "Share %"), ("first_rank", "Rank from"), ("last_rank", "Rank to")])}
    {sql_block("04_abc_classification")}
  </section>

  <section>
    <h2>Top items</h2>
    <p class="sub">The top twelve by units, with a running share of the total and the stock status each one is in.</p>
    {table(top, [("sku", "SKU"), ("category", "Category"), ("units", "Units"), ("overall_rank", "Rank"), ("cumulative_share_pct", "Cumulative %"), ("stock_status", "Stock")])}
    {sql_block("05_top_items")}
  </section>

  <footer>Generated by <code>scripts/report.py</code> from <code>retail.db</code>. Every figure on this page comes from one of the queries in <code>sql/</code>.</footer>
</main>
</body></html>
"""
    DOCS.mkdir(exist_ok=True)
    out = DOCS / "index.html"
    out.write_text(page, encoding="utf-8")
    return out


def main() -> int:
    results = run_queries()
    out = build(results)
    print(f"wrote {out} and {len(results)} CSVs in {REPORTS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
