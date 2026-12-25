"""Formula-driven institutional Excel forecast and stress model."""

from __future__ import annotations

import logging
import re
from copy import copy
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from config import REPORTS_DIR

LOGGER = logging.getLogger(__name__)

SOURCE_DIRECTORY_HEADERS = [
    "Source ID",
    "Sheet Name",
    "Cell / Range",
    "Parameter / Metric",
    "Entry Type",
    "Primary Source & Publication",
    "Series / Document Ref",
    "Derivation & Audit Notes",
]

BASELINE_COLUMN_DETAILS = {
    "country": ("Country identifier", "Country key in the public GCC baseline."),
    "base_fbep": ("Fiscal breakeven calibration", "Net oil funding need divided by annual net fiscal-equivalent barrels; checked against public budget and IMF benchmarks."),
    "hormuz_share": ("Route-exposure calibration", "Country routing share used in the Hormuz disruption scenario; a model allocation, not an observed loss."),
    "red_sea_share": ("Route-exposure calibration", "Country routing share used in the Red Sea/Petroline disruption scenario; a model allocation, not an observed loss."),
    "other_bypass_share": ("Route-exposure calibration", "Residual routing share; the three route shares sum to 100%."),
    "expenditure_bn_gdp": ("Fiscal expenditure", "Public fiscal expenditure normalized to USD billions."),
    "nonoil_revenue_bn_gdp": ("Non-oil fiscal revenue", "Public non-oil fiscal revenue normalized to USD billions."),
    "hydrocarbon_revenue_gdp_pct": ("Hydrocarbon revenue share", "Hydrocarbon revenue share calibration expressed as a percent of GDP."),
    "net_oil_funding_need_bn": ("Net oil funding need", "Expenditure less non-oil revenue; used as the fiscal funding requirement."),
    "net_fiscal_barrels_bopd": ("Net fiscal-equivalent barrels", "Daily fiscal-equivalent barrels used to annualize the price-volume identity."),
    "gdp_bn": ("Nominal GDP", "GDP denominator normalized to USD billions."),
    "debt_gdp_pct": ("Public debt ratio", "Public debt as a percent of GDP."),
    "rating_moodys": ("Published sovereign rating", "Public Moody's sovereign rating classification."),
    "rating_implied": ("Spread-implied rating", "Model-implied classification benchmarked to public rating/spread context; not an agency rating."),
    "spread_mid_bps": ("Indicative USD spread midpoint", "Public-market indicative sovereign USD spread benchmark; not an executable quote."),
    "spread_low_bps": ("Indicative USD spread low", "Low end of public-market indicative sovereign USD spread benchmark."),
    "spread_high_bps": ("Indicative USD spread high", "High end of public-market indicative sovereign USD spread benchmark."),
    "nonoil_gdp_share": ("Non-oil GDP share", "Non-oil output share calibration from IMF macroeconomic series."),
    "buffer_tier": ("Sovereign buffer tier", "Qualitative liquid-buffer category informed by public reserve and sovereign balance-sheet data."),
    "import_cover_months": ("Import cover", "Reserve/import-cover calibration in months."),
    "stance": ("Public benchmark stance", "Model calibration label; not investment advice or a rating-agency opinion."),
    "off_budget_pif_capex_bn": ("Off-budget PIF capex", "Saudi All-In PIF adjustment; zero for other sovereign views."),
    "all_in_fbep": ("All-In fiscal breakeven", "Derived breakeven including the applicable off-budget PIF capex once."),
    "source_notes": ("Source notes", "Country-specific source and calibration notes carried from the public baseline CSV."),
}

CONTROL_SOURCE_DETAILS = {
    2: ("CTRL-B2", "Live Brent Spot", "U.S. Federal Reserve Bank of St. Louis, FRED; Europe Brent Spot Price FOB.", "DCOILBRENTEU", "Latest available cached FRED observation; used as the headline-Brent control."),
    3: ("CTRL-B3", "Hormuz Disruption %", "U.S. Energy Information Administration, World Oil Transit Chokepoints; project scenario assumptions.", "Strait of Hormuz transit-risk context", "Editable stress-severity assumption; not a forecast or observed probability."),
    4: ("CTRL-B4", "Red Sea / Petroline Disruption %", "U.S. Energy Information Administration, World Oil Transit Chokepoints; project scenario assumptions.", "Red Sea / Bab el-Mandeb route-risk context", "Editable stress-severity assumption; route exposure shares are documented in GCC_Baseline_Inputs."),
    5: ("CTRL-B5", "War-Risk Freight Haircut $/bbl", "Project scenario assumption informed by public maritime route-risk context.", "Editable freight stress control", "Scenario input only; not a route-specific tanker or hull-insurance market quote."),
    6: ("CTRL-B6", "Non-Oil Revenue Drag %", "IMF World Economic Outlook / Regional Economic Outlook, October 2026; project scenario assumption.", "Non-oil revenue stress control", "Editable stress assumption applied to non-oil fiscal receipts."),
    7: ("CTRL-B7", "Saudi PIF Capex Toggle", "Saudi Ministry of Finance, FY2026 Final Budget; Public Investment Fund public materials.", "Off-budget PIF capex adjustment", "0 selects Central Budget; 1 adds the $61B off-budget PIF capex once for Saudi Arabia."),
    8: ("CTRL-B8", "Export Routing Independence Weight", "Project scorecard methodology using public route exposure calibrations.", "Scorecard weight; 30%", "Editable model weight; four scorecard weights must sum to 100%."),
    9: ("CTRL-B9", "FBEP Cushion Weight", "Project scorecard methodology using public Brent and fiscal-breakeven inputs.", "Scorecard weight; 25%", "Editable model weight; four scorecard weights must sum to 100%."),
    10: ("CTRL-B10", "Balance-Sheet/SWF Weight", "IMF WEO/REO October 2026 and public sovereign balance-sheet/reserve context.", "Scorecard weight; 30%", "Editable model weight; four scorecard weights must sum to 100%."),
    11: ("CTRL-B11", "Non-Oil Diversification Weight", "IMF World Economic Outlook / Regional Economic Outlook, October 2026.", "Scorecard weight; 15%", "Editable model weight; four scorecard weights must sum to 100%."),
}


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


def _source_id(value: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "-", value.upper()).strip("-")


def _add_audit_entry(
    entries: list[list[str]],
    source_id: str,
    sheet_name: str,
    cell_range: str,
    metric: str,
    entry_type: str,
    primary_source: str,
    document_ref: str,
    notes: str,
) -> None:
    entries.append([
        source_id,
        sheet_name,
        cell_range,
        metric,
        entry_type,
        primary_source,
        document_ref,
        notes,
    ])


def _set_source_comment(cell, source_id: str, primary_source: str, notes: str) -> None:
    cell.comment = Comment(
        f"Source ID: {source_id}\nPublic source: {primary_source}\nAudit note: {notes}",
        "Public-source audit trail",
    )


def _baseline_source(country: str, column: str) -> tuple[str, str, str, str]:
    if country == "Saudi Arabia":
        primary = (
            "Saudi Ministry of Finance, FY2026 Final Budget; SAMA Monthly Statistics; "
            "IMF WEO/REO, October 2026; public sovereign rating agencies and USD spread benchmarks"
        )
        document = "FY2026 Final Budget; SAMA FX reserves; IMF WEO/REO October 2026"
    elif country == "Bahrain":
        primary = (
            "Middle East Council on Global Affairs, October 2026 Bahrain FBEP estimate; "
            "Bahrain Ministry of Finance; IMF WEO/REO, October 2026; public rating/spread benchmarks"
        )
        document = "October 2026 Bahrain FBEP estimate; Bahrain public budget; IMF WEO/REO"
    else:
        primary = (
            f"{country} Ministry of Finance public budget; IMF WEO/REO, October 2026; "
            "U.S. EIA World Oil Transit Chokepoints; public sovereign rating agencies and USD spread benchmarks"
        )
        document = f"{country} public budget; IMF WEO/REO October 2026"

    entry_type, default_note = BASELINE_COLUMN_DETAILS[column]
    if column in {"hormuz_share", "red_sea_share", "other_bypass_share"}:
        document = "U.S. EIA, World Oil Transit Chokepoints; model route allocation"
        default_note += " Shares are calibrated model allocations and sum to 100%."
    elif column in {"spread_mid_bps", "spread_low_bps", "spread_high_bps"}:
        document = "Public USD sovereign spread benchmark range"
        default_note += " Benchmarks are indicative public-market calibrations, not executable prices."
    elif column in {"rating_moodys", "rating_implied"}:
        document = "Public sovereign rating classifications and spread benchmarks"
    elif column in {"buffer_tier", "import_cover_months"} and country == "Saudi Arabia":
        document = "SAMA Monthly Statistics, Foreign Reserves; IMF reserve/import series"
        default_note += " SAMA FX reserves inform the qualitative buffer calibration; no separate FX-reserve amount is stored in this row."
    elif column in {"base_fbep", "net_oil_funding_need_bn", "all_in_fbep"}:
        document = "Fiscal funding need and net fiscal-equivalent barrels; Saudi MoF / country budget and IMF calibration"
    elif column == "source_notes":
        document = "Public-source and country-calibration notes in data/raw/gcc_sovereign_baseline_2026.csv"
    return entry_type, primary, document, default_note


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
    """Create the seven-tab formula-driven GCC fiscal stress model."""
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

    audit_entries: list[list[str]] = []
    for row_index, (source_id, metric, primary, document, notes) in CONTROL_SOURCE_DETAILS.items():
        cell = control.cell(row_index, 2)
        _set_source_comment(cell, source_id, primary, notes)
        _add_audit_entry(
            audit_entries,
            source_id,
            control.title,
            cell.coordinate,
            metric,
            "Editable input",
            primary,
            document,
            notes,
        )
    _add_audit_entry(
        audit_entries,
        "CTRL-B12",
        control.title,
        "B12",
        "Scorecard weight sum",
        "Formula check",
        "Project scorecard methodology",
        "SUM(B8:B11)",
        "Checks that the four editable scorecard weights total 100%.",
    )
    _add_audit_entry(
        audit_entries,
        "CTRL-SUMMARY",
        control.title,
        "A15:G20",
        "Six-country live executive summary",
        "Live cross-sheet formulas",
        "GCC_Baseline_Inputs; Dynamic_FBEP_&_Chokepoint; Credit_Scorecard_&_Debt_Path",
        "Live formulas link Country, effective curtailment/FBEP, fiscal balances, resilience score, and indicative spread.",
        "Depends on the control inputs in B2:B11 and the formula blocks documented below.",
    )

    for row_index in range(2, baseline_sheet.max_row + 1):
        country = str(baseline_sheet.cell(row_index, 1).value)
        country_slug = _source_id(country)
        for column_index in range(1, baseline_sheet.max_column + 1):
            cell = baseline_sheet.cell(row_index, column_index)
            parameter = str(baseline_sheet.cell(1, column_index).value)
            source_id = f"BASE-{country_slug}-{_source_id(parameter)}"
            entry_type, primary, document, notes = _baseline_source(country, parameter)
            value = cell.value
            if country == "Saudi Arabia":
                exact_budget_notes = {
                    "expenditure_bn_gdp": "Exact Saudi MoF FY2026 figure: SAR 1,436B / 3.75 = USD $382.93B.",
                    "nonoil_revenue_bn_gdp": "Exact Saudi MoF FY2026 figure: SAR 505B / 3.75 = USD $134.67B.",
                    "net_oil_funding_need_bn": "Saudi MoF FY2026 net hydrocarbon funding need: SAR 931B / 3.75 = USD $248.27B; workbook fiscal inputs imply $248.26B at displayed precision.",
                    "net_fiscal_barrels_bopd": "Saudi fiscal-equivalent volume: 7.50M barrels per day; annualized as 7.50M × 365 / 1e9 = 2.7375B barrels.",
                    "gdp_bn": "Exact Saudi MoF FY2026 denominator: SAR 4,978B / 3.75 = USD $1,327.47B.",
                    "off_budget_pif_capex_bn": "Saudi All-In PIF adds +$61B off-budget capex once; sourced from public Saudi MoF/PIF materials.",
                    "base_fbep": "Derived from Saudi central net funding need and 7.50M b/d fiscal-equivalent volume; IMF WEO/REO October 2026 FBEP is an external calibration cross-check.",
                    "all_in_fbep": "Derived from central net funding need +$61B PIF capex once, divided by 2.7375B annual fiscal-equivalent barrels.",
                    "buffer_tier": "SAMA public FX-reserve series informs the qualitative Saudi buffer tier; the workbook does not store a separate FX-reserve amount.",
                    "source_notes": "Saudi calibration notes cite Saudi MoF FY2026 Final Budget, IMF WEO/REO October 2026 FBEP context, and SAMA reserve context.",
                }
                if parameter in exact_budget_notes:
                    notes = f"{notes} {exact_budget_notes[parameter]}"
            elif country == "Bahrain" and parameter == "base_fbep":
                notes = (
                    f"{notes} Bahrain FBEP calibration references the Middle East Council on Global Affairs "
                    f"October 2026 estimate. Baseline cell value: {value}."
                )
            elif parameter == "source_notes":
                notes = f"{notes} Published source note: {value}"

            _add_audit_entry(
                audit_entries,
                source_id,
                baseline_sheet.title,
                cell.coordinate,
                f"{country} — {parameter}",
                entry_type,
                primary,
                document,
                notes,
            )
            if 2 <= column_index <= 23:
                _set_source_comment(cell, source_id, primary, notes)

    _add_audit_entry(
        audit_entries,
        "SAU-FY26-MOF-CROSSWALK",
        baseline_sheet.title,
        "F5:G5,I5:K5,V5",
        "Saudi FY2026 fiscal inputs crosswalk",
        "Public institutional source crosswalk",
        "Saudi Ministry of Finance, FY2026 Final Budget; Saudi Central Bank (SAMA) public statistics",
        "Fiscal expenditure SAR 1,436B / 3.75 = USD $382.93B; non-oil revenue SAR 505B / 3.75 = USD $134.67B; GDP SAR 4,978B / 3.75 = USD $1,327.47B; 7.50M b/d; +$61B PIF capex. SAMA FX-reserve context informs the Saudi buffer tier.",
        "Saudi values are separately identified from non-Saudi IMF WEO/REO October 2026 country calibrations; the PIF adjustment is applied once.",
    )

    dynamic_notes = {
        "Country": ("Country key", "Literal sovereign label matched to GCC_Baseline_Inputs."),
        "Live Brent": ("Live Brent input link", "Direct link to Control_Panel_&_Summary!B2; public FRED DCOILBRENTEU."),
        "Effective Curtailment": ("Route-weighted curtailment", "Baseline Hormuz and Red Sea exposure shares multiplied by the corresponding Control Panel disruption inputs."),
        "Effective FBEP": ("Dynamic fiscal breakeven", "Fiscal expenditure less non-oil revenue after drag, plus the optional Saudi PIF capex once, divided by curtailed annual fiscal-equivalent barrels."),
        "Realized Netback": ("Realized netback", "Headline Brent less the editable war-risk freight haircut; the haircut is a scenario assumption, not a route-specific insurance quote."),
        "Fiscal Balance $Bn": ("Fiscal balance", "Realized netback less effective FBEP, multiplied by effective annual fiscal-equivalent barrels."),
        "Fiscal Balance % GDP": ("Fiscal balance as GDP share", "Fiscal balance divided by country GDP and expressed as a percentage."),
        "FBEP Cushion": ("Brent-to-FBEP cushion", "Headline Brent less effective FBEP."),
    }
    for column_index in range(1, dynamic.max_column + 1):
        header = str(dynamic.cell(1, column_index).value)
        source_id = f"DYN-{_source_id(header)}"
        metric, notes = dynamic_notes[header]
        cell_range = f"{get_column_letter(column_index)}2:{get_column_letter(column_index)}{dynamic.max_row}"
        _add_audit_entry(
            audit_entries,
            source_id,
            dynamic.title,
            cell_range,
            metric,
            "Live formula / model output",
            "GCC_Baseline_Inputs; Control_Panel_&_Summary; FRED DCOILBRENTEU; Saudi MoF FY2026 Final Budget",
            "Dynamic fiscal and chokepoint formulas",
            notes,
        )
        _set_source_comment(
            dynamic.cell(1, column_index),
            source_id,
            "See Source_Directory for public source documents and formula notes.",
            notes,
        )

    saudi_notes = {
        "View": ("Matrix view", "Central Budget or All-In PIF scenario label."),
        "Brent": ("Brent scenario input", "Hard-coded Brent price grid; fiscal balance formula references this input."),
        "Export Drop": ("Export-drop scenario input", "Hard-coded 0%, 10%, 20%, and 30% volume stress grid."),
        "Effective FBEP": ("Scenario-specific fiscal breakeven", "Live formula references GCC_Baseline_Inputs; All-In PIF adds the off-budget capex cell once."),
        "Fiscal Balance $Bn": ("Scenario-specific fiscal balance", "(Brent - effective FBEP) × annual effective fiscal-equivalent barrels."),
        "Fiscal Balance % GDP": ("Scenario balance as GDP share", "Fiscal balance divided by the Saudi GDP cell in GCC_Baseline_Inputs."),
    }
    for column_index in range(1, saudi_sheet.max_column + 1):
        header = str(saudi_sheet.cell(1, column_index).value)
        source_id = f"SAU-MATRIX-{_source_id(header)}"
        metric, notes = saudi_notes[header]
        cell_range = f"{get_column_letter(column_index)}2:{get_column_letter(column_index)}{saudi_sheet.max_row}"
        _add_audit_entry(
            audit_entries,
            source_id,
            saudi_sheet.title,
            cell_range,
            metric,
            "Scenario input / live formula",
            "Saudi Ministry of Finance, FY2026 Final Budget; GCC_Baseline_Inputs",
            "Saudi price-volume sensitivity matrix",
            notes,
        )
        _set_source_comment(
            saudi_sheet.cell(1, column_index),
            source_id,
            "See Source_Directory for public source documents and formula notes.",
            notes,
        )

    mc_last_column = get_column_letter(mc_sheet.max_column)
    _add_audit_entry(
        audit_entries,
        "MC-2027-RISK",
        mc_sheet.title,
        f"A1:{mc_last_column}{mc_sheet.max_row}",
        "2027 Monte Carlo fiscal-risk summary",
        "5,000-draw simulation output",
        "FRED DCOILBRENTEU; IMF WEO/REO October 2026; EIA public transit-risk context; country fiscal baselines",
        "5,000 draws; seed 42; Brent mean $86/bbl; rho=+0.50 regime correlation",
        "Summary metrics are simulated outputs from the public baseline and documented regime-switching assumptions; Saudi All-In PIF adds the $61B adjustment once.",
    )
    for cell in mc_sheet[1]:
        _set_source_comment(
            cell,
            "MC-2027-RISK",
            "See Source_Directory for public source documents and simulation assumptions.",
            "Output statistic from the reproducible 5,000-draw 2027 Monte Carlo run.",
        )

    credit_notes = {
        "Country": ("Sovereign key", "Matched to the public baseline country row."),
        "Debt/GDP 2025A": ("2025 debt/GDP", "Public debt baseline with the model's stated 2025 backcast adjustment."),
        "Debt/GDP 2026E": ("2026 debt/GDP", "Direct live cross-sheet link to GCC_Baseline_Inputs."),
        "Debt/GDP 2027E Base": ("2027 base debt/GDP", "Fiscal balance stress result adjusted by the sovereign's modeled SWF drawdown share."),
        "Debt/GDP 2027E Shock": ("2027 shock debt/GDP", "Dynamic severe-scenario fiscal balance adjusted by the modeled SWF drawdown share."),
        "Debt/GDP 2027E Retrenchment": ("2027 retrenchment debt/GDP", "Lower-oil scenario fiscal balance adjusted by the modeled SWF drawdown share."),
        "Resilience Score": ("Fiscal resilience score", "Four-pillar weighted score driven by the Control Panel weights and public baseline inputs."),
        "Indicative Spread bps": ("Indicative USD spread", "Direct link to public-market spread benchmark in GCC_Baseline_Inputs; not an executable quote."),
        "Fair-Value Spread bps": ("OLS fair-value spread", "Linear regression fit of the six indicative spread benchmarks against resilience scores."),
        "Spread vs Fair bps": ("Relative spread value", "Indicative USD spread minus OLS fair-value spread; positive means wider/cheaper, negative means tighter/richer."),
        "SWF Drawdown Share": ("Modeled SWF drawdown share", "Scenario financing assumption based on the public baseline buffer tier."),
    }
    for column_index in range(1, credit.max_column + 1):
        header = str(credit.cell(1, column_index).value)
        source_id = f"CREDIT-{_source_id(header)}"
        metric, notes = credit_notes[header]
        cell_range = f"{get_column_letter(column_index)}2:{get_column_letter(column_index)}{credit.max_row}"
        _add_audit_entry(
            audit_entries,
            source_id,
            credit.title,
            cell_range,
            metric,
            "Public input / live formula",
            "IMF WEO/REO October 2026; public sovereign rating agency classifications; public USD spread benchmarks; GCC_Baseline_Inputs",
            "2025A–2027E debt path and resilience/spread scorecard",
            notes,
        )
        _set_source_comment(
            credit.cell(1, column_index),
            source_id,
            "See Source_Directory for public source documents and formula notes.",
            notes,
        )

    source_directory = workbook.create_sheet("Source_Directory")
    source_directory.append(SOURCE_DIRECTORY_HEADERS)
    for entry in audit_entries:
        source_directory.append(entry)

    for sheet in workbook.worksheets:
        _style_sheet(sheet)
        for row in sheet.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    font = copy(cell.font)
                    font.color = "008000" if _is_direct_cross_sheet_link(cell.value) else "000000"
                    cell.font = font

    source_directory.sheet_view.showGridLines = False
    source_widths = [20, 32, 24, 38, 28, 64, 46, 84]
    for column_index, width in enumerate(source_widths, start=1):
        source_directory.column_dimensions[get_column_letter(column_index)].width = width
    source_directory.row_dimensions[1].height = 42
    for row in source_directory.iter_rows():
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if cell.row > 1:
                cell.font = Font(name="Arial", size=9, color="000000")
        if row[0].row > 1:
            source_directory.row_dimensions[row[0].row].height = 62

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
