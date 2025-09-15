# src/mle_exam/services/ingest_service.py
from __future__ import annotations

import asyncio
from collections.abc import Iterable
from datetime import date, timedelta
import json
import logging
from pathlib import Path
from typing import Any

from ..infra.db import refresh_monthly_agg, upsert_daily_price
from ..infra.http_coingecko import CoinGeckoClient

log = logging.getLogger(__name__)


def _ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def _extract_usd_price(payload: dict[str, Any]) -> float:
    md = payload.get("market_data") or {}
    cp = md.get("current_price") or {}
    price = cp.get("usd")
    if price is None:
        raise ValueError("No se encontró market_data.current_price.usd en la respuesta")
    return float(price)


def save_local(payload: dict[str, Any], coin_id: str, d: date, base: Path = Path("data/raw")) -> Path:
    outdir = base / coin_id
    _ensure_dir(outdir)
    outfile = outdir / f"{d.isoformat()}.json"
    outfile.write_bytes(json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"))
    return outfile


def ingest_one_day(coin_id: str, date_iso: str, store_db: bool) -> Path:
    client = CoinGeckoClient()
    payload = client.history_or_fallback(coin_id, date_iso)
    d = date.fromisoformat(date_iso)
    outfile = save_local(payload, coin_id, d)
    log.info("Guardado archivo: %s", outfile)
    if store_db:
        price = _extract_usd_price(payload)
        ym = d.replace(day=1).isoformat()
        upsert_daily_price(coin_id, d.isoformat(), price, payload)
        refresh_monthly_agg(coin_id, ym)
        log.info("DB upsert + monthly refresh OK: %s %s (price=%s)", coin_id, date_iso, price)
    return outfile


def daterange(start: date, end: date) -> Iterable[date]:
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


async def _ingest_async(sem: asyncio.Semaphore, coin_id: str, date_iso: str, store_db: bool) -> None:
    async with sem:
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, ingest_one_day, coin_id, date_iso, store_db)


async def backfill(coin_ids: list[str], start_date: str, end_date: str, store_db: bool, concurrency: int = 3) -> None:
    sem = asyncio.Semaphore(concurrency)
    tasks: list[asyncio.Task[None]] = []
    s = date.fromisoformat(start_date)
    e = date.fromisoformat(end_date)
    for coin in coin_ids:
        for d in daterange(s, e):
            tasks.append(asyncio.create_task(_ingest_async(sem, coin, d.isoformat(), store_db)))
    for t in asyncio.as_completed(tasks):
        await t
