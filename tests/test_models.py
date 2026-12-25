"""Regression tests for GCC fiscal breakeven, Monte Carlo, and workbook outputs."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from openpyxl import load_workbook
from openpyxl.formula import Tokenizer
from openpyxl.utils import get_column_letter

from src.data_loader import load_gcc_baseline
from src.fbep_engine import effective_fbep, saudi_worked_examples
from src.chokepoint_model import shocked_country
from src.monte_carlo import generate_correlated_scenarios, run_monte_carlo


def test_saudi_exact_worked_example():
    worked = saudi_worked_examples()
    assert abs(worked["fbep_0pct"] - 90.7) < 1e-6
    assert abs(worked["fbep_20pct"] - 113.4) < 0.05
    assert abs(worked["fbep_30pct"] - 129.6) < 0.05
    assert abs(worked["balance_20pct_brl"] - (-51.2)) < 0.2
    assert abs(worked["balance_20pct_gdp"] - (-3.9)) < 0.1


def test_nonlinear_fbep_identity():
    baseline = load_gcc_baseline()
    row = baseline.loc["UAE"]
    base = effective_fbep(row, curtailment_pct=0.0)
    cut = effective_fbep(row, curtailment_pct=0.30)
    assert cut > base
    assert abs(cut * (1.0 - 0.30) - base) < 1e-6


def test_chokepoint_bounds_and_routing():
    baseline = load_gcc_baseline()
    for country in ("UAE", "Oman", "Saudi Arabia", "Bahrain"):
        row = baseline.loc[country]
        shock = shocked_country(country, row, brent=110.0, hormuz_disruption=0.50, red_sea_disruption=0.45, freight_haircut=6.5)
        assert 0.0 <= shock["Effective Export Curtailment"] <= 0.85
        assert np.isfinite(shock["Effective FBEP"])
        assert np.isfinite(shock["Fiscal Balance % GDP"])


def test_monte_carlo_seed_determinism_and_probabilities():
    baseline = load_gcc_baseline()
    first, _, _ = run_monte_carlo(baseline, n_simulations=5000, seed=42, brent_vol=0.25)
    second, _, _ = run_monte_carlo(baseline, n_simulations=5000, seed=42, brent_vol=0.25)
    pd.testing.assert_frame_equal(first, second)
    probability_columns = ["Probability of Deficit (%)", "Probability Severe Deficit >5% GDP (%)", "Buffer Stress Probability (%)"]
    for column in probability_columns:
        values = first[column].to_numpy()
        assert np.isfinite(values).all()
        assert ((values >= 0.0) & (values <= 100.0)).all()


def test_monte_carlo_regime_switching_and_price_correlation():
    brent, hormuz, red_sea, freight = generate_correlated_scenarios(
        n_simulations=5000, seed=42, brent_vol=0.3156, correlation=0.50
    )
    active = (hormuz > 0.0) | (red_sea > 0.0)
    intensity = np.maximum(hormuz, red_sea)

    assert 0.35 <= active.mean() <= 0.41
    assert 0.59 <= ((hormuz == 0.0) & (red_sea == 0.0)).mean() <= 0.65
    assert np.corrcoef(brent, intensity)[0, 1] > 0.20
    high_brent = brent >= np.quantile(brent, 0.75)
    low_brent = brent <= np.quantile(brent, 0.25)
    assert active[high_brent].mean() > active[low_brent].mean()
    assert (freight >= 0.5).all()


def test_excel_tabs_and_live_formulas():
    path = __import__("config").REPORTS_DIR / "gcc_fbep_stress_model.xlsx"
    if not path.exists():
        pytest.skip("Run main.py to generate the Excel workbook")
    workbook = load_workbook(path, data_only=False)
    assert len(workbook.sheetnames) == 6
    expected = {"Control_Panel_&_Summary", "GCC_Baseline_Inputs", "Dynamic_FBEP_&_Chokepoint", "Saudi_Price_Volume_Matrix", "Monte_Carlo_2027_Risk", "Credit_Scorecard_&_Debt_Path"}
    assert set(workbook.sheetnames) == expected
    formula_cells = []
    for sheet in workbook.worksheets:
        for row in sheet.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    formula_cells.append((sheet, cell))
                    assert "#REF!" not in cell.value
                    assert Tokenizer(cell.value).items
                    assert cell.font.color is not None
                    assert cell.font.color.type == "rgb"
                    assert cell.font.color.rgb[-6:] in {"000000", "008000"}
                if isinstance(cell.value, str):
                    assert not any(error in cell.value for error in ("#REF!", "#DIV/0!", "#VALUE!", "#NAME?"))
    assert formula_cells

    control = workbook["Control_Panel_&_Summary"]
    assert control["B2"].font.color.rgb[-6:] == "0000FF"
    assert control["B12"].font.color.rgb[-6:] == "000000"
    assert control["B13"].font.color.rgb[-6:] == "008000"
    dynamic = workbook["Dynamic_FBEP_&_Chokepoint"]
    baseline = workbook["GCC_Baseline_Inputs"]
    baseline_columns = {cell.value: cell.column for cell in baseline[1]}
    assert "'Control_Panel_&_Summary'!B3" in dynamic["C2"].value
    assert f"'GCC_Baseline_Inputs'!{get_column_letter(baseline_columns['net_fiscal_barrels_bopd'])}2" in dynamic["D2"].value
    assert f"'GCC_Baseline_Inputs'!{get_column_letter(baseline_columns['gdp_bn'])}2" in dynamic["G2"].value
    assert "'Control_Panel_&_Summary'!B7" not in dynamic["D2"].value
    assert "'Control_Panel_&_Summary'!B7" in dynamic["D5"].value
    credit = workbook["Credit_Scorecard_&_Debt_Path"]
    assert "'Dynamic_FBEP_&_Chokepoint'!G2" in credit["E2"].value
    assert "'Control_Panel_&_Summary'!$B$2" in credit["G2"].value
    assert "'Control_Panel_&_Summary'!$B$8" in credit["G2"].value
    assert credit["G2"].font.color.rgb[-6:] == "000000"
    assert credit["H2"].font.color.rgb[-6:] == "008000"
