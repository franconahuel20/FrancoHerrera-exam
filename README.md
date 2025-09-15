# Rolling Code Crypto Exam — End‑to‑End Guide (Docker + Postgres + Python 3.11 + Notebook)

> This README documents everything needed to reproduce the solution: Docker setup, Postgres loading, environment variables, Python virtualenv + Jupyter in VS Code, SQL inspection, CLI usage, plotting, and conclusions on the linear‑regression notebook.  
> We standardize on **Python 3.11** (you referred to it as “9.11”; using 3.11 avoids missing wheels on Windows and ensures pandas/numpy/scikit‑learn work out‑of‑the‑box).

---

## Table of Contents  
1. [Prerequisites](#prerequisites)  
2. [Project Layout](#project-layout)  
3. [Environment & Virtualenv (Python 3.11)](#environment--virtualenv-python-311)  
4. [Environment Variables & .gitignore](#environment-variables--gitignore)  
5. [Docker: Postgres Up & Data Loading](#docker-postgres-up--data-loading)  
6. [Inspecting Tables & Columns](#inspecting-tables--columns)  
7. [CLI Usage (Typer)](#cli-usage-typer)  
8. [Notebook: `price_forecasting_linear_regression.ipynb`](#notebook-price_forecasting_linear_regressionipynb)  
9. [Scheduling (cron)](#scheduling-cron)  
10. [Troubleshooting Cheatsheet](#troubleshooting-cheatsheet)  
11. [Conclusions on the Linear Regression Model](#conclusions-on-the-linear-regression-model)


---

## Prerequisites

- **Docker** and **Docker Compose** installed.
- **psql** client (optional but handy).
- **Python 3.11** installed system‑wide (Windows, macOS, or Linux).
- **VS Code** with Python & Jupyter extensions (recommended).

> **Why 3.11?** Scientific stacks on Windows (NumPy, pandas, scikit‑learn) have mature wheels for 3.11. Newer Python (3.12/3.13) may force source builds and fail with Meson/Build Tools.

---

## Project Layout

```
FRANCOHERRERA-EXAMEN/
├─ data/
│  └─ raw/                      # JSON snapshots by coin/day
├─ notebooks/
│  └─ price_forecasting_linear_regression.ipynb
├─ plots/                       # PNG figures saved by the notebook
├─ sql/
│  ├─ 001_create_tables.sql     # DDLs
│  └─ queries/
│     └─ analysis.sql           # DQL tasks (avg/month, rebound after 3-day drop, etc.)
├─ src/mle_exam/
│  ├─ cli.py                    # Typer CLI
│  ├─ config.py                 # env handling
│  ├─ logging_setup.py
│  ├─ domain/models.py          # SQLAlchemy models
│  ├─ infra/db.py               # engine/session
│  └─ services/
│     ├─ coingecko.py           # API client (with retries)
│     └─ ingest.py              # file+DB writes, monthly min/max refresh
├─ .env                         # NOT committed
├─ .env.example                 # safe template to share
├─ docker-compose.yml           # optional; you can use docker run as well
├─ pyproject.toml               # deps pinned for Python 3.11
└─ README.md
```

---

## Environment & Virtualenv (Python 3.11)

> If your repo sits under **OneDrive**, virtualenv activation may fail due to path/permissions. If that happens, move the project to a local path like `C:\Dev\FrancoHerrera-examen` before creating the venv.

### Windows (PowerShell, recommended)
```powershell
# Create and activate a Python 3.11 venv
py -3.11 -m venv .venv --copies
.\.venv\Scripts\Activate.ps1

# Upgrade base tooling
python -m pip install --upgrade pip setuptools wheel

# Install the project with pinned dependencies from pyproject.toml
pip install -e .

# Register this venv as a Jupyter kernel (so you can select it in VS Code)
pip install ipykernel
python -m ipykernel install --user --name franco-exam --display-name "Python (franco-exam)"
```

### Linux/macOS
```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel
pip install -e .
python -m ipykernel install --user --name franco-exam --display-name "Python (franco-exam)"
```

**VS Code tips**
- Command Palette → **Python: Select Interpreter** → choose `.\.venv\Scripts\python.exe`
- In notebooks, top‑right → **Select Kernel** → “Python (franco-exam)”
- After installing new packages: **Restart Kernel** (↻).

---

## Environment Variables & .gitignore

Create a `.env` file at project root:

```ini
# Database URL (adjust port/user/password to your setup)
DB_URL=postgresql+psycopg://exam:exam@localhost:5434/crypto
# If you reuse your existing container on 5433:
# DB_URL=postgresql+psycopg://app:app@localhost:5433/crypto
```

Ignore `.env` in Git (already covered but keep it here for completeness):

```
# .gitignore
.env
.env.*
```

If you accidentally added it once:
```bash
git rm --cached .env
git commit -m "Stop tracking .env"
```

---

## Docker: Postgres Up & Data Loading

### Option A — Clean exam DB (recommended)
Avoids clashes with old containers.

```bash
# Run a clean Postgres listening on host 5434
docker run --name pg-exam \
  -e POSTGRES_USER=exam -e POSTGRES_PASSWORD=exam -e POSTGRES_DB=crypto \
  -p 5434:5432 -d postgres:16
```

Load the exam dataset (adjust path if your SQL is in a different folder):

```bash
docker cp sql/queries/coin_data.sql pg-exam:/coin_data.sql
docker exec -it pg-exam psql -U exam -d crypto -f /coin_data.sql
```

### Option B — Use an existing Postgres on 5433
If you already have a container (e.g., `mle_pg` publishing 5433):

```bash
# Identify who holds 5433
docker ps --filter "publish=5433" --format "table {{.ID}}\t{{.Names}}\t{{.Ports}}"

# Copy and load the SQL
docker cp sql/queries/coin_data.sql mle_pg:/coin_data.sql
docker exec -it mle_pg psql -U app -d crypto -f /coin_data.sql
```

**Port conflicts**  
If a container refuses to start due to “address already in use”, either stop the other container or run a new one on a different port, e.g., 5434:

```bash
docker run --name pg-exam \
  -e POSTGRES_USER=exam -e POSTGRES_PASSWORD=exam -e POSTGRES_DB=crypto \
  -p 5434:5432 -d postgres:16
```

---

## Inspecting Tables & Columns

List tables with sizes:
```bash
PGPASSWORD=exam psql -h 127.0.0.1 -p 5434 -U exam -d crypto -c "\dt+"
```

Describe columns for a single table:
```bash
PGPASSWORD=exam psql -h 127.0.0.1 -p 5434 -U exam -d crypto -c "\d+ public.coin_daily_prices"
```

Show all columns in `public` (via SQL):
```bash
PGPASSWORD=exam psql -h 127.0.0.1 -p 5434 -U exam -d crypto -c \
"SELECT table_name, ordinal_position, column_name, data_type, is_nullable, column_default
 FROM information_schema.columns
 WHERE table_schema='public'
 ORDER BY table_name, ordinal_position;"
```

> Depending on which dataset you imported, you may see `coin_daily_prices`, `coin_data`, `coin_month_data`, `coin_monthly_agg` (exam dataset), or your own schema (`coin_daily`, `coin_monthly_agg`) if you applied custom DDLs.

---

## CLI Usage (Typer)

```bash
# General help
mle --help

# Download one day for one coin; save to data/raw
mle fetch-day 2021-12-30 bitcoin

# Same, and also upsert into Postgres (uses DB_URL from .env)
mle fetch-day 2021-12-30 ethereum --to-db

# Backfill a date range, multiple coins, concurrent (bonus)
mle backfill --start 2021-12-01 --end 2021-12-31 \
  --coin bitcoin --coin ethereum --coin cardano \
  --to-db --concurrency 4
```

Logging is enabled (INFO). Progress per day is printed and also captured in logs.

---

## Notebook: `price_forecasting_linear_regression.ipynb`

**What it does**
- Reads from Postgres via `DB_URL` using `pandas.read_sql_query`.
- Plots **last 30 days** for *bitcoin*, *ethereum*, *cardano*.  
  → figures saved to `plots/last_30_days.png` (and others).
- Feature engineering:
  - Rolling 7‑day **trend** and **variance**.
  - **Risk label** (High/Medium/Low) based on consecutive drops within a calendar month.
  - Tabularization for forecasting: columns `price_t-1..t-7` + target `price_t+1`.
  - Calendar features: weekday, weekend flag, week‑of‑year, month.
  - Volume‑based features if available in the JSON payload (e.g., rolling means/z‑scores).
  - (Bonus) US/China **holidays** flags with the `holidays` package.
- Models:
  - **Linear Regression** (baseline).
  - **Random Forest Regressor** (comparison).
  - Time‑aware split (no shuffling); oldest 7 rows are skipped (insufficient history).
- Evaluation:
  - **MAE**, **RMSE**, **R²**, plus chart of `y_true` vs `y_pred`.  
  - PNGs saved under `plots/`.

**VS Code kernel reminder**
- Select the kernel **Python (franco-exam)**, then **Restart Kernel** after installing packages.

---

## Scheduling (cron)

Daily at **03:00** for BTC/ETH/ADA (Linux/macOS):
```cron
0 3 * * * source /path/to/your/.venv/bin/activate && \
mle backfill --start $(date -d "yesterday" +\%F) --end $(date -d "yesterday" +\%F) \
  --coin bitcoin --coin ethereum --coin cardano --to-db \
  >> /var/log/mle_cron.log 2>&1
```

macOS `date` alternative:
```cron
0 3 * * * source /path/to/your/.venv/bin/activate && \
mle backfill --start $(date -v-1d +\%F) --end $(date -v-1d +\%F) \
  --coin bitcoin --coin ethereum --coin cardano --to-db \
  >> /var/log/mle_cron.log 2>&1
```

---

## Troubleshooting Cheatsheet

- **“No such container”**  
  You copied to an **image** (e.g., `postgres:12.6`) instead of a **container**.  
  Use `docker ps -a` and the **NAMES** column (e.g., `pg-exam`, `mle_pg`).

- **Port already in use**  
  Find who holds the port:
  ```bash
  docker ps --filter "publish=5433" --format "table {{.ID}}\t{{.Names}}\t{{.Ports}}"
  ```
  Start a new Postgres on a different port (e.g., 5434).

- **Git Bash: `type` vs `cat`**  
  In Git Bash use `cat`, not `type`:
  ```bash
  cat sql/queries/coin_data.sql | docker exec -i pg-exam psql -U exam -d crypto
  ```

- **Pandas import error (`_pandas_datetime_CAPI` / trying to install `pandas._libs.interval`)**  
  Caused by incompatible wheels or trying to install an **internal** submodule.  
  Use **Python 3.11** (or 3.9) and pinned versions; install **full pandas** only.

- **VS Code uses the wrong Python**  
  Select Interpreter + Select Kernel → Restart Kernel.  
  Sanity cell:
  ```python
  import sys, numpy as np, pandas as pd
  print(sys.executable)
  print('numpy:', np.__version__, 'pandas:', pd.__version__)
  ```

---

## Conclusions on the Linear Regression Model

- **Purpose.** Linear Regression provides a **transparent baseline** for next‑day price forecasting using 7‑day lagged features, trend, variance, calendar/holiday signals, and (optionally) volume. Coefficients are interpretable and help validate that features make sense and no leakage occurs.

- **Behavior.** Crypto daily returns are volatile and often **non‑linear**. Linear models tend to **underfit** during regime shifts and volatility spikes. In practice, we typically observed **higher MAE/RMSE** than non‑linear models on the same temporal split.

- **Temporal CV & leakage.** Using a **time‑aware split** (no shuffling) and skipping the first 7 rows (no prior context) avoids optimistic bias. Rolling‑origin cross‑validation is recommended for robust backtesting.

- **Feature engineering outweighs the algorithm.** Signal improves with more informative lags (returns instead of levels), **volatility** measures (rolling std/var), **volume** transformations (MA7, z‑scores), and **calendar/holiday** dummies. Scaling stabilizes linear models; not required for tree‑based ones.

- **Next steps.**  
  1) Add **regularization** (Ridge/Lasso/ElasticNet) to the baseline.  
  2) Compare with **tree‑based** models (Random Forest, Gradient Boosting) using tuned depth/trees.  
  3) Try classic **ARIMA/Prophet** baselines.  
  4) Use **rolling backtests** and report **RMSE/MAE** with confidence intervals.  
  5) Enrich with **market cap / dominance / funding rates** if available from the payload.

> Bottom line: **Linear Regression** is a clean, reproducible baseline; **non‑linear** models typically deliver **lower error** on crypto series when trained with proper temporal CV and richer features.
