from __future__ import annotations

from typing import Any

from sqlalchemy import text

from .db import engine


def upsert_daily_price(coin_id: str, at_date: str, price_usd: float, payload: dict[str, Any]) -> None:
    sql = text(
        """
        INSERT INTO coin_daily_prices (coin_id, at_date, price_usd, payload)
        VALUES (:coin_id, :at_date::date, :price_usd, :payload::jsonb)
        ON CONFLICT (coin_id, at_date)
        DO UPDATE SET price_usd = EXCLUDED.price_usd,
                      payload = EXCLUDED.payload
    """
    )
    with engine.begin() as conn:
        conn.execute(
            sql,
            {"coin_id": coin_id, "at_date": at_date, "price_usd": price_usd, "payload": payload},
        )


def refresh_monthly_agg(coin_id: str, year_month: str) -> None:
    sql = text(
        """
        INSERT INTO coin_monthly_agg (coin_id, year_month, max_price, min_price)
        SELECT
          :coin_id AS coin_id,
          :year_month::date AS year_month,
          MAX(price_usd) AS max_price,
          MIN(price_usd) AS min_price
        FROM coin_daily_prices
        WHERE coin_id = :coin_id
          AND date_trunc('month', at_date) = date_trunc('month', :year_month::date)
        ON CONFLICT (coin_id, year_month)
        DO UPDATE SET max_price = EXCLUDED.max_price,
                      min_price = EXCLUDED.min_price
    """
    )
    with engine.begin() as conn:
        conn.execute(sql, {"coin_id": coin_id, "year_month": year_month})
