"""Sovereign debt stress paths and 0-100 fiscal resilience scorecard."""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import linregress

from src.chokepoint_model import shocked_country


def debt_stress_trajectories(baseline: pd.DataFrame) -> pd.DataFrame:
    """Create 2025A-2027E debt/GDP under base, shock, and $75 oil retrenchment."""
    rows = []
    for country, row in baseline.iterrows():
        debt2026 = float(row["debt_gdp_pct"])
        debt2025 = debt2026 - (1.5 if country in {"UAE", "Qatar", "Kuwait"} else 2.0)

        base = shocked_country(country, row, brent=86.0, hormuz_disruption=0.10, red_sea_disruption=0.10, freight_haircut=1.0)
        shock = shocked_country(country, row, brent=110.0, hormuz_disruption=0.50, red_sea_disruption=0.45, freight_haircut=6.5, non_oil_drag=0.06)
        retrench = shocked_country(country, row, brent=75.0, hormuz_disruption=0.10, red_sea_disruption=0.10, freight_haircut=1.0)

        tier = str(row["buffer_tier"])
        if "Very High" in tier or "High" in tier:
            swf_drawdown_share = 0.70
        elif "Medium" in tier:
            swf_drawdown_share = 0.50
        else:
            swf_drawdown_share = 0.05

        def debt2027(scenario: dict) -> float:
            balance_pct = float(scenario["Fiscal Balance % GDP"])
            debt_issued = min(20.0, max(-10.0, -balance_pct) * (1.0 - swf_drawdown_share))
            return debt2026 + debt_issued

        rows.append({
            "Country": country,
            "Debt/GDP 2025A": debt2025,
            "Debt/GDP 2026E": debt2026,
            "Debt/GDP 2027E Base": debt2027(base),
            "Debt/GDP 2027E Shock": debt2027(shock),
            "Debt/GDP 2027E Retrenchment": debt2027(retrench),
            "SWF Drawdown Share": swf_drawdown_share,
        })
    return pd.DataFrame(rows)


def resilience_scorecard(
    baseline: pd.DataFrame,
    live_brent: float,
    weights: dict[str, float] | None = None,
) -> pd.DataFrame:
    """Calculate 0-100 4-pillar fiscal resilience and spread alignment."""
    weights = weights or {
        "routing": 0.30,
        "fbep_cushion": 0.25,
        "balance_sheet": 0.30,
        "diversification": 0.15,
    }
    if abs(sum(weights.values()) - 1.0) > 1e-6:
        raise ValueError("Resilience score weights must sum to 100%")

    rows = []
    for country, row in baseline.iterrows():
        routing_independence = float(row["other_bypass_share"])
        fbep_cushion = np.clip((live_brent - float(row["base_fbep"])) / 30.0, -1.0, 1.0)
        cushion_component = (fbep_cushion + 1.0) / 2.0
        debt_component = np.clip((180.0 - float(row["debt_gdp_pct"])) / 150.0, 0.0, 1.0)
        tier = str(row["buffer_tier"])
        swf_component = 1.0 if "Very High" in tier or "High" in tier else (0.65 if "Medium" in tier else 0.35)
        balance_sheet_component = 0.55 * debt_component + 0.45 * swf_component
        diversification_component = float(row["nonoil_gdp_share"]) / 100.0

        score = 100.0 * (
            weights["routing"] * routing_independence
            + weights["fbep_cushion"] * cushion_component
            + weights["balance_sheet"] * balance_sheet_component
            + weights["diversification"] * np.clip(diversification_component, 0.0, 1.0)
        )

        spread = float(row["spread_mid_bps"])
        rows.append({
            "Country": country,
            "Routing Independence": routing_independence,
            "FBEP Cushion Component": cushion_component,
            "Balance-Sheet/SWF Component": balance_sheet_component,
            "Non-Oil Diversification": diversification_component,
            "Resilience Score": score,
            "Indicative USD Spread bps": spread,
            "Spread Range Low": float(row["spread_low_bps"]),
            "Spread Range High": float(row["spread_high_bps"]),
            "Stance": str(row["stance"]),
        })

    frame = pd.DataFrame(rows)
    regression = linregress(frame["Resilience Score"], frame["Indicative USD Spread bps"])
    frame["Fair-Value Spread bps"] = regression.intercept + regression.slope * frame["Resilience Score"]
    frame["Spread vs Fair bps"] = frame["Indicative USD Spread bps"] - frame["Fair-Value Spread bps"]

    def classify_positioning(resilience: float, spread_vs_fair: float) -> tuple[str, str]:
        if resilience < 35.0:
            return "Underweight (Tight Buffer / Fragile)", "Underweight"
        if spread_vs_fair >= 15.0:
            return "Overweight (Cheap / Wide vs. Fair)", "Overweight"
        if abs(spread_vs_fair) < 15.0 and resilience >= 75.0:
            return "Core Overweight (Near Fair)", "Overweight"
        if spread_vs_fair <= -15.0:
            return "Neutral / Selective (Tight vs. Fair)", "Neutral / Selective"
        return "Neutral / Selective (Near Fair)", "Neutral / Selective"

    positioning = [
        classify_positioning(float(resilience), float(spread))
        for resilience, spread in zip(frame["Resilience Score"], frame["Spread vs Fair bps"])
    ]
    frame["Positioning"] = [label for label, _ in positioning]
    frame["Positioning Category"] = [category for _, category in positioning]
    frame.attrs["ols_slope"] = float(regression.slope)
    frame.attrs["ols_intercept"] = float(regression.intercept)
    frame.attrs["ols_r_squared"] = float(regression.rvalue**2)
    return frame


def run_credit_scorecard(baseline: pd.DataFrame, live_brent: float) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return debt trajectories and spread-aligned resilience scorecard."""
    debt = debt_stress_trajectories(baseline)
    scorecard = resilience_scorecard(baseline, live_brent)
    return debt, scorecard
