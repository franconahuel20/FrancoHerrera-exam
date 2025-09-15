from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, Field


class PricePoint(BaseModel):
    """Entidad de dominio para un precio diario."""

    coin_id: str = Field(..., description="ID de la moneda en CoinGecko, ej: bitcoin")
    at_date: date = Field(..., description="Fecha (YYYY-MM-DD)")
    price_usd: float = Field(..., description="Precio en USD extraído del payload")
    payload: dict[str, Any] = Field(..., description="Respuesta completa de la API (JSON)")


class BackfillRequest(BaseModel):
    """Solicitud de reproceso en rango de fechas."""

    coins: list[str] = Field(default_factory=lambda: ["bitcoin", "ethereum", "cardano"])
    start_date: date
    end_date: date
    store_db: bool = False
    concurrency: int = 3
