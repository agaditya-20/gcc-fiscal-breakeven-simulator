"""Run the complete GCC fiscal breakeven and sovereign credit stress pipeline."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import numpy as np
import pandas as pd

from config import EIA_2027_BRENT_MEAN, N_SIMULATIONS, RANDOM_SEED
from src.data_loader import fetch_live_brent, load_gcc_baseline
from src.chokepoint_model import scenario_table
from src.monte_carlo import run_monte_carlo
from src.credit_scorecard import run_credit_scorecard
from src.fbep_engine import saudi_sensitivity_matrix
from src.plotting import generate_all_charts
from src.reporting import export_excel_model

LOGGER = logging.getLogger(__name__)


def run_pipeline(refresh: bool = False) -> dict:
    """Execute data, scenarios, Monte Carlo, scorecard, charts, and Excel report."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    brent, brent_summary, _ = fetch_live_brent(refresh=refresh)
    baseline = load_gcc_baseline()

    scenarios = scenario_table(baseline, float(brent_summary["latest_brent"]), saudi_all_in_pif=False)
    severe = scenarios["Severe Dual-Chokepoint Shock"]

    mc_summary, mc_draws, _ = run_monte_carlo(
        baseline,
        brent_mean=EIA_2027_BRENT_MEAN,
        brent_vol=float(brent_summary["annualized_log_vol"]),
        correlation=0.50,
        n_simulations=N_SIMULATIONS,
        seed=RANDOM_SEED,
    )
    debt, scorecard = run_credit_scorecard(baseline, float(brent_summary["latest_brent"]))
    central_matrix = saudi_sensitivity_matrix(all_in_pif=False)
    all_in_matrix = saudi_sensitivity_matrix(all_in_pif=True)

    figures = generate_all_charts(
        baseline,
        brent_summary,
        central_matrix,
        all_in_matrix,
        severe,
        mc_summary,
        mc_draws,
        scorecard,
        debt,
    )
    report_path = export_excel_model(
        baseline,
        brent_summary,
        central_matrix,
        all_in_matrix,
        severe,
        mc_summary,
        debt,
        scorecard,
    )

    numeric_frames = [mc_summary, central_matrix, all_in_matrix, scorecard, debt]
    for frame in numeric_frames:
        numeric = frame.select_dtypes(include=[np.number])
        if numeric.isna().any().any() or np.isinf(numeric.to_numpy()).any():
            raise AssertionError("Pipeline produced NaN or infinite metrics")

    print("\nLive Brent")
    print(pd.DataFrame([brent_summary]).to_string(index=False))
    print("\n2027 Monte Carlo Fiscal Risk")
    print(mc_summary.to_string(index=False))
    print("\nSovereign Resilience and Spread Alignment")
    print(scorecard[["Country", "Resilience Score", "Indicative USD Spread bps", "Fair-Value Spread bps", "Spread vs Fair bps", "Positioning"]].to_string(index=False))
    print("\nGenerated assets")
    for path in [*figures, report_path]:
        LOGGER.info("Created %s", path)

    return {
        "brent": brent,
        "brent_summary": brent_summary,
        "baseline": baseline,
        "scenarios": scenarios,
        "mc_summary": mc_summary,
        "mc_draws": mc_draws,
        "debt": debt,
        "scorecard": scorecard,
        "central_matrix": central_matrix,
        "all_in_matrix": all_in_matrix,
        "figures": figures,
        "report_path": report_path,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="Force live FRED Brent refresh")
    args = parser.parse_args()
    run_pipeline(refresh=args.refresh)


if __name__ == "__main__":
    main()
