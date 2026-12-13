-- Which days carry the week. This is what a delivery schedule is built on.
SELECT d.weekday_num,
       d.weekday_name,
       ROUND(SUM(f.units), 0)                                          AS units,
       ROUND(100.0 * SUM(f.units) / (SELECT SUM(units) FROM fact_sales), 1) AS share_pct,
       ROUND(AVG(f.units), 2)                                          AS avg_per_item_day,
       COUNT(*)                                                        AS item_days
FROM fact_sales f
JOIN dim_date d USING (date_key)
GROUP BY d.weekday_num, d.weekday_name
ORDER BY d.weekday_num;
