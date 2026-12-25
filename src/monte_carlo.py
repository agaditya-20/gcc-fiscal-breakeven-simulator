"""Correlated 2027 GCC fiscal risk Monte Carlo engine."""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd
from scipy.stats import beta, norm

from config import EIA_2027_BRENT_MEAN, N_SIMULATIONS, RANDOM_SEED
from src.fbep_engine import effective_fbep, realized_netback

LOGGER = logging.getLogger(__name__)

_ELEVATED_REGIME_PROBABILITY = 0.38
_ROUTE_SEVERITY_CORRELATION = 0.40
_ROUTE_CROSS_CORRELATION = 0.35


def generate_correlated_scenarios(
    n_simulations: int = N_SIMULATIONS,
    seed: int = RANDOM_SEED,
    brent_mean: float = EIA_2027_BRENT_MEAN,
    brent_vol: float = 0.25,
    correlation: float = 0.50,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Generate Brent and regime-switching route shocks with a Gaussian copula.

    The Gaussian-copula correlation links Brent to a shared elevated-risk
    regime, active in 38% of draws. Route severities are correlated within
    that regime; normal/low-friction draws have no disruption haircut.
    """
    rng = np.random.default_rng(seed)
    correlation = float(np.clip(correlation, -0.95, 0.95))
    independent = rng.standard_normal((n_simulations, 4))
    regime_z = correlation * independent[:, 0] + np.sqrt(1.0 - correlation**2) * independent[:, 1]
    route_residual_scale = np.sqrt(1.0 - _ROUTE_SEVERITY_CORRELATION**2)
    hormuz_z = (
        _ROUTE_SEVERITY_CORRELATION * regime_z
        + route_residual_scale * independent[:, 2]
    )
    red_sea_residual = (
        _ROUTE_CROSS_CORRELATION * independent[:, 2]
        + np.sqrt(1.0 - _ROUTE_CROSS_CORRELATION**2) * independent[:, 3]
    )
    red_sea_z = (
        _ROUTE_SEVERITY_CORRELATION * regime_z
        + route_residual_scale * red_sea_residual
    )

    sigma = float(max(brent_vol, 0.05))
    log_mean = np.log(max(brent_mean, 1.0)) - 0.5 * sigma**2
    brent = np.exp(log_mean + sigma * independent[:, 0])

    elevated_regime = norm.cdf(regime_z) > 1.0 - _ELEVATED_REGIME_PROBABILITY
    hormuz = np.zeros(n_simulations)
    red_sea = np.zeros(n_simulations)
    hormuz[elevated_regime] = 0.70 * beta.ppf(
        norm.cdf(hormuz_z[elevated_regime]), 2.2, 2.8
    )
    red_sea[elevated_regime] = 0.70 * beta.ppf(
        norm.cdf(red_sea_z[elevated_regime]), 1.8, 3.0
    )

    intensity = np.maximum(hormuz, red_sea)
    freight = 0.50 + 6.50 * np.clip(intensity / 0.70, 0.0, 1.0)
    return brent, hormuz, red_sea, freight


def run_monte_carlo(
    baseline: pd.DataFrame,
    brent_mean: float = EIA_2027_BRENT_MEAN,
    brent_vol: float = 0.30,
    correlation: float = 0.50,
    n_simulations: int = N_SIMULATIONS,
    seed: int = RANDOM_SEED,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Run 5,000 correlated 2027 draws and summarize six states plus Saudi All-In PIF."""
    brent, hormuz, red_sea, freight = generate_correlated_scenarios(
        n_simulations=n_simulations,
        seed=seed,
        brent_mean=brent_mean,
        brent_vol=brent_vol,
        correlation=correlation,
    )
    intensity = np.maximum(hormuz, red_sea)
    non_oil_drag = 0.15 * np.clip(intensity / 0.70, 0.0, 1.0)

    draw_rows = []
    summary_rows = []

    states = [(country, row, False) for country, row in baseline.iterrows()]
    saudi_row = baseline.loc["Saudi Arabia"]
    states.append(("Saudi Arabia All-In PIF", saudi_row, True))

    for label, row, all_in in states:
        country = "Saudi Arabia" if label == "Saudi Arabia All-In PIF" else label
        curtailment = (
            float(row["hormuz_share"]) * hormuz
            + float(row["red_sea_share"]) * red_sea
        )
        curtailment = np.clip(curtailment, 0.0, 0.85)

        off_budget = 61.0 if all_in else 0.0
        fbep_draws = np.empty(n_simulations)
        balance_draws = np.empty(n_simulations)
        for index in range(n_simulations):
            fbep_draws[index] = effective_fbep(
                row,
                off_budget_pif_capex=off_budget,
                non_oil_drag=float(non_oil_drag[index]),
                curtailment_pct=float(curtailment[index]),
            )
            netback = realized_netback(float(brent[index]), float(freight[index]), 0.0)
            effective_barrels = float(row["net_fiscal_barrels_bopd"]) * (1.0 - curtailment[index])
            balance_draws[index] = (netback - fbep_draws[index]) * effective_barrels * 365.0 / 1e9

        balance_gdp = balance_draws / float(row["gdp_bn"]) * 100.0
        loss_draws = -balance_gdp
        deficit = balance_gdp < 0.0
        severe = balance_gdp < -5.0
        positive_loss = loss_draws[loss_draws > 0.0]
        financing_vaR95_gdp = float(np.quantile(loss_draws, 0.95))
        financing_vaR95_bn = float(financing_vaR95_gdp * float(row["gdp_bn"]) / 100.0)

        import_cover = float(row["import_cover_months"])
        tier = str(row["buffer_tier"])
        under_three_month_cover = import_cover - np.maximum(0.0, -balance_draws) / max(float(row["gdp_bn"]), 1.0) * 12.0
        requires_debt = (balance_gdp < -5.0) & (under_three_month_cover < 3.0)
        tight_buffer = ("Tight" in tier or "Medium" in tier)
        buffer_stress = under_three_month_cover < 3.0
        if tight_buffer:
            buffer_stress = buffer_stress | ((balance_gdp < -5.0) & (deficit))
        else:
            buffer_stress = under_three_month_cover < 3.0

        summary_rows.append({
            "Sovereign": label,
            "Median FBEP ($/bbl)": float(np.quantile(fbep_draws, 0.50)),
            "95th Percentile FBEP ($/bbl)": float(np.quantile(fbep_draws, 0.95)),
            "Probability of Deficit (%)": float(deficit.mean() * 100.0),
            "Probability Severe Deficit >5% GDP (%)": float(severe.mean() * 100.0),
            "Expected Fiscal Balance (% GDP)": float(balance_gdp.mean()),
            "Expected Fiscal Balance ($Bn)": float(balance_draws.mean()),
            "Fiscal VaR95 ($Bn)": financing_vaR95_bn,
            "Fiscal VaR95 (% GDP)": financing_vaR95_gdp,
            "Buffer Stress Probability (%)": float(buffer_stress.mean() * 100.0),
        })

        for index in range(n_simulations):
            draw_rows.append({
                "Sovereign": label,
                "Draw": index,
                "Brent Price": float(brent[index]),
                "Hormuz Disruption": float(hormuz[index]),
                "Red Sea Disruption": float(red_sea[index]),
                "Disruption Intensity": float(intensity[index]),
                "Freight Haircut": float(freight[index]),
                "Effective FBEP": float(fbep_draws[index]),
                "Fiscal Balance % GDP": float(balance_gdp[index]),
                "Fiscal Balance $Bn": float(balance_draws[index]),
            })

    summary = pd.DataFrame(summary_rows)
    draws = pd.DataFrame(draw_rows)
    draws_long = draws.copy()

    if summary["Probability of Deficit (%)"].isna().any():
        raise ValueError("Monte Carlo deficit probabilities contain NaN")
    LOGGER.info("Completed %d correlated 2027 draws for %d sovereign views", n_simulations, len(states))
    return summary, draws, draws_long
