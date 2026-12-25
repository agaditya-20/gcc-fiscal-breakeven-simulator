"""Streamlit dashboard for GCC fiscal breakeven and sovereign credit stress."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config import DATA_RAW_DIR, EIA_2027_BRENT_MEAN, N_SIMULATIONS, RANDOM_SEED
from src.data_loader import fetch_live_brent, load_gcc_baseline
from src.fbep_engine import saudi_sensitivity_matrix
from src.chokepoint_model import shocked_country
from src.monte_carlo import run_monte_carlo
from src.credit_scorecard import run_credit_scorecard

st.set_page_config(page_title="GCC Fiscal Breakeven & Sovereign Credit", layout="wide")
st.title("GCC Fiscal Breakeven & Sovereign Credit Stress")

baseline = load_gcc_baseline()
try:
    _, brent_summary, _ = fetch_live_brent(refresh=False)
except Exception:
    brent_summary = {"latest_brent": 93.05, "latest_date": "cached"}

live_brent = float(brent_summary["latest_brent"])

with st.sidebar:
    st.subheader("Global Controls")
    horizon_brent = st.slider("Live / stress Brent ($/bbl)", 60.0, 140.0, live_brent, 1.0)
    hormuz = st.slider("Hormuz disruption", 0.0, 0.70, 0.50, 0.01)
    red_sea = st.slider("Red Sea / Petroline disruption", 0.0, 0.70, 0.45, 0.01)
    freight = st.slider("War-risk freight haircut", 0.0, 10.0, 6.5, 0.5)
    nonoil_drag = st.slider("Non-oil revenue drag", 0.0, 0.15, 0.06, 0.01)
    pif_toggle = st.toggle("Saudi All-In PIF Capex", value=False)

st.caption(f"Latest cached/live FRED Brent: ${live_brent:.2f}/bbl ({brent_summary.get('latest_date', 'unknown')})")

tabs = st.tabs([
    "Live Brent & Cross-GCC FBEP Monitor",
    "Dual-Chokepoint & Netback Shock Simulator",
    "2027 Monte Carlo Risk Lab",
    "Sovereign Credit Scorecard & Debt",
])

with tabs[0]:
    st.subheader("Cross-GCC Fiscal Breakeven Monitor")
    rows = []
    for country, row in baseline.iterrows():
        result = shocked_country(country, row, horizon_brent, hormuz, red_sea, freight, nonoil_drag, saudi_all_in_pif=pif_toggle)
        rows.append(result)
    monitor = pd.DataFrame(rows)
    fig = go.Figure()
    fig.add_trace(go.Bar(name="Effective FBEP", x=monitor["Country"], y=monitor["Effective FBEP"], marker_color="#12324A"))
    fig.add_hline(y=horizon_brent, line_dash="dash", annotation_text=f"Brent ${horizon_brent:.2f}")
    fig.update_layout(height=430, yaxis_title="$/bbl")
    st.plotly_chart(fig, use_container_width=True)
    st.dataframe(monitor[["Country", "Effective Export Curtailment", "Effective FBEP", "Fiscal Balance $Bn", "Fiscal Balance % GDP", "FBEP Gap vs Brent"]].style.format({"Effective Export Curtailment": ".1%", "Effective FBEP": "$.1f", "Fiscal Balance $Bn": "$,.1f", "Fiscal Balance % GDP": ".1f", "FBEP Gap vs Brent": "$.1f"}), use_container_width=True)

with tabs[1]:
    st.subheader("Dual-Chokepoint and Netback Simulator")
    shock_rows = []
    for country, row in baseline.iterrows():
        shock_rows.append(shocked_country(country, row, horizon_brent, hormuz, red_sea, freight, nonoil_drag, saudi_all_in_pif=(pif_toggle and country == "Saudi Arabia")))
    shock = pd.DataFrame(shock_rows)
    fig = go.Figure(go.Bar(x=shock["Fiscal Balance % GDP"], y=shock["Country"], orientation="h", marker_color=np.where(shock["Fiscal Balance % GDP"] < 0, "#C44E52", "#4F8A65")))
    fig.update_layout(height=440, xaxis_title="Fiscal balance (% GDP)")
    st.plotly_chart(fig, use_container_width=True)
    st.metric("Saudi effective FBEP", f"${shock.loc[shock.Country=='Saudi Arabia','Effective FBEP'].iloc[0]:.1f}/bbl")
    st.metric("Saudi fiscal balance", f"{shock.loc[shock.Country=='Saudi Arabia','Fiscal Balance % GDP'].iloc[0]:.1f}% GDP")

with tabs[2]:
    st.subheader("2027 Monte Carlo Fiscal Risk Lab")
    mean_brent = st.slider("2027 average Brent mean", 65.0, 110.0, float(EIA_2027_BRENT_MEAN), 1.0)
    rho = st.slider("Brent–disruption correlation", -0.5, 0.90, 0.50, 0.05)
    summary, _, _ = run_monte_carlo(baseline, brent_mean=mean_brent, brent_vol=float(brent_summary.get("annualized_log_vol", 0.30)), correlation=rho, n_simulations=N_SIMULATIONS, seed=RANDOM_SEED)
    st.dataframe(summary.style.format({c:".1f" for c in summary.select_dtypes("number").columns}), use_container_width=True)
    core = summary.loc[~summary["Sovereign"].str.contains("All-In")]
    fig = go.Figure(go.Bar(x=core["Sovereign"], y=core["Probability of Deficit (%)"], marker_color="#12324A"))
    fig.update_layout(height=380, yaxis_title="Probability of deficit (%)")
    st.plotly_chart(fig, use_container_width=True)

with tabs[3]:
    st.subheader("Sovereign Credit Scorecard & Debt")
    debt, scorecard = run_credit_scorecard(baseline, live_brent)
    st.dataframe(scorecard[["Country", "Resilience Score", "Indicative USD Spread bps", "Fair-Value Spread bps", "Spread vs Fair bps", "Positioning"]].style.format({c:".1f" for c in ["Resilience Score", "Indicative USD Spread bps", "Fair-Value Spread bps", "Spread vs Fair bps"]}), use_container_width=True)
    st.dataframe(debt, use_container_width=True)
