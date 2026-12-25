"""Regression tests for GCC fiscal breakeven, Monte Carlo, and workbook outputs."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from openpyxl import load_workbook
from openpyxl.formula import Tokenizer
from openpyxl.comments import Comment
from openpyxl.utils import get_column_letter

from src.data_loader import load_gcc_baseline
from src.fbep_engine import effective_fbep, saudi_sensitivity_matrix, saudi_worked_examples
from src.chokepoint_model import shocked_country
from src.credit_scorecard import resilience_scorecard
from src.monte_carlo import generate_correlated_scenarios, run_monte_carlo


def test_credit_positioning_uses_wide_tight_and_fragility_correctly():
    scorecard = resilience_scorecard(load_gcc_baseline(), live_brent=93.05).set_index("Country")
    expected = {
        "Oman": ("Overweight (Cheap / Wide vs. Fair)", "Overweight"),
        "UAE": ("Core Overweight (Near Fair)", "Overweight"),
        "Qatar": ("Neutral / Selective (Tight vs. Fair)", "Neutral / Selective"),
        "Saudi Arabia": ("Neutral / Selective (Tight vs. Fair)", "Neutral / Selective"),
        "Kuwait": ("Neutral / Selective (Tight vs. Fair)", "Neutral / Selective"),
        "Bahrain": ("Underweight (Tight Buffer / Fragile)", "Underweight"),
    }
    for country, (position, category) in expected.items():
        assert scorecard.loc[country, "Positioning"] == position
        assert scorecard.loc[country, "Positioning Category"] == category


def test_saudi_all_in_pif_sensitivity_includes_capex_once():
    matrix = saudi_sensitivity_matrix(all_in_pif=True)
    at_zero_drop = matrix.loc[matrix["Export Drop"] == 0.0].set_index("Brent")
    assert at_zero_drop.loc[75.0, "Fiscal Balance $Bn"] == pytest.approx(-103.9, abs=0.1)
    assert at_zero_drop.loc[90.0, "Fiscal Balance $Bn"] == pytest.approx(-62.9, abs=0.1)
    assert at_zero_drop.loc[105.0, "Fiscal Balance $Bn"] == pytest.approx(-21.8, abs=0.1)
    assert at_zero_drop.loc[120.0, "Fiscal Balance $Bn"] == pytest.approx(19.2, abs=0.1)
    assert at_zero_drop.loc[75.0, "Fiscal Balance % GDP"] == pytest.approx(-7.8, abs=0.1)
    assert at_zero_drop.loc[120.0, "Fiscal Balance % GDP"] == pytest.approx(1.4, abs=0.1)

    baseline = load_gcc_baseline()
    central = shocked_country(
        "Saudi Arabia", baseline.loc["Saudi Arabia"], 120.0, 0.0, 0.0
    )
    all_in = shocked_country(
        "Saudi Arabia", baseline.loc["Saudi Arabia"], 120.0, 0.0, 0.0,
        saudi_all_in_pif=True,
    )
    assert central["Fiscal Balance $Bn"] - all_in["Fiscal Balance $Bn"] == pytest.approx(61.0)
    non_saudi = shocked_country(
        "UAE", baseline.loc["UAE"], 120.0, 0.0, 0.0, saudi_all_in_pif=True
    )
    non_saudi_without_toggle = shocked_country(
        "UAE", baseline.loc["UAE"], 120.0, 0.0, 0.0, saudi_all_in_pif=False
    )
    assert non_saudi["Fiscal Balance $Bn"] == pytest.approx(non_saudi_without_toggle["Fiscal Balance $Bn"])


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
    expected_existing = [
        "Control_Panel_&_Summary",
        "GCC_Baseline_Inputs",
        "Dynamic_FBEP_&_Chokepoint",
        "Saudi_Price_Volume_Matrix",
        "Monte_Carlo_2027_Risk",
        "Credit_Scorecard_&_Debt_Path",
    ]
    assert workbook.sheetnames == [*expected_existing, "Source_Directory"]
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
    assert len(formula_cells) == 235

    control = workbook["Control_Panel_&_Summary"]
    assert control["B2"].font.color.rgb[-6:] == "0000FF"
    assert control["B12"].font.color.rgb[-6:] == "000000"
    assert control.max_row == 20
    assert control["A15"].value == "='Dynamic_FBEP_&_Chokepoint'!A2"
    assert control["A15"].font.color.rgb[-6:] == "008000"
    assert control["G20"].value == "='Credit_Scorecard_&_Debt_Path'!H7"
    dynamic = workbook["Dynamic_FBEP_&_Chokepoint"]
    baseline = workbook["GCC_Baseline_Inputs"]
    baseline_columns = {cell.value: cell.column for cell in baseline[1]}
    assert "'Control_Panel_&_Summary'!B3" in dynamic["C2"].value
    assert f"'GCC_Baseline_Inputs'!{get_column_letter(baseline_columns['net_fiscal_barrels_bopd'])}2" in dynamic["D2"].value
    assert f"'GCC_Baseline_Inputs'!{get_column_letter(baseline_columns['gdp_bn'])}2" in dynamic["G2"].value
    assert "'Control_Panel_&_Summary'!B7" not in dynamic["D2"].value
    assert "'Control_Panel_&_Summary'!B7" in dynamic["D5"].value
    pif_column = get_column_letter(baseline_columns["off_budget_pif_capex_bn"])
    assert f"'GCC_Baseline_Inputs'!{pif_column}5" in dynamic["D5"].value
    credit = workbook["Credit_Scorecard_&_Debt_Path"]
    assert "'Dynamic_FBEP_&_Chokepoint'!G2" in credit["E2"].value
    assert "'Control_Panel_&_Summary'!$B$2" in credit["G2"].value
    assert "'Control_Panel_&_Summary'!$B$8" in credit["G2"].value
    assert credit["G2"].font.color.rgb[-6:] == "000000"
    assert credit["H2"].font.color.rgb[-6:] == "008000"

    saudi = workbook["Saudi_Price_Volume_Matrix"]
    assert saudi.max_row == 33
    assert saudi["D2"].value.startswith("=")
    assert saudi["E2"].value.startswith("=")
    assert "'GCC_Baseline_Inputs'!" in saudi["D2"].value
    assert "'GCC_Baseline_Inputs'!" in saudi["F2"].value
    assert f"'GCC_Baseline_Inputs'!{pif_column}5" not in saudi["D2"].value
    assert saudi["A18"].value == "All-In PIF"
    assert saudi["D18"].value.count(f"'GCC_Baseline_Inputs'!{pif_column}5") == 1
    assert saudi["B2"].font.color.rgb[-6:] == "0000FF"
    assert saudi["C2"].font.color.rgb[-6:] == "0000FF"

    source_directory = workbook["Source_Directory"]
    expected_headers = [
        "Source ID",
        "Sheet Name",
        "Cell / Range",
        "Parameter / Metric",
        "Entry Type",
        "Primary Source & Publication",
        "Series / Document Ref",
        "Derivation & Audit Notes",
    ]
    assert [cell.value for cell in source_directory[1]] == expected_headers
    assert source_directory.max_row > 150
    source_ids = {
        source_directory.cell(row_index, 1).value
        for row_index in range(2, source_directory.max_row + 1)
    }
    assert all(
        all(source_directory.cell(row_index, column).value for column in range(1, 9))
        for row_index in range(2, source_directory.max_row + 1)
    )
    baseline_documented_cells = {
        source_directory.cell(row_index, 3).value
        for row_index in range(2, source_directory.max_row + 1)
        if source_directory.cell(row_index, 2).value == "GCC_Baseline_Inputs"
    }
    baseline_expected_cells = {
        baseline.cell(row_index, column).coordinate
        for row_index in range(2, 8)
        for column in range(1, 25)
    }
    assert baseline_expected_cells <= baseline_documented_cells
    assert any(
        source_directory.cell(row_index, 2).value == "Control_Panel_&_Summary"
        and source_directory.cell(row_index, 3).value == "A15:G20"
        for row_index in range(2, source_directory.max_row + 1)
    )
    assert all(isinstance(control.cell(row_index, 2).comment, Comment) for row_index in range(2, 12))
    assert all(
        isinstance(baseline.cell(row_index, column).comment, Comment)
        for row_index in range(2, 8)
        for column in range(2, 24)
    )
    for sheet_name in expected_existing[2:]:
        sheet = workbook[sheet_name]
        for header in sheet[1]:
            assert isinstance(header.comment, Comment)
            source_id = header.comment.text.splitlines()[0].removeprefix("Source ID: ")
            assert source_id in source_ids


def test_app_test_tables_have_valid_formatted_values():
    import json

    from streamlit.testing.v1 import AppTest

    app_test = AppTest.from_file("app.py", default_timeout=120).run()
    assert not app_test.exception
    assert len(app_test.dataframe) == 4
    assert app_test.selectbox[0].value == "Moderate Hormuz Friction"
    assert [slider.value for slider in app_test.slider[2:5]] == pytest.approx([95.0, 0.25, 0.15])
    assert set(app_test.dataframe[2].value["Positioning"]) >= {
        "Core Overweight (Near Fair)",
        "Overweight (Cheap / Wide vs. Fair)",
        "Neutral / Selective (Tight vs. Fair)",
        "Underweight (Tight Buffer / Fragile)",
    }

    tab2_chart = json.loads(app_test.get("plotly_chart")[1].proto.spec)
    tab2_bar = tab2_chart["data"][0]
    assert tab2_bar["texttemplate"] == "%{x:+.1f}%"
    assert tab2_bar["textposition"] == "outside"
    assert tab2_chart["layout"]["xaxis"]["range"][0] < -25.0
    assert tab2_chart["layout"]["xaxis"]["range"][1] > 15.0
    tab3_chart = json.loads(app_test.get("plotly_chart")[2].proto.spec)
    assert tab3_chart["layout"]["yaxis"]["range"] == [0, 112]
    tab4_spread_chart = json.loads(app_test.get("plotly_chart")[3].proto.spec)
    assert [trace["name"] for trace in tab4_spread_chart["data"]][-4:] == [
        "Overweight",
        "Neutral / Selective",
        "Underweight",
        "OLS fair value",
    ]
    for table in app_test.dataframe:
        displayed_values = table.proto.styler.display_values
        assert b".1f" not in displayed_values
        assert b"$.1f" not in displayed_values
        assert b"{:" not in displayed_values
