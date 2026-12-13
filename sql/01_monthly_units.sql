-- Monthly units sold, with month-over-month growth.
-- Window function: LAG reads the previous month without a self-join.
SELECT d.year || '-' || printf('%02d', d.month)          AS month,
       ROUND(SUM(f.units), 0)                            AS units,
       ROUND(LAG(SUM(f.units)) OVER (ORDER BY d.year, d.month), 0) AS previous_month,
       ROUND(100.0 * (SUM(f.units) - LAG(SUM(f.units)) OVER (ORDER BY d.year, d.month))
             / NULLIF(LAG(SUM(f.units)) OVER (ORDER BY d.year, d.month), 0), 1) AS growth_pct
FROM fact_sales f
JOIN dim_date d USING (date_key)
GROUP BY d.year, d.month
ORDER BY d.year, d.month;
