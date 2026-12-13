-- Did the purchases actually cover the sales, by month and category?
-- This is the question a buyer asks when stock still runs out.
SELECT d.year || '-' || printf('%02d', d.month) AS month,
       i.category,
       ROUND(SUM(f.units), 0) AS units_sold,
       ROUND(COALESCE(p.units, 0), 0) AS units_purchased,
       ROUND(COALESCE(p.units, 0) - SUM(f.units), 0) AS net_change
FROM fact_sales f
JOIN dim_date d USING (date_key)
JOIN dim_item i USING (item_key)
LEFT JOIN (
    SELECT p.date_key, p.item_key, SUM(p.units) AS units
    FROM fact_purchases p
    GROUP BY p.date_key, p.item_key
) p ON p.date_key = f.date_key AND p.item_key = f.item_key
GROUP BY month, i.category
HAVING units_sold > 0
ORDER BY month, units_sold DESC;
