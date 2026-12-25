"""Formula-driven institutional Excel forecast and stress model."""

from __future__ import annotations

import logging
import re
from copy import copy
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from config import REPORTS_DIR

LOGGER = logging.getLogger(__name__)


def _style_sheet(sheet) -> None:
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="12324A")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    sheet.row_dimensions[1].height = 32
    for column in sheet.columns:
        values = [str(cell.value or "") for cell in column]
        width = min(max(max(map(len, values)) + 2, 12), 42)
        sheet.column_dimensions[get_column_letter(column[0].column)].width = width


def _write_dataframe(sheet, frame: pd.DataFrame, start_row: int = 1, start_col: int = 1) -> None:
    for column, name in enumerate(frame.columns, start=start_col):
        sheet.cell(start_row, column, name)
    for row_index, row in enumerate(frame.itertuples(index=False, name=None), start=start_row + 1):
        for column, value in enumerate(row, start=start_col):
            sheet.cell(row_index, column, None if pd.isna(value) else value)


def _number_format(header: str) -> str:
    label = header.lower()
    if label == "nonoil_gdp_share":
        return '0.0"%"'
    if "bps" in label:
        return '0.0 "bps"'
    if "$bn" in label or label.endswith("_bn") or "_bn_" in label:
        return '$#,##0.0;[Red]($#,##0.0)'
    if label.endswith("_pct") or "_gdp_pct" in label:
        return '0.0"%"'
    if any(term in label for term in ("curtailment", "disruption", "export drop", "share", "weight", "drag %")):
        return "0.0%"
    if any(term in label for term in ("probability", "% gdp", "debt/gdp", "fiscal balance %")):
        return '0.0"%"'
    if any(term in label for term in ("brent", "fbep", "netback", "$/bbl")):
        return "$0.00"
    return "0.0"


def _is_direct_cross_sheet_link(formula: str) -> bool:
    return re.fullmatch(r"='[^']+'!\$?[A-Z]+\$?\d+", formula) is not None


def export_excel_model(
    baseline: pd.DataFrame,
    brent_summary: dict,
    central_matrix: pd.DataFrame,
    all_in_matrix: pd.DataFrame,
    severe_table: pd.DataFrame,
    mc_summary: pd.DataFrame,
    debt: pd.DataFrame,
    scorecard: pd.DataFrame,
) -> Path:
    """Create the six-tab formula-driven GCC fiscal stress model."""
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    path = REPORTS_DIR / "gcc_fbep_stress_model.xlsx"
    workbook = Workbook()
    workbook.remove(workbook.active)

    control = workbook.create_sheet("Control_Panel_&_Summary")
    control.append(["Control_Panel_&_Summary", "Editable Value", "Formula / Use"])
    inputs = [
        ("Live Brent Spot", float(brent_summary["latest_brent"]), "FRED DCOILBRENTEU"),
        ("Hormuz Disruption %", 0.50, "Severe/default or user input"),
        ("Red Sea / Petroline Disruption %", 0.45, "Severe/default or user input"),
        ("War-Risk Freight Haircut $/bbl", 6.50, "0–10"),
        ("Non-Oil Revenue Drag %", 0.06, "0–15%"),
        ("Saudi PIF Capex Toggle", 0, "0 = Central, 1 = All-In PIF"),
        ("Export Routing Independence Weight", 0.30, "Scorecard weight"),
        ("FBEP Cushion Weight", 0.25, "Scorecard weight"),
        ("Balance-Sheet/SWF Weight", 0.30, "Scorecard weight"),
        ("Non-Oil Diversification Weight", 0.15, "Scorecard weight"),
    ]
    for name, value, use in inputs:
        control.append([name, value, use])
    control.append(["Scorecard Weight Sum", "=SUM(B8:B11)", "Must equal 100%"])
    control.append(["Executive Summary", None, "Live links to scenario and scorecard sheets"])
    control.append([
        "Country",
        "Effective Curtailment %",
        "Effective FBEP ($/bbl)",
        "Fiscal Balance ($Bn)",
        "Fiscal Balance (% GDP)",
        "Resilience Score",
        "Indicative Spread (bps)",
    ])

    baseline_sheet = workbook.create_sheet("GCC_Baseline_Inputs")
    baseline_export = baseline.reset_index()
    baseline_columns = {
        name: get_column_letter(index)
        for index, name in enumerate(baseline_export.columns, start=1)
    }
    _write_dataframe(baseline_sheet, baseline_export)

    dynamic = workbook.create_sheet("Dynamic_FBEP_&_Chokepoint")
    dynamic.append(["Country", "Live Brent", "Effective Curtailment", "Effective FBEP", "Realized Netback", "Fiscal Balance $Bn", "Fiscal Balance % GDP", "FBEP Cushion"])
    countries = list(baseline.index)
    for row_index, country in enumerate(countries, start=2):
        source_row = row_index
        ref = lambda name: f"'GCC_Baseline_Inputs'!{baseline_columns[name]}{source_row}"
        dynamic.cell(row_index, 1, country)
        dynamic.cell(row_index, 2, "='Control_Panel_&_Summary'!B2")
        dynamic.cell(row_index, 3, f"={ref('hormuz_share')}*'Control_Panel_&_Summary'!B3+{ref('red_sea_share')}*'Control_Panel_&_Summary'!B4")
        pif_capex = (
            f"IF('Control_Panel_&_Summary'!B7=1,{ref('off_budget_pif_capex_bn')},0)"
            if country == "Saudi Arabia"
            else "0"
        )
        dynamic.cell(row_index, 4, f"=({ref('expenditure_bn_gdp')}-({ref('nonoil_revenue_bn_gdp')}*(1-'Control_Panel_&_Summary'!B6))+{pif_capex})/({ref('net_fiscal_barrels_bopd')}*365/1000000000*(1-C{row_index}))")
        dynamic.cell(row_index, 5, f"=B{row_index}-'Control_Panel_&_Summary'!B5")
        dynamic.cell(row_index, 6, f"=(E{row_index}-D{row_index})*{ref('net_fiscal_barrels_bopd')}*(1-C{row_index})*365/1000000000")
        dynamic.cell(row_index, 7, f"=F{row_index}/{ref('gdp_bn')}*100")
        dynamic.cell(row_index, 8, f"=B{row_index}-D{row_index}")

    dynamic_rows = {country: index + 2 for index, country in enumerate(countries)}
    credit_rows = {str(row["Country"]): index + 2 for index, (_, row) in enumerate(debt.iterrows())}
    for country in countries:
        source_row = dynamic_rows[country]
        credit_row = credit_rows[country]
        control.append([
            f"='Dynamic_FBEP_&_Chokepoint'!A{source_row}",
            f"='Dynamic_FBEP_&_Chokepoint'!C{source_row}",
            f"='Dynamic_FBEP_&_Chokepoint'!D{source_row}",
            f"='Dynamic_FBEP_&_Chokepoint'!F{source_row}",
            f"='Dynamic_FBEP_&_Chokepoint'!G{source_row}",
            f"='Credit_Scorecard_&_Debt_Path'!G{credit_row}",
            f"='Credit_Scorecard_&_Debt_Path'!H{credit_row}",
        ])

    saudi_sheet = workbook.create_sheet("Saudi_Price_Volume_Matrix")
    saudi_sheet.append(["View", "Brent", "Export Drop", "Effective FBEP", "Fiscal Balance $Bn", "Fiscal Balance % GDP"])
    saudi_source_row = dynamic_rows["Saudi Arabia"]
    saudi_ref = lambda name: f"'GCC_Baseline_Inputs'!{baseline_columns[name]}{saudi_source_row}"
    scenario_inputs = []
    for frame in (central_matrix, all_in_matrix):
        for row in frame.itertuples(index=False):
            scenario_inputs.append((str(row[0]), float(row[1]), float(row[2])))
    for row_index, (view, brent, export_drop) in enumerate(scenario_inputs, start=2):
        saudi_sheet.cell(row_index, 1, view)
        saudi_sheet.cell(row_index, 2, brent)
        saudi_sheet.cell(row_index, 3, export_drop)
        pif_capex = f"+{saudi_ref('off_budget_pif_capex_bn')}" if view == "All-In PIF" else ""
        saudi_sheet.cell(
            row_index,
            4,
            f"=({saudi_ref('expenditure_bn_gdp')}-{saudi_ref('nonoil_revenue_bn_gdp')}{pif_capex})/"
            f"({saudi_ref('net_fiscal_barrels_bopd')}*(1-C{row_index})*365/1000000000)",
        )
        saudi_sheet.cell(
            row_index,
            5,
            f"=(B{row_index}-D{row_index})*{saudi_ref('net_fiscal_barrels_bopd')}*(1-C{row_index})*365/1000000000",
        )
        saudi_sheet.cell(row_index, 6, f"=E{row_index}/{saudi_ref('gdp_bn')}*100")

    mc_sheet = workbook.create_sheet("Monte_Carlo_2027_Risk")
    _write_dataframe(mc_sheet, mc_summary.reset_index(drop=True))

    credit = workbook.create_sheet("Credit_Scorecard_&_Debt_Path")
    credit.append(["Country", "Debt/GDP 2025A", "Debt/GDP 2026E", "Debt/GDP 2027E Base", "Debt/GDP 2027E Shock", "Debt/GDP 2027E Retrenchment", "Resilience Score", "Indicative Spread bps", "Fair-Value Spread bps", "Spread vs Fair bps", "SWF Drawdown Share"])
    country_rows = {country: index + 2 for index, country in enumerate(countries)}
    for row_index, (_, row) in enumerate(debt.iterrows(), start=2):
        country = str(row["Country"])
        source_row = country_rows[country]
        ref = lambda name: f"'GCC_Baseline_Inputs'!{baseline_columns[name]}{source_row}"
        credit_row = credit.max_row + 1
        credit.append([
            country, row["Debt/GDP 2025A"], None,
            None, None, None, None, None, None, None, None,
        ])
        credit.cell(credit_row, 3, f"={ref('debt_gdp_pct')}")

        curtailment = f"({ref('hormuz_share')}*0.1+{ref('red_sea_share')}*0.1)"

        def balance_pct_formula(brent: int, freight: int) -> str:
            fbep = f"(({ref('expenditure_bn_gdp')}-{ref('nonoil_revenue_bn_gdp')})/({ref('net_fiscal_barrels_bopd')}*365/1000000000*(1-{curtailment})))"
            return f"(({brent}-{freight}-{fbep})*{ref('net_fiscal_barrels_bopd')}*(1-{curtailment})*365/1000000000/{ref('gdp_bn')}*100)"

        tier = ref("buffer_tier")
        swf_share = f'IF(OR(ISNUMBER(SEARCH("Very High",{tier})),ISNUMBER(SEARCH("High",{tier}))),0.7,IF(ISNUMBER(SEARCH("Medium",{tier})),0.5,0.05))'
        credit.cell(credit_row, 11, f"={swf_share}")
        credit.cell(credit_row, 4, f"=C{credit_row}+MIN(20,MAX(0,-{balance_pct_formula(86, 1)})*(1-K{credit_row}))")
        credit.cell(credit_row, 5, f"=C{credit_row}+MIN(20,MAX(0,-'Dynamic_FBEP_&_Chokepoint'!G{credit_row})*(1-K{credit_row}))")
        credit.cell(credit_row, 6, f"=C{credit_row}+MIN(20,MAX(0,-{balance_pct_formula(75, 1)})*(1-K{credit_row}))")

        tier_score = f'IF(OR(ISNUMBER(SEARCH("Very High",{tier})),ISNUMBER(SEARCH("High",{tier}))),1,IF(ISNUMBER(SEARCH("Medium",{tier})),0.65,0.35))'
        cushion = f"(MIN(1,MAX(-1,('Control_Panel_&_Summary'!$B$2-{ref('base_fbep')})/30))+1)/2"
        balance_sheet = f"(0.55*MIN(1,MAX(0,(180-{ref('debt_gdp_pct')})/150))+0.45*{tier_score})"
        diversification = f"MIN(1,MAX(0,{ref('nonoil_gdp_share')}/100))"
        credit.cell(credit_row, 7, f"=100*('Control_Panel_&_Summary'!$B$8*{ref('other_bypass_share')}+'Control_Panel_&_Summary'!$B$9*{cushion}+'Control_Panel_&_Summary'!$B$10*{balance_sheet}+'Control_Panel_&_Summary'!$B$11*{diversification})")
        credit.cell(credit_row, 8, f"={ref('spread_mid_bps')}")
        credit.cell(credit_row, 9, f"=INTERCEPT($H$2:$H$7,$G$2:$G$7)+SLOPE($H$2:$H$7,$G$2:$G$7)*G{credit_row}")
        credit.cell(credit_row, 10, f"=H{credit_row}-I{credit_row}")

    for sheet in workbook.worksheets:
        _style_sheet(sheet)
        for row in sheet.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    font = copy(cell.font)
                    font.color = "008000" if _is_direct_cross_sheet_link(cell.value) else "000000"
                    cell.font = font

    control.auto_filter.ref = "A14:G20"
    for cell in control[13]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="12324A")
    for cell in control[14]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="12324A")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    control.row_dimensions[14].height = 36

    for row in baseline_sheet.iter_rows(min_row=2):
        for cell in row:
            font = copy(cell.font)
            font.color = "0000FF"
            cell.font = font
            cell.number_format = _number_format(str(baseline_sheet.cell(1, cell.column).value))

    for row_index in range(2, 12):
        cell = control.cell(row_index, 2)
        font = copy(cell.font)
        font.color = "0000FF"
        cell.font = font
        label = str(control.cell(row_index, 1).value)
        if "Brent" in label:
            cell.number_format = "$0.00"
        elif "%" in label or "Weight" in label:
            cell.number_format = "0.0%"
        else:
            cell.number_format = "0"
    control["B12"].number_format = "0.0%"
    for cell in control[14]:
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for row_index in range(15, 21):
        for column, number_format in {
            2: "0.0%",
            3: "$0.00",
            4: '$#,##0.0;[Red]($#,##0.0)',
            5: '0.0"%"',
            6: "0.0",
            7: '0.0 "bps"',
        }.items():
            control.cell(row_index, column).number_format = number_format

    for sheet in workbook.worksheets:
        if sheet.title == "GCC_Baseline_Inputs":
            continue
        for column in range(1, sheet.max_column + 1):
            header = str(sheet.cell(1, column).value or "")
            number_format = _number_format(header)
            if sheet.title == "Control_Panel_&_Summary" and column == 2:
                continue
            for row in range(2, sheet.max_row + 1):
                cell = sheet.cell(row, column)
                if isinstance(cell.value, (int, float)) or (
                    isinstance(cell.value, str) and cell.value.startswith("=")
                ):
                    cell.number_format = number_format

    for row_index in range(2, saudi_sheet.max_row + 1):
        for column in (2, 3):
            font = copy(saudi_sheet.cell(row_index, column).font)
            font.color = "0000FF"
            saudi_sheet.cell(row_index, column).font = font
        saudi_sheet.cell(row_index, 2).number_format = "$0.00"
        saudi_sheet.cell(row_index, 3).number_format = "0%"

    workbook.calculation.fullCalcOnLoad = True
    workbook.calculation.forceFullCalc = True
    workbook.calculation.calcMode = "auto"
    workbook.save(path)
    LOGGER.info("Wrote formula-driven GCC workbook %s", path)
    return path
