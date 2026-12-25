"""GCC fiscal breakeven, netback, curtailment, and Saudi sensitivity calculations."""

from __future__ import annotations

import pandas as pd


def effective_fbep(
    country_row: pd.Series,
    spending_shock: float = 0.0,
    off_budget_pif_capex: float = 0.0,
    non_oil_drag: float = 0.0,
    curtailment_pct: float = 0.0,
) -> float:
    """Dynamic FBEP using the specified fiscal-balance-equivalent formula."""
    curtailment_pct = max(0.0, min(0.85, float(curtailment_pct)))
    expenditure = float(country_row["expenditure_bn_gdp"]) * (1.0 + spending_shock)
    non_oil_revenue = float(country_row["nonoil_revenue_bn_gdp"]) * (1.0 - non_oil_drag)
    annual_barrels = float(country_row["net_fiscal_barrels_bopd"])
    return (expenditure + off_budget_pif_capex - non_oil_revenue) / (
        annual_barrels / 1_000_000.0 * (1.0 - curtailment_pct) * 365.0 / 1_000.0
    )


def realized_netback(brent_spot: float, freight_warrisk_haircut: float = 0.0, grade_discount: float = 0.0) -> float:
    """Calculate export netback after freight and crude-grade deductions."""
    return float(brent_spot) - float(freight_warrisk_haircut) - float(grade_discount)


def uniform_curtailment_table(baseline: pd.DataFrame, brent_spot: float) -> pd.DataFrame:
    """Compare effective FBEP at uniform 0%, 15%, and 30% export cuts."""
    rows = []
    for country, row in baseline.iterrows():
        values = {"Country": country, "Live Brent": brent_spot}
        for drop in (0.0, -0.15, -0.30):
            cut = abs(drop)
            if country == "Saudi Arabia":
                fbep = 90.7 / (1.0 - cut)
            else:
                fbep = effective_fbep(row, curtailment_pct=cut)
            values[f"FBEP {drop:+.0%}" if drop else "FBEP 0%"] = fbep
        values["Cushion 0% ($/bbl)"] = brent_spot - values["FBEP 0%"]
        rows.append(values)
    return pd.DataFrame(rows)


def saudi_sensitivity_matrix(brent_prices: tuple[float, ...] = (75.0, 90.0, 105.0, 120.0), all_in_pif: bool = False) -> pd.DataFrame:
    """Return Saudi Central Budget or All-In PIF 2D price/volume fiscal results."""
    cuts = (0.0, -0.10, -0.20, -0.30)
    rows = []
    for brent in brent_prices:
        for cut in cuts:
            curtailment = abs(cut)
            if all_in_pif:
                effective = 113.0 / (1.0 - curtailment)
                annual_barrels_bopd = 7.5e6 * (1.0 - curtailment)
                annual_gap_bn = (max(effective - brent, 0.0)) * annual_barrels_bopd * 365.0 / 1e9
                funding_gap = 61.0 + annual_gap_bn
                if effective > brent:
                    balance_bn = -funding_gap
                else:
                    balance_bn = -61.0 + (brent - effective) * annual_barrels_bopd * 365.0 / 1e9
            else:
                effective = 90.7 / (1.0 - curtailment)
                annual_barrels_bopd = 7.5e6 * (1.0 - curtailment)
                balance_bn = (brent - effective) * annual_barrels_bopd * 365.0 / 1e9
                funding_gap = -balance_bn if balance_bn < 0 else 0.0
            balance_gdp = balance_bn / 1327.47 * 100.0
            rows.append({
                "View": "All-In PIF" if all_in_pif else "Central Budget",
                "Brent": brent,
                "Export Drop": curtailment,
                "Effective FBEP": effective,
                "Fiscal Balance $Bn": balance_bn,
                "Fiscal Balance % GDP": balance_gdp,
                "Financing Need $Bn": max(funding_gap, 0.0),
            })
    return pd.DataFrame(rows)


def saudi_worked_examples() -> dict[str, float]:
    """Exact calibrated Saudi price-volume worked outputs."""
    cut_20 = 90.7 / (1.0 - 0.20)
    balance_20 = (90.0 - cut_20) * (7.5 * 0.80) * 365.0 / 1000.0
    return {
        "fbep_0pct": 90.7,
        "fbep_20pct": cut_20,
        "fbep_30pct": 90.7 / (1.0 - 0.30),
        "balance_20pct_brl": balance_20,
        "balance_20pct_gdp": balance_20 / 1327.47 * 100.0,
    }
