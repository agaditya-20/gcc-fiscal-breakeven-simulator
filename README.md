# GCC Fiscal Breakeven Oil Price & Sovereign Credit Stress Simulator

[![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Macro-Energy](https://img.shields.io/badge/Macro-Energy-Sovereign%20Strategy-12324A)](#research-scope)
[![Sovereign Credit](https://img.shields.io/badge/Sovereign-Credit%20Risk-2F75B5)](#sovereign-credit-results)
[![Monte Carlo](https://img.shields.io/badge/Monte%20Carlo-5000%20Draws-C44E52)](#2027-monte-carlo-results)
[![Excel](https://img.shields.io/badge/OpenPyXL-Formula--Driven%20Model-4F8A65)](#reproducibility)
[![Streamlit](https://img.shields.io/badge/Streamlit-Interactive%20App-FF4B4B)](#interactive-app)

## Executive Summary

This independent public-data project quantifies GCC fiscal breakevens, crude-pass-through under dual maritime chokepoints, 2027 sovereign financing risk, and credit spread alignment. The system links Brent spot prices, export routing, fiscal-barrel volumes, debt buffers, and sovereign credit spreads in a reproducible modeling framework.

The live FRED Brent observation was **$93.05/bbl on 2026-12-22**. The 30-day average was **$93.69/bbl**, the 90-day average was **$106.21/bbl**, and the 1-year annualized Brent log volatility was **31.56%**.

## 2027 Monte Carlo Results

The 5,000-draw engine uses 2027 average-Brent mean $86/bbl, live realized volatility, and a Gaussian-copula correlation rho=+0.50 between Brent and a shared disruption regime. The elevated dual-chokepoint regime is active in 38% of draws; the remaining 62% assume normal/low-friction transit with no route curtailment and a baseline $0.50/bbl freight allowance. Conditional Hormuz and Red Sea severities use correlated beta distributions.

| Sovereign | Median FBEP | P95 FBEP | P(Deficit) | P(Deficit >5% GDP) | Expected Balance | Fiscal VaR95 | Buffer Stress |
|---|---:|---:|---:|---:|---:|---:|---:|
| UAE | $49.95/bbl | $68.94/bbl | 9.62% | 2.76% | +15.23% GDP / +$83.00B | $15.22B / 2.79% GDP | 0.00% |
| Oman | $57.30/bbl | $62.78/bbl | 14.90% | 4.34% | +11.31% GDP / +$12.66B | $5.10B / 4.55% GDP | 4.34% |
| Qatar | $44.67/bbl | $107.38/bbl | 16.36% | 7.88% | +14.45% GDP / +$32.52B | $16.56B / 7.36% GDP | 0.00% |
| Saudi Arabia | $90.69/bbl | $172.32/bbl | 82.68% | 47.78% | -4.22% GDP / -$55.97B | $148.27B / 11.17% GDP | 0.00% |
| Kuwait | $81.80/bbl | $185.18/bbl | 73.98% | 61.72% | -7.88% GDP / -$12.76B | $47.47B / 29.30% GDP | 0.00% |
| Bahrain | $130.03/bbl | $292.67/bbl | 98.08% | 96.26% | -23.21% GDP / -$10.91B | $17.29B / 36.79% GDP | 100.00% |
| Saudi Arabia All-In PIF | $112.97/bbl | $212.26/bbl | 95.08% | 80.88% | -8.81% GDP / -$116.97B | $209.27B / 15.76% GDP | 0.00% |

## Sovereign Credit Results

| Sovereign | Resilience Score | Indicative Spread | Fair-Value Spread | Relative Position |
|---|---:|---:|---:|---|
| UAE | 85.89 | 45 bps | 32.46 bps | Core Overweight (Near Fair) |
| Oman | 89.75 | 87.50 bps | 20.80 bps | Overweight (Cheap / Wide vs. Fair) |
| Qatar | 62.50 | 57.50 bps | 103.11 bps | Neutral / Selective (Tight vs. Fair) |
| Saudi Arabia | 53.69 | 85 bps | 129.72 bps | Neutral / Selective (Tight vs. Fair) |
| Kuwait | 54.39 | 70 bps | 127.60 bps | Neutral / Selective (Tight vs. Fair) |
| Bahrain | 19.22 | 302.50 bps | 233.81 bps | Underweight (Tight Buffer / Fragile) |

## Saudi 2026E Price–Volume Paradox

Central-budget FBEP is **$90.7/bbl** at 0% export cut, **$113.4/bbl** at -20%, and **$129.6/bbl** at -30%. At $90 Brent and -20% exports, modeled central fiscal balance is approximately **-$51.2B** and **-3.9% of GDP**.

The All-In PIF toggle adds $61B of off-budget financing need, raising the base all-in breakeven to approximately **$113/bbl**.

At 0% export drop, the corrected All-In PIF matrix shows fiscal balances of **-$103.9B at $75 Brent**, **-$62.9B at $90**, **-$21.8B at $105**, and **+$19.2B at $120**. The $61B PIF capex is included once in the All-In funding need.

## Figures

![GCC FBEP curtailment sensitivity](outputs/figures/gcc_fbep_curtailment_sensitivity.png)

![Saudi price-volume heatmap](outputs/figures/saudi_price_volume_heatmap.png)

![Dual-chokepoint shock impact](outputs/figures/dual_chokepoint_shock_impact.png)

![2027 Monte Carlo fiscal risk](outputs/figures/monte_carlo_2027_fiscal_risk.png)

![Sovereign resilience versus spreads](outputs/figures/sovereign_resilience_vs_spreads.png)

## Excel Model

Download/open the formula-driven seven-tab stress model: [gcc_fbep_stress_model.xlsx](outputs/reports/gcc_fbep_stress_model.xlsx). The new `Source_Directory` tab maps workbook cells and formula blocks to public sources, and native Excel hover comments on editable controls, baseline calibrations, and model headers provide a cell-level audit trail.

Tabs:

1. `Control_Panel_&_Summary`
2. `GCC_Baseline_Inputs`
3. `Dynamic_FBEP_&_Chokepoint`
4. `Saudi_Price_Volume_Matrix`
5. `Monte_Carlo_2027_Risk`
6. `Credit_Scorecard_&_Debt_Path`
7. `Source_Directory`

## Reproducibility

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m jupyter nbconvert --to notebook --execute --inplace notebooks/01_gcc_fbep_and_sovereign_credit_walkthrough.ipynb
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Use `main.py --refresh` to force a live FRED Brent refresh. Missing live access falls back to `data/raw/brent_spot_fred.csv`.

## Repository Structure

```text
.
|-- app.py
|-- config.py
|-- main.py
|-- data/
|   |-- raw/
|   `-- processed/
|-- notebooks/
|-- outputs/
|   |-- figures/
|   `-- reports/
|-- src/
|   |-- data_loader.py
|   |-- fbep_engine.py
|   |-- chokepoint_model.py
|   |-- monte_carlo.py
|   |-- credit_scorecard.py
|   |-- plotting.py
|   `-- reporting.py
|-- tests/
`-- requirements.txt
```

## Research Scope

Primary public sources used for calibration: U.S. FRED Brent crude spot; Saudi Ministry of Finance Final Budget 2026; Saudi Central Bank/SAMA public reserve context; IMF WEO/Regional Economic Outlook; sovereign rating agency classifications and public market indicative spread ranges. This repository contains no employer, consultancy, or client branding.

### Scope & Modeling Limitations

Full interactive propagation of war-risk marine freight and insurance haircuts across the Streamlit FOB FBEP charts, realized-netback gap displays, and dynamic credit-scorecard spreads requires route-specific tanker and hull-insurance pricing mechanics, which are intentionally out of scope for this release. In the interactive app, the freight slider affects fiscal-balance calculations; FOB FBEP visuals and static scorecard benchmarks remain anchored to headline Brent.
