from __future__ import annotations

import asyncio
import logging
from typing import Annotated

from dotenv import find_dotenv, load_dotenv
import typer

from .services.ingest_service import backfill, ingest_one_day

load_dotenv(find_dotenv())

app = typer.Typer(add_completion=False)

DEFAULT_COINS = ["bitcoin", "ethereum", "cardano"]


def setup_logging(level: int = logging.INFO) -> None:
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


@app.command("fetch-day")
def fetch_day_cmd(
    date: str,
    coin: str,
    to_db: Annotated[bool, typer.Option("--to-db")] = False,
    verbose: Annotated[bool, typer.Option("-v", "--verbose", help="Debug logs")] = False,
) -> None:
    """Baja y guarda un día para una moneda (y opcionalmente lo persiste en DB)."""
    setup_logging(logging.DEBUG if verbose else logging.INFO)
    ingest_one_day(coin, date, to_db)


@app.command("backfill")
def backfill_cmd(
    start: Annotated[str, typer.Option("--start", help="YYYY-MM-DD")],
    end: Annotated[str, typer.Option("--end", help="YYYY-MM-DD")],
    coins: Annotated[list[str], typer.Option("--coin")] = DEFAULT_COINS,
    to_db: Annotated[bool, typer.Option("--to-db")] = False,
    concurrency: Annotated[int, typer.Option("--concurrency", min=1, max=10)] = 3,
    verbose: Annotated[bool, typer.Option("-v", "--verbose")] = False,
) -> None:
    """Reprocesa en bloque un rango de fechas (concurrency configurable)."""
    setup_logging(logging.DEBUG if verbose else logging.INFO)
    asyncio.run(backfill(coins, start, end, to_db, concurrency))


if __name__ == "__main__":
    app()
