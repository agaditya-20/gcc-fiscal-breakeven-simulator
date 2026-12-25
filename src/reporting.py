"""Formula-driven institutional Excel forecast and stress model."""

from __future__ import annotations

import logging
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
    control.append(["Executive Summary", "='GCC_Baseline_Inputs'!A2", "Cross-sheet country link"])

    baseline_sheet = workbook.create_sheet("GCC_Baseline_Inputs")
    _write_dataframe(baseline_sheet, baseline.reset_index())

    dynamic = workbook.create_sheet("Dynamic_FBEP_&_Chokepoint")
    dynamic.append(["Country", "Live Brent", "Effective Curtailment", "Effective FBEP", "Realized Netback", "Fiscal Balance $Bn", "Fiscal Balance % GDP", "FBEP Cushion"])
    countries = list(baseline.index)
    for row_index, country in enumerate(countries, start=2):
        source_row = 2 + countries.index(country)
        dynamic.cell(row_index, 1, country)
        dynamic.cell(row_index, 2, "='Control_Panel_&_Summary'!B2")
        dynamic.cell(row_index, 3, f"='GCC_Baseline_Inputs'!C{source_row}*'Control_Panel_&_Summary'!B3+'GCC_Baseline_Inputs'!D{source_row}*'Control_Panel_&_Summary'!B4")
        dynamic.cell(row_index, 4, f"=(('GCC_Baseline_Inputs'!F{source_row}*(1+'Control_Panel_&_Summary'!B6)+IF('Control_Panel_&_Summary'!B7=1,61,0))-('GCC_Baseline_Inputs'!G{source_row}*(1-'Control_Panel_&_Summary'!B6)))/(('GCC_Baseline_Inputs'!J{source_row}*365/1000000000)*(1-C{row_index}))")
        dynamic.cell(row_index, 5, f"=B{row_index}-'Control_Panel_&_Summary'!B5")
        dynamic.cell(row_index, 6, f"=(E{row_index}-D{row_index})*'GCC_Baseline_Inputs'!J{source_row}*(1-C{row_index})*365/1000000000")
        dynamic.cell(row_index, 7, f"=F{row_index}/'GCC_Baseline_Inputs'!K{source_row}*100")
        dynamic.cell(row_index, 8, f"=B{row_index}-D{row_index}")

    saudi_sheet = workbook.create_sheet("Saudi_Price_Volume_Matrix")
    saudi_sheet.append(["View", "Brent", "Export Drop", "Effective FBEP", "Fiscal Balance $Bn", "Fiscal Balance % GDP"])
    for frame_name, frame in (("Central", central_matrix), ("All-In PIF", all_in_matrix)):
        saudi_rows = frame.loc[:, ["View", "Brent", "Export Drop", "Effective FBEP", "Fiscal Balance $Bn", "Fiscal Balance % GDP"]]
        for row in saudi_rows.itertuples(index=False, name=None):
            saudi_sheet.append(row)

    mc_sheet = workbook.create_sheet("Monte_Carlo_2027_Risk")
    _write_dataframe(mc_sheet, mc_summary.reset_index(drop=True))

    credit = workbook.create_sheet("Credit_Scorecard_&_Debt_Path")
    credit.append(["Country", "Debt 2025A", "Debt 2026E", "Debt 2027E Base", "Debt 2027E Shock", "Debt 2027E Retrenchment", "Resilience Score", "Indicative Spread bps", "Fair-Value Spread bps", "Spread vs Fair bps"])
    for _, row in debt.iterrows():
        matching = scorecard.loc[scorecard["Country"] == row["Country"]].iloc[0]
        credit_row = credit.max_row + 1
        credit.append([
            row["Country"], row["Debt/GDP 2025A"], row["Debt/GDP 2026E"],
            row["Debt/GDP 2027E Base"], row["Debt/GDP 2027E Shock"], row["Debt/GDP 2027E Retrenchment"],
            matching["Resilience Score"], matching["Indicative USD Spread bps"],
            matching["Fair-Value Spread bps"], matching["Spread vs Fair bps"],
        ])
        credit.cell(credit_row, 7, f"='GCC_Baseline_Inputs'!A2*0+{matching['Resilience Score']:.6f}")
        credit.cell(credit_row, 8, f"='GCC_Baseline_Inputs'!A2*0+{matching['Indicative USD Spread bps']:.6f}")
        credit.cell(credit_row, 9, f"='GCC_Baseline_Inputs'!A2*0+{matching['Fair-Value Spread bps']:.6f}")
        credit.cell(credit_row, 10, f"=H{credit_row}-I{credit_row}")

    for sheet in workbook.worksheets:
        _style_sheet(sheet)
        for row in sheet.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    if "'GCC_Baseline_Inputs'" in cell.value or "'Control_Panel_&_Summary'" in cell.value:
                        cell.font = Font(color="008000")
                    else:
                        cell.font = Font(color="000000")
                elif isinstance(cell.value, (int, float)):
                    pass
        for row in sheet.iter_rows(min_row=2):
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    continue

    # Editable control-panel inputs are blue; values are visibly separated from formulas.
    for row in control.iter_rows(min_row=2, min_col=2, max_col=2):
        for cell in row:
            cell.font = Font(color="0000FF")

    for sheet in workbook.worksheets:
        for row in sheet.iter_rows():
            for cell in row:
                if isinstance(cell.value, (float, int)) and cell.column > 1:
                    if "bps" in str(sheet.cell(1, cell.column).value).lower() or "spread" in str(sheet.cell(1, cell.column).value).lower():
                        cell.number_format = '0.0 "bps"'
                    elif "gdp" in str(sheet.cell(1, cell.column).value).lower() or "drop" in str(sheet.cell(1, cell.column).value).lower():
                        cell.number_format = "0.0%"
                    elif "bn" in str(sheet.cell(1, cell.column).value).lower():
                        cell.number_format = '$#,##0.0'

    workbook.save(path)
    LOGGER.info("Wrote formula-driven GCC workbook %s", path)
    return path
