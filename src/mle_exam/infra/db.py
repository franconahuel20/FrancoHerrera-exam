# src/mle_exam/infra/db.py
from __future__ import annotations

import json
import os
from typing import Any

from sqlalchemy import create_engine, text

# Cargar .env ANTES de leer variables (funciona tanto en CLI como en pre-commit)
try:
    from dotenv import find_dotenv, load_dotenv  # type: ignore

    load_dotenv(find_dotenv())
except Exception:
    # Si no está python-dotenv, seguimos: quizá ya tengas las vars exportadas
    pass

DB_URL = os.getenv("DATABASE_URL")
if not DB_URL:
    raise RuntimeError(
        "DATABASE_URL no está definido. "
        "Asegúrate de tener un archivo .env en el raíz con:\n"
        "DATABASE_URL=postgresql+psycopg://app:app@127.0.0.1:5433/crypto"
    )

# En SQLAlchemy 2.x NO usar future=True
_engine = create_engine(DB_URL, pool_pre_ping=True)


def upsert_daily_price(coin_id: str, at_date: str, price_usd: float, payload: dict[str, Any]) -> None:
    """
    Inserta/actualiza una observación diaria (idempotente).
    - at_date: 'YYYY-MM-DD'
    """
    sql = text(
        """
        INSERT INTO coin_daily_prices (coin_id, at_date, price_usd, payload)
        VALUES (:coin_id, CAST(:at_date AS date), :price_usd, CAST(:payload AS jsonb))
        ON CONFLICT (coin_id, at_date)
        DO UPDATE SET
            price_usd = EXCLUDED.price_usd,
            payload   = EXCLUDED.payload;
        """
    )
    with _engine.begin() as cx:
        cx.execute(
            sql,
            {
                "coin_id": coin_id,
                "at_date": at_date,
                "price_usd": price_usd,
                "payload": json.dumps(payload),  # pasar string y castear a jsonb
            },
        )


def refresh_monthly_agg(coin_id: str, year_month: str) -> None:
    """
    Recalcula el max/min del mes para una moneda (UPSERT).
    - year_month: 'YYYY-MM-01'
    """
    sql = text(
        """
        INSERT INTO coin_monthly_agg (coin_id, year_month, max_price, min_price)
        SELECT
          :coin_id,
          CAST(:ym AS date),
          MAX(price_usd),
          MIN(price_usd)
        FROM coin_daily_prices
        WHERE coin_id = :coin_id
          AND date_trunc('month', at_date::date) = date_trunc('month', CAST(:ym AS date))
        ON CONFLICT (coin_id, year_month) DO UPDATE
        SET max_price = EXCLUDED.max_price,
            min_price = EXCLUDED.min_price;
        """
    )
    with _engine.begin() as cx:
        cx.execute(sql, {"coin_id": coin_id, "ym": year_month})
