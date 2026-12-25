"""Dual Hormuz/Red Sea chokepoint translator and institutional scenarios."""

from __future__ import annotations

import pandas as pd

from src.fbep_engine import effective_fbep, realized_netback


SCENARIOS: dict[str, dict[str, float]] = {
    "Baseline Uninterrupted": {"brent": 86.0, "hormuz": 0.0, "red_sea": 0.0, "freight": 0.0, "nonoil_drag": 0.0},
    "Moderate Hormuz Friction": {"brent": 95.0, "hormuz": 0.25, "red_sea": 0.15, "freight": 3.5, "nonoil_drag": 0.03},
    "Severe Dual-Chokepoint Shock": {"brent": 110.0, "hormuz": 0.50, "red_sea": 0.45, "freight": 6.5, "nonoil_drag": 0.06},
    "2027 Lower-Oil Normalization": {"brent": 86.0, "hormuz": 0.10, "red_sea": 0.10, "freight": 1.0, "nonoil_drag": 0.0},
}


def shocked_country(
    country: str,
    row: pd.Series,
    brent: float,
    hormuz_disruption: float,
    red_sea_disruption: float,
    freight_haircut: float = 0.0,
    non_oil_drag: float = 0.0,
    grade_discount: float = 0.0,
    saudi_all_in_pif: bool = False,
) -> dict[str, float | str]:
    """Translate two chokepoint dials into effective curtailment and fiscal stress."""
    hormuz_disruption = max(0.0, min(0.70, float(hormuz_disruption)))
    red_sea_disruption = max(0.0, min(0.70, float(red_sea_disruption)))
    freight_haircut = max(0.0, min(10.0, float(freight_haircut)))
    non_oil_drag = max(0.0, min(0.15, float(non_oil_drag)))

    curtailment = (
        float(row["hormuz_share"]) * hormuz_disruption
        + float(row["red_sea_share"]) * red_sea_disruption
    )
    curtailment = max(0.0, min(0.85, curtailment))

    off_budget = float(row["off_budget_pif_capex_bn"] if saudi_all_in_pif else 0.0)
    fbep = effective_fbep(
        row,
        off_budget_pif_capex=off_budget,
        non_oil_drag=non_oil_drag,
        curtailment_pct=curtailment,
    )
    if saudi_all_in_pif and country == "Saudi Arabia":
        fbep = effective_fbep(row, off_budget_pif_capex=61.0, non_oil_drag=non_oil_drag, curtailment_pct=curtailment)

    netback = realized_netback(brent, freight_haircut, grade_discount)
    effective_barrels_bopd = float(row["net_fiscal_barrels_bopd"])
    effective_barrels_bopd *= 1.0 - curtailment
    balance_bn = (netback - fbep) * effective_barrels_bopd * 365.0 / 1e9
    balance_gdp = balance_bn / float(row["gdp_bn"]) * 100.0

    return {
        "Country": country,
        "Brent": float(brent),
        "Effective Export Curtailment": curtailment,
        "Effective FBEP": float(fbep),
        "Realized Netback": float(netback),
        "Fiscal Balance $Bn": float(balance_bn),
        "Fiscal Balance % GDP": float(balance_gdp),
        "FBEP Gap vs Brent": float(fbep - brent),
    }


def scenario_table(baseline: pd.DataFrame, live_brent: float, saudi_all_in_pif: bool = False) -> dict[str, pd.DataFrame]:
    """Generate tables for all four named institutional scenarios."""
    tables: dict[str, pd.DataFrame] = {}
    for name, scenario in SCENARIOS.items():
        brent = live_brent if name == "Baseline Uninterrupted" else float(scenario["brent"])
        rows = []
        for country, row in baseline.iterrows():
            rows.append(shocked_country(
                country,
                row,
                brent=brent,
                hormuz_disruption=scenario["hormuz"],
                red_sea_disruption=scenario["red_sea"],
                freight_haircut=scenario["freight"],
                non_oil_drag=scenario["nonoil_drag"],
                saudi_all_in_pif=saudi_all_in_pif,
            ))
        tables[name] = pd.DataFrame(rows)
    return tables
