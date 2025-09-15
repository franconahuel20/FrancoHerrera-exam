-- 1) Average price por moneda y mes
SELECT
  coin_id,
  date_trunc('month', at_date)::date AS month,
  AVG(price_usd)                    AS avg_price_usd
FROM coin_daily_prices
GROUP BY 1, 2
ORDER BY 1, 2;

-- 2) Para cada moneda: cuánto sube en promedio luego de >3 caídas consecutivas.
--    Incluye market_cap actual desde JSON.
WITH days AS (
  SELECT
    coin_id,
    at_date,
    price_usd,
    LAG(price_usd) OVER (PARTITION BY coin_id ORDER BY at_date) AS prev_price
  FROM coin_daily_prices
),
flags AS (
  SELECT
    coin_id,
    at_date,
    price_usd,
    CASE WHEN price_usd < prev_price THEN 1 ELSE 0 END AS is_drop
  FROM days
),
runs AS (
  SELECT
    coin_id,
    at_date,
    price_usd,
    is_drop,
    -- id de racha de caídas: sube 1 cuando deja de caer
    SUM(CASE WHEN is_drop = 0 THEN 1 ELSE 0 END)
      OVER (PARTITION BY coin_id ORDER BY at_date ROWS UNBOUNDED PRECEDING) AS run_id
  FROM flags
),
streaks AS (
  SELECT
    coin_id,
    run_id,
    COUNT(*) FILTER (WHERE is_drop = 1) AS consecutive_drops,
    MAX(at_date) FILTER (WHERE is_drop = 1) AS last_drop_day
  FROM runs
  GROUP BY coin_id, run_id
  HAVING COUNT(*) FILTER (WHERE is_drop = 1) > 3
),
next_day AS (
  SELECT
    s.coin_id,
    s.last_drop_day,
    s.consecutive_drops,
    d_next.at_date    AS rebound_day,
    d_prev.price_usd  AS price_before,  -- precio en el último día de caída
    d_next.price_usd  AS price_after    -- precio al día siguiente
  FROM streaks s
  JOIN coin_daily_prices d_prev
    ON d_prev.coin_id = s.coin_id AND d_prev.at_date = s.last_drop_day
  JOIN coin_daily_prices d_next
    ON d_next.coin_id = s.coin_id AND d_next.at_date = s.last_drop_day + INTERVAL '1 day'
)
SELECT
  n.coin_id,
  AVG((price_after - price_before) / NULLIF(price_before, 0)) AS avg_rebound_return,
  -- market cap "actual" (tomamos el último día disponible)
  (SELECT (payload -> 'market_data' -> 'market_cap' ->> 'usd')::numeric
     FROM coin_daily_prices d
     WHERE d.coin_id = n.coin_id
     ORDER BY d.at_date DESC
     LIMIT 1) AS current_market_cap_usd
FROM next_day n
GROUP BY n.coin_id
ORDER BY n.coin_id;