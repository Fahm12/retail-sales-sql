-- Items that need a purchase order, worst cover first.
-- The reorder point and the cover come from the v_item_stats view, so this
-- query and the dashboard cannot disagree about what "low stock" means.
SELECT sku,
       category,
       ROUND(on_hand, 0)          AS on_hand,
       ROUND(reorder_point, 0)    AS reorder_point,
       ROUND(avg_daily_units_28, 2) AS daily_rate_28d,
       days_of_cover,
       stock_status,
       ROUND(reorder_point - on_hand, 0) AS units_to_order
FROM v_item_stats
WHERE stock_status IN ('reorder now', 'watch')
  AND on_hand > 0
ORDER BY days_of_cover IS NULL, days_of_cover ASC
LIMIT 20;
