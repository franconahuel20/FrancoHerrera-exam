from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import create_engine

from ..config import settings


def load_daily() -> pd.DataFrame:
    """Carga coin_daily_prices como DataFrame, ordenado por moneda y fecha."""
    eng = create_engine(settings.database_url)
    df = pd.read_sql_query(
        """
        SELECT coin_id, at_date, price_usd,
               (payload->'market_data'->'total_volume'->>'usd')::numeric AS volume_usd
        FROM coin_daily_prices
    """,
        eng,
        parse_dates=["at_date"],
    )
    df = df.sort_values(["coin_id", "at_date"]).reset_index(drop=True)
    return df


def last_30_plot(save_dir: str = "reports/figures") -> None:
    """Genera PNGs por moneda con los últimos 30 días (usa matplotlib vía pandas.plot)."""
    import matplotlib.pyplot as plt  # import local para evitar coste si no se usa

    df = load_daily()
    recent = df.groupby("coin_id").apply(lambda g: g.tail(30)).reset_index(drop=True)
    Path(save_dir).mkdir(parents=True, exist_ok=True)
    for coin, g in recent.groupby("coin_id"):
        ax = g.plot(x="at_date", y="price_usd", title=f"{coin} - last 30 days")
        fig = ax.get_figure()
        fig.tight_layout()
        fig.savefig(f"{save_dir}/{coin}_last30.png")
        plt.close(fig)


def risk_flags(df: pd.DataFrame) -> pd.DataFrame:
    """Clasifica riesgo mensual: High (caída >=50% en dos días seguidos),
    Medium (>20%), Low resto. Agrega trend_7d y var_7d."""
    df = df.copy()
    df["pct_change"] = df.groupby("coin_id")["price_usd"].pct_change()
    df["year_month"] = df["at_date"].values.astype("datetime64[M]")

    # Flags de caídas en ventanas de 2 días
    df["drop_50_two_days"] = (df["pct_change"] <= -0.5) | (df.groupby("coin_id")["pct_change"].shift(-1) <= -0.5)
    df["drop_20_two_days"] = (df["pct_change"] <= -0.2) | (df.groupby("coin_id")["pct_change"].shift(-1) <= -0.2)

    def classify(g: pd.DataFrame) -> str:
        if g["drop_50_two_days"].any():
            return "High"
        if g["drop_20_two_days"].any():
            return "Medium"
        return "Low"

    risk = df.groupby(["coin_id", "year_month"]).apply(classify).rename("risk").reset_index()
    df = df.merge(risk, on=["coin_id", "year_month"], how="left")

    # Tendencia y varianza 7 días
    df["trend_7d"] = np.sign(df["price_usd"] - df.groupby("coin_id")["price_usd"].shift(7))
    df["var_7d"] = df.groupby("coin_id")["price_usd"].rolling(7).var().reset_index(level=0, drop=True)
    return df


def to_supervised(df: pd.DataFrame) -> pd.DataFrame:
    """Convierte a formato supervisado con lags 1..7 y target t+1; agrega features temporales."""
    ds = df.copy()
    for k in range(1, 8):
        ds[f"lag{k}"] = ds.groupby("coin_id")["price_usd"].shift(k)
    ds["target_t1"] = ds.groupby("coin_id")["price_usd"].shift(-1)

    ds["dow"] = ds["at_date"].dt.dayofweek
    ds["is_weekend"] = ds["dow"].isin([5, 6]).astype(int)
    ds["weekofyear"] = ds["at_date"].dt.isocalendar().week.astype(int)
    ds["month"] = ds["at_date"].dt.month

    ds["volume_usd"] = ds["volume_usd"].fillna(0)
    cols = [f"lag{k}" for k in range(1, 8)] + ["target_t1"]
    ds = ds.dropna(subset=cols).reset_index(drop=True)
    return ds
