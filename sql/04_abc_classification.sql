-- ABC on units: how concentrated is the catalogue, and what does class A need.
SELECT abc_class,
       COUNT(*)                                    AS skus,
       ROUND(SUM(units), 0)                        AS units,
       ROUND(100.0 * SUM(units) / (SELECT SUM(units) FROM v_abc), 1) AS share_pct,
       MIN(position)                               AS first_rank,
       MAX(position)                               AS last_rank
FROM v_abc
GROUP BY abc_class
ORDER BY abc_class;
