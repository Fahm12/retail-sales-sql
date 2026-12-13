"""Build the SQLite warehouse: two dimensions, two fact tables, three views.

    python scripts/build_db.py

The point of a star schema here is not ceremony. The questions the business
asks ("what do I reorder", "which items carry the month", "when does the week
peak") all start from the same two facts and the same two dimensions, and
putting them in one place means the dashboard, the exports and the ad-hoc
queries cannot drift apart.

Grain:
    fact_sales      one row per SKU per day (a day with no sale is a real zero,
                    which is why the fact table is built from a date spine)
    fact_purchases  one row per SKU per day received
"""
from __future__ import annotations

import csv
import sqlite3
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DB_PATH = ROOT / "retail.db"

SCHEMA = """
DROP VIEW IF EXISTS v_daily_item;
DROP VIEW IF EXISTS v_item_stats;
DROP VIEW IF EXISTS v_abc;
DROP TABLE IF EXISTS fact_sales;
DROP TABLE IF EXISTS fact_purchases;
DROP TABLE IF EXISTS dim_item;
DROP TABLE IF EXISTS dim_date;

CREATE TABLE dim_date (
    date_key     INTEGER PRIMARY KEY,   -- yyyymmdd
    date         TEXT NOT NULL,
    year         INTEGER NOT NULL,
    month        INTEGER NOT NULL,
    month_name   TEXT NOT NULL,
    day          INTEGER NOT NULL,
    weekday_num  INTEGER NOT NULL,      -- 0 = Monday
    weekday_name TEXT NOT NULL,
    week_iso     TEXT NOT NULL,
    is_weekend   INTEGER NOT NULL
);

CREATE TABLE dim_item (
    item_key      INTEGER PRIMARY KEY,
    sku           TEXT NOT NULL UNIQUE,
    category      TEXT NOT NULL,
    unit          TEXT NOT NULL,
    reorder_level REAL NOT NULL DEFAULT 0,
    on_hand       REAL NOT NULL DEFAULT 0
);

CREATE TABLE fact_sales (
    date_key INTEGER NOT NULL REFERENCES dim_date(date_key),
    item_key INTEGER NOT NULL REFERENCES dim_item(item_key),
    units    REAL NOT NULL,
    PRIMARY KEY (date_key, item_key)
);

CREATE TABLE fact_purchases (
    date_key INTEGER NOT NULL REFERENCES dim_date(date_key),
    item_key INTEGER NOT NULL REFERENCES dim_item(item_key),
    units    REAL NOT NULL,
    PRIMARY KEY (date_key, item_key)
);

CREATE INDEX idx_sales_item ON fact_sales(item_key);
CREATE INDEX idx_purchases_item ON fact_purchases(item_key);
"""

VIEWS = """
-- One row per item per day, with the dimensions already joined on.
CREATE VIEW v_daily_item AS
SELECT d.date, d.date_key, d.weekday_name, d.is_weekend,
       i.sku, i.category, i.unit, i.reorder_level, i.on_hand,
       s.units
FROM fact_sales s
JOIN dim_date d USING (date_key)
JOIN dim_item i USING (item_key);

-- Velocity, spread and cover per item. The reorder point is the textbook
-- version: demand during the lead time plus a safety buffer for variability.
CREATE VIEW v_item_stats AS
WITH per_item AS (
    SELECT item_key,
           SUM(units)                                   AS units_total,
           COUNT(*)                                     AS days_covered,
           SUM(CASE WHEN units > 0 THEN 1 ELSE 0 END)   AS days_with_sales,
           AVG(units)                                   AS avg_daily_units,
           -- SQLite has no stddev(); the identity below is exact.
           SQRT(AVG(units * units) - AVG(units) * AVG(units)) AS std_daily_units,
           MAX(date_key)                                AS last_date_key
    FROM fact_sales
    GROUP BY item_key
),
recent AS (
    -- Last 28 days on the calendar, not 28 units of date_key.
    SELECT f.item_key, AVG(f.units) AS avg_daily_units_28
    FROM fact_sales f
    JOIN dim_date d USING (date_key)
    WHERE d.date > (SELECT date(MAX(date), '-28 days') FROM dim_date)
    GROUP BY f.item_key
)
SELECT i.sku,
       i.category,
       i.unit,
       i.reorder_level,
       i.on_hand,
       p.units_total,
       p.days_with_sales,
       ROUND(p.avg_daily_units, 3)                              AS avg_daily_units,
       ROUND(COALESCE(r.avg_daily_units_28, p.avg_daily_units), 3) AS avg_daily_units_28,
       ROUND(COALESCE(p.std_daily_units, 0), 3)                 AS std_daily_units,
       7                                                        AS lead_time_days,
       ROUND(1.65 * COALESCE(p.std_daily_units, 0) * SQRT(7), 1) AS safety_stock,
       ROUND(p.avg_daily_units * 7 + 1.65 * COALESCE(p.std_daily_units, 0) * SQRT(7), 1) AS reorder_point,
       ROUND(CASE WHEN p.avg_daily_units > 0 THEN i.on_hand / p.avg_daily_units END, 1) AS days_of_cover,
       -- Most SKUs in this export carry no stock figure at all (on_hand = 0
       -- for 48 of 60), and "zero on hand" there means "not reported", not
       -- "sold out". Saying so is more useful than 48 false emergencies.
       CASE
           WHEN i.on_hand IS NULL OR i.on_hand <= 0 THEN 'no stock figure'
           WHEN i.on_hand <= p.avg_daily_units * 7 + 1.65 * COALESCE(p.std_daily_units, 0) * SQRT(7) THEN 'reorder now'
           WHEN i.on_hand <= 1.5 * (p.avg_daily_units * 7) THEN 'watch'
           ELSE 'ok'
       END                                                      AS stock_status
FROM per_item p
JOIN dim_item i USING (item_key)
LEFT JOIN recent r USING (item_key);

-- ABC on units sold, which is what this dataset has: no prices are published.
CREATE VIEW v_abc AS
WITH ranked AS (
    SELECT i.sku,
           i.category,
           SUM(s.units) AS units,
           ROW_NUMBER() OVER (ORDER BY SUM(s.units) DESC) AS position,
           SUM(SUM(s.units)) OVER () AS all_units
    FROM fact_sales s
    JOIN dim_item i USING (item_key)
    GROUP BY i.sku, i.category
),
share AS (
    SELECT sku, category, units, position, all_units,
           SUM(units) OVER (ORDER BY units DESC, sku ROWS UNBOUNDED PRECEDING) / all_units AS cumulative_share
    FROM ranked
)
SELECT sku, category, units, position,
       ROUND(cumulative_share, 4) AS cumulative_share,
       CASE WHEN cumulative_share <= 0.8 THEN 'A'
            WHEN cumulative_share <= 0.95 THEN 'B'
            ELSE 'C' END AS abc_class
FROM share;
"""

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


def date_key(day: date) -> int:
    return day.year * 10000 + day.month * 100 + day.day


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def main() -> int:
    if DB_PATH.exists():
        DB_PATH.unlink()
    connection = sqlite3.connect(DB_PATH)
    connection.executescript(SCHEMA)

    items = read_csv(DATA / "items.csv")
    connection.executemany(
        "INSERT INTO dim_item (item_key, sku, category, unit, reorder_level, on_hand) VALUES (?, ?, ?, ?, ?, ?)",
        [
            (index + 1, row["sku"], row["category"], row["unit"], float(row["reorder_level"] or 0), float(row["on_hand"] or 0))
            for index, row in enumerate(items)
        ],
    )
    item_key = {row["sku"]: index + 1 for index, row in enumerate(items)}

    sales = read_csv(DATA / "daily_units.csv")
    purchases = read_csv(DATA / "purchase_units.csv")
    first = min(date.fromisoformat(row["date"]) for row in sales)
    last = max(date.fromisoformat(row["date"]) for row in sales)

    dates = []
    day = first
    while day <= last:
        dates.append(
            (
                date_key(day),
                day.isoformat(),
                day.year,
                day.month,
                MONTHS[day.month - 1],
                day.day,
                day.weekday(),
                WEEKDAYS[day.weekday()],
                f"{day.isocalendar()[0]}-W{day.isocalendar()[1]:02d}",
                1 if day.weekday() >= 5 else 0,
            )
        )
        day += timedelta(days=1)
    connection.executemany("INSERT INTO dim_date VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", dates)

    # A date spine per item: a day with no sale is a zero, not a missing row.
    sold = {(row["sku"], row["date"]): float(row["units"]) for row in sales}
    rows = []
    for sku, key in item_key.items():
        day = first
        while day <= last:
            rows.append((date_key(day), key, sold.get((sku, day.isoformat()), 0.0)))
            day += timedelta(days=1)
    connection.executemany("INSERT INTO fact_sales VALUES (?, ?, ?)", rows)

    connection.executemany(
        "INSERT OR REPLACE INTO fact_purchases VALUES (?, ?, ?)",
        [
            (date_key(date.fromisoformat(row["date"])), item_key[row["sku"]], float(row["units"]))
            for row in purchases
            if row["sku"] in item_key
        ],
    )

    connection.executescript(VIEWS)
    connection.commit()

    counts = {
        table: connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        for table in ("dim_date", "dim_item", "fact_sales", "fact_purchases")
    }
    print(f"built {DB_PATH}")
    for table, count in counts.items():
        print(f"  {table:<16}{count:>7,} rows")
    print(f"  window     {first} -> {last} ({(last - first).days + 1} days)")
    connection.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
