from __future__ import annotations

import datetime as dt
import logging
from typing import Any

import httpx
from tenacity import RetryError, retry, stop_after_attempt, wait_exponential

from ..config import settings

log = logging.getLogger(__name__)


def _ddmmyyyy(date_iso: str) -> str:
    d = dt.date.fromisoformat(date_iso)
    return d.strftime("%d-%m-%Y")


class CoinGeckoClient:
    def __init__(self, timeout_s: int = 30) -> None:
        self.base_url = settings.COINGECKO_BASE_URL.rstrip("/")
        self.timeout = timeout_s

    def _headers(self) -> dict[str, str]:
        return settings.cg_headers

    def _client(self) -> httpx.Client:
        return httpx.Client(timeout=self.timeout, headers=self._headers())

    @retry(stop=stop_after_attempt(5), wait=wait_exponential(multiplier=1, min=1, max=8))
    def history(self, coin_id: str, date_iso: str) -> dict[str, Any]:
        """
        /coins/{id}/history?date=dd-mm-yyyy (FREE).
        Si 400/422/404, dejamos que tenacity reintente; si sigue fallando, sube excepción.
        """
        url = f"{self.base_url}/coins/{coin_id}/history"
        ddmmyyyy = _ddmmyyyy(date_iso)
        with self._client() as client:
            r = client.get(url, params={"date": ddmmyyyy, "localization": "false"})
            r.raise_for_status()
            return r.json()

    def _market_price_on_day(self, coin_id: str, date_iso: str) -> dict[str, Any]:
        """
        Fallback FREE: market_chart/range en [00:00, 23:59:59] UTC (usd).
        """
        d = dt.date.fromisoformat(date_iso)
        start = dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc)
        end = dt.datetime(d.year, d.month, d.day, 23, 59, 59, tzinfo=dt.timezone.utc)
        url = f"{self.base_url}/coins/{coin_id}/market_chart/range"
        params = {"vs_currency": "usd", "from": int(start.timestamp()), "to": int(end.timestamp())}
        with self._client() as client:
            r = client.get(url, params=params)
            r.raise_for_status()
            data = r.json()
        prices = data.get("prices") or []
        if not prices:
            raise ValueError("Empty prices in market_chart/range")
        # Adaptamos a un pseudo payload como el de /history
        # tomamos último precio del día
        ts_ms, price = prices[-1]
        return {
            "id": coin_id,
            "market_data": {"current_price": {"usd": float(price)}},
            "source": "market_chart_range_fallback",
            "timestamp_ms": ts_ms,
        }

    def _chart_max_try_all(self, coin_id: str, date_iso: str) -> dict[str, Any] | None:
        """
        Ultimo fallback: market_chart?days=max (FREE), filtrando por fecha.
        """
        url = f"{self.base_url}/coins/{coin_id}/market_chart"
        params = {"vs_currency": "usd", "days": "max", "interval": "daily"}
        with self._client() as client:
            r = client.get(url, params=params)
            if r.status_code >= 400:
                return None
            data = r.json()
        d = dt.date.fromisoformat(date_iso)
        prices = [p for p in (data.get("prices") or []) if dt.datetime.utcfromtimestamp(p[0] / 1000).date() == d]
        if not prices:
            return None
        ts_ms, price = prices[-1]
        return {
            "id": coin_id,
            "market_data": {"current_price": {"usd": float(price)}},
            "source": "market_chart_max_fallback",
            "timestamp_ms": ts_ms,
        }

    def history_or_fallback(self, coin_id: str, date_iso: str) -> dict[str, Any]:
        try:
            return self.history(coin_id, date_iso)
        except (httpx.HTTPError, RetryError, ValueError) as e:
            log.warning("history() failed (%s). Trying market_chart/range…", e)
            try:
                return self._market_price_on_day(coin_id, date_iso)
            except Exception as e2:  # noqa: BLE001
                log.warning("market_chart/range failed (%s). Trying days=max…", e2)
                data = self._chart_max_try_all(coin_id, date_iso)
                if data:
                    return data
                raise RuntimeError(
                    f"CoinGecko no devolvió datos para {coin_id} {date_iso} en ninguno de los fallbacks"
                ) from e2
