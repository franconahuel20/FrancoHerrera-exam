-- Tabla diaria con JSON completo
CREATE TABLE IF NOT EXISTS coin_daily_prices (
  coin_id   TEXT NOT NULL,
  at_date   DATE NOT NULL,
  price_usd DOUBLE PRECISION NOT NULL,
  payload   JSONB NOT NULL,
  PRIMARY KEY (coin_id, at_date)
);

CREATE INDEX IF NOT EXISTS ix_coin_daily_prices_month
  ON coin_daily_prices (coin_id, date_trunc('month', at_date));

-- Agregados mensuales
CREATE TABLE IF NOT EXISTS coin_monthly_agg (
  coin_id    TEXT NOT NULL,
  year_month DATE NOT NULL,          -- YYYY-MM-01
  max_price  DOUBLE PRECISION NOT NULL,
  min_price  DOUBLE PRECISION NOT NULL,
  PRIMARY KEY (coin_id, year_month)
);