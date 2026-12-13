-- Top 12 items by units, with their share and their stock status.
-- RANK gives the position inside the whole catalogue; the running total shows
-- how quickly the list concentrates.
SELECT i.sku,
       i.category,
       ROUND(SUM(f.units), 0) AS units,
       RANK() OVER (ORDER BY SUM(f.units) DESC) AS overall_rank,
       ROUND(100.0 * SUM(SUM(f.units)) OVER (ORDER BY SUM(f.units) DESC ROWS UNBOUNDED PRECEDING)
             / (SELECT SUM(units) FROM fact_sales), 1) AS cumulative_share_pct,
       st.stock_status
FROM fact_sales f
JOIN dim_item i USING (item_key)
JOIN v_item_stats st ON st.sku = i.sku
GROUP BY i.sku, i.category, st.stock_status
ORDER BY units DESC
LIMIT 12;
