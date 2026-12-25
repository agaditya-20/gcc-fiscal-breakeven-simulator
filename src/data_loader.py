"""Public Brent ingestion and GCC baseline validation."""

from __future__ import annotations

import argparse
import logging
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from config import DATA_PROCESSED_DIR, DATA_RAW_DIR, FRED_BRENT_URL

LOGGER = logging.getLogger(__name__)
REQUIRED_BASELINE_COLUMNS = {
    "country", "base_fbep", "hormuz_share", "red_sea_share", "other_bypass_share",
    "expenditure_bn_gdp", "nonoil_revenue_bn_gdp", "net_oil_funding_need_bn",
    "net_fiscal_barrels_bopd", "gdp_bn", "debt_gdp_pct", "rating_moodys",
    "rating_implied", "spread_mid_bps", "spread_low_bps", "spread_high_bps",
    "nonoil_gdp_share", "buffer_tier", "import_cover_months", "stance",
    "off_budget_pif_capex_bn", "all_in_fbep", "source_notes",
}


def fetch_live_brent(refresh: bool = False) -> tuple[pd.Series, dict[str, float | str], pd.DataFrame]:
    """Fetch/cache DCOILBRENTEU and return Brent observations plus market summary."""
    cache_path = DATA_RAW_DIR / "brent_spot_fred.csv"
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    payload: bytes | None = None

    if refresh or not cache_path.exists():
        session = requests.Session()
        session.headers.update({"User-Agent": "gcc-fiscal-breakeven-research/1.0"})
        for attempt in range(3):
            try:
                response = session.get(FRED_BRENT_URL, timeout=(10, 60))
                if response.status_code in {403, 429, 500, 502, 503, 504}:
                    LOGGER.warning("FRED Brent returned HTTP %s; attempt %d/3", response.status_code, attempt + 1)
                    time.sleep(0.75 * (attempt + 1))
                    continue
                response.raise_for_status()
                payload = response.content
                cache_path.write_bytes(payload)
                LOGGER.info("Downloaded Brent cache to %s", cache_path)
                break
            except requests.RequestException as exc:
                LOGGER.warning("FRED Brent download failed: %s", exc)
                time.sleep(0.75 * (attempt + 1))

    if payload is None:
        if not cache_path.exists():
            raise FileNotFoundError(
                f"Live FRED Brent is unavailable and no cache exists at {cache_path}."
            )
        LOGGER.info("Using cached FRED Brent CSV: %s", cache_path)
        payload = cache_path.read_bytes()

    frame = pd.read_csv(__import__('io').BytesIO(payload))
    date_col = next((column for column in ("observation_date", "DATE", "date") if column in frame.columns), None)
    if date_col is None:
        raise ValueError(f"Brent CSV has no recognized date column: {list(frame.columns)}")
    value_col = "DCOILBRENTEU" if "DCOILBRENTEU" in frame.columns else [c for c in frame.columns if c != date_col][0]
    dates = pd.to_datetime(frame[date_col], errors="coerce")
    values = pd.to_numeric(frame[value_col].replace(".", np.nan), errors="coerce")
    brent = pd.Series(values.to_numpy(), index=dates, name="brent_spot").dropna().sort_index()
    brent = brent.loc[brent.index <= pd.Timestamp.today().normalize()]
    brent = brent.loc[~brent.index.duplicated(keep="last")]
    if brent.empty:
        raise ValueError("No dated Brent observations available from FRED/cache")

    latest_date = brent.index[-1]
    latest = float(brent.iloc[-1])
    avg30 = float(brent.tail(30).mean())
    avg90 = float(brent.tail(90).mean())
    one_year = brent.loc[brent.index >= latest_date - pd.Timedelta(days=365)]
    log_returns = np.log(one_year.clip(lower=0.01)).diff().dropna()
    annualized_vol = float(log_returns.std(ddof=1) * np.sqrt(52)) if len(log_returns) > 2 else 0.30

    summary: dict[str, float | str] = {
        "latest_brent": latest,
        "latest_date": latest_date.strftime("%Y-%m-%d"),
        "avg30_brent": avg30,
        "avg90_brent": avg90,
        "annualized_log_vol": annualized_vol,
    }
    DATA_PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    brent.to_csv(DATA_PROCESSED_DIR / "brent_spot_daily_clean.csv", index_label="date")
    return brent, summary, frame


def load_gcc_baseline(path: Path | None = None) -> pd.DataFrame:
    """Load and validate the calibrated public 2026 GCC baseline."""
    baseline_path = path or DATA_RAW_DIR / "gcc_sovereign_baseline_2026.csv"
    if not baseline_path.exists():
        raise FileNotFoundError(f"Missing GCC baseline: {baseline_path}")
    baseline = pd.read_csv(baseline_path)
    missing = REQUIRED_BASELINE_COLUMNS.difference(baseline.columns)
    if missing:
        raise ValueError(f"GCC baseline missing columns: {sorted(missing)}")
    numeric_columns = [
        "base_fbep", "hormuz_share", "red_sea_share", "other_bypass_share",
        "expenditure_bn_gdp", "nonoil_revenue_bn_gdp", "net_oil_funding_need_bn",
        "net_fiscal_barrels_bopd", "gdp_bn", "debt_gdp_pct", "spread_mid_bps",
        "spread_low_bps", "spread_high_bps", "nonoil_gdp_share", "import_cover_months",
        "off_budget_pif_capex_bn", "all_in_fbep",
    ]
    for column in numeric_columns:
        baseline[column] = pd.to_numeric(baseline[column], errors="coerce")
    if baseline[numeric_columns].isna().any().any():
        raise ValueError("GCC baseline contains non-numeric values in required numeric columns")
    if set(baseline["country"]) != {"UAE", "Oman", "Qatar", "Saudi Arabia", "Kuwait", "Bahrain"}:
        raise ValueError("GCC baseline must contain exactly the six requested sovereigns")
    if not ((baseline["hormuz_share"] + baseline["red_sea_share"] + baseline["other_bypass_share"] - 1.0).abs() < 1e-6).all():
        raise ValueError("Country routing shares must sum to 100%")
    if (baseline["debt_gdp_pct"] < 0).any() or (baseline["gdp_bn"] <= 0).any():
        raise ValueError("Debt/GDP and GDP values must be valid")
    return baseline.set_index("country")


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch or validate GCC fiscal model inputs")
    parser.add_argument("--refresh", action="store_true", help="Force a live Brent refresh")
    args = parser.parse_args()
    brent, summary, _ = fetch_live_brent(refresh=args.refresh)
    baseline = load_gcc_baseline()
    print(summary)
    print(f"Brent observations: {len(brent)}; sovereigns: {len(baseline)}")


if __name__ == "__main__":
    main()
