"""Streamlit dashboard for GCC fiscal breakeven and sovereign credit stress."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config import EIA_2027_BRENT_MEAN, N_SIMULATIONS, RANDOM_SEED
from src.chokepoint_model import SCENARIOS, shocked_country
from src.credit_scorecard import run_credit_scorecard
from src.data_loader import fetch_live_brent, load_gcc_baseline
from src.monte_carlo import run_monte_carlo

SKY = "#38BDF8"
AMBER = "#F59E0B"
CORAL = "#EF4444"
EMERALD = "#22C55E"
SLATE = "#94A3B8"

_PRESET_TO_WIDGET = {
    "brent": "horizon_brent",
    "hormuz": "hormuz",
    "red_sea": "red_sea",
    "freight": "freight",
    "nonoil_drag": "nonoil_drag",
}


def _apply_scenario_preset() -> None:
    preset = st.session_state["scenario_preset"]
    if preset in SCENARIOS:
        for scenario_key, widget_key in _PRESET_TO_WIDGET.items():
            st.session_state[widget_key] = SCENARIOS[preset][scenario_key]


def _mark_custom_scenario() -> None:
    st.session_state["scenario_preset"] = "Custom"


st.set_page_config(page_title="GCC Fiscal Breakeven & Sovereign Credit", layout="wide")
st.title("GCC Fiscal Breakeven & Sovereign Credit Stress")

baseline = load_gcc_baseline()
try:
    _, brent_summary, _ = fetch_live_brent(refresh=False)
except Exception:
    brent_summary = {"latest_brent": 93.05, "latest_date": "cached"}

live_brent = float(brent_summary["latest_brent"])
default_preset = "Moderate Hormuz Friction"
if "scenario_preset" not in st.session_state:
    st.session_state["scenario_preset"] = default_preset
initial_preset = st.session_state["scenario_preset"]
if initial_preset not in SCENARIOS:
    initial_preset = default_preset
for scenario_key, widget_key in _PRESET_TO_WIDGET.items():
    if widget_key not in st.session_state:
        st.session_state[widget_key] = SCENARIOS[initial_preset][scenario_key]

with st.sidebar:
    selected_preset = st.selectbox(
        "Scenario preset",
        [*SCENARIOS, "Custom"],
        key="scenario_preset",
        on_change=_apply_scenario_preset,
    )
    st.subheader("Global Controls")
    horizon_brent = st.slider(
        "Live / stress Brent ($/bbl)", 60.0, 140.0, step=1.0,
        key="horizon_brent", on_change=_mark_custom_scenario,
    )
    hormuz = st.slider(
        "Hormuz disruption", 0.0, 0.70, step=0.01,
        key="hormuz", on_change=_mark_custom_scenario,
    )
    red_sea = st.slider(
        "Red Sea / Petroline disruption", 0.0, 0.70, step=0.01,
        key="red_sea", on_change=_mark_custom_scenario,
    )
    freight = st.slider(
        "War-risk freight haircut", 0.0, 10.0, step=0.5,
        key="freight", on_change=_mark_custom_scenario,
    )
    nonoil_drag = st.slider(
        "Non-oil revenue drag", 0.0, 0.15, step=0.01,
        key="nonoil_drag", on_change=_mark_custom_scenario,
    )
    pif_toggle = st.toggle("Saudi All-In PIF Capex", value=False)

st.caption(
    f"Active preset: {selected_preset} · Latest cached/live FRED Brent: "
    f"${live_brent:.2f}/bbl ({brent_summary.get('latest_date', 'unknown')})"
)

tabs = st.tabs([
    "FBEP Monitor",
    "Chokepoint Simulator",
    "2027 Monte Carlo",
    "Credit & Debt",
])

with tabs[0]:
    st.subheader("Cross-GCC Fiscal Breakeven Monitor")
    rows = []
    for country, row in baseline.iterrows():
        rows.append(shocked_country(
            country,
            row,
            horizon_brent,
            hormuz,
            red_sea,
            freight,
            nonoil_drag,
            saudi_all_in_pif=(pif_toggle and country == "Saudi Arabia"),
        ))
    monitor = pd.DataFrame(rows)
    fig = go.Figure(go.Bar(
        name="Effective FBEP",
        x=monitor["Country"],
        y=monitor["Effective FBEP"],
        marker_color=SKY,
        texttemplate="$%{y:.1f}",
        textposition="outside",
        cliponaxis=False,
        hovertemplate="%{x}<br>Effective FBEP: $%{y:.1f}/bbl<extra></extra>",
    ))
    fig.add_hline(
        y=horizon_brent,
        line_dash="dash",
        line_color=AMBER,
        annotation_text=f"Brent ${horizon_brent:.2f}",
        annotation_font_color=AMBER,
    )
    fig.update_layout(
        template="plotly_dark",
        height=430,
        yaxis_title="$/bbl",
        margin=dict(t=30, b=35),
        showlegend=False,
    )
    st.plotly_chart(fig, use_container_width=True)
    monitor_formats = {
        "Effective Export Curtailment": "{:.1%}",
        "Effective FBEP": "${:.1f}",
        "Fiscal Balance $Bn": "${:+,.1f}",
        "Fiscal Balance % GDP": "{:+.1f}%",
        "FBEP Gap vs Brent": "${:+.1f}",
    }
    st.dataframe(
        monitor[[
            "Country",
            "Effective Export Curtailment",
            "Effective FBEP",
            "Fiscal Balance $Bn",
            "Fiscal Balance % GDP",
            "FBEP Gap vs Brent",
        ]].style.format(monitor_formats),
        use_container_width=True,
    )

with tabs[1]:
    st.subheader("Dual-Chokepoint and Netback Simulator")
    shock = pd.DataFrame([
        shocked_country(
            country,
            row,
            horizon_brent,
            hormuz,
            red_sea,
            freight,
            nonoil_drag,
            saudi_all_in_pif=(pif_toggle and country == "Saudi Arabia"),
        )
        for country, row in baseline.iterrows()
    ])
    shock_colors = [
        CORAL if value < 0 else EMERALD
        for value in shock["Fiscal Balance % GDP"]
    ]
    balance_min = float(shock["Fiscal Balance % GDP"].min())
    balance_max = float(shock["Fiscal Balance % GDP"].max())
    balance_padding = max((balance_max - balance_min) * 0.08, 2.0)
    fig = go.Figure(go.Bar(
        x=shock["Fiscal Balance % GDP"],
        y=shock["Country"],
        orientation="h",
        marker_color=shock_colors,
        texttemplate="%{x:+.1f}%",
        textposition="outside",
        cliponaxis=False,
        hovertemplate="%{y}<br>Fiscal balance: %{x:+.1f}% GDP<extra></extra>",
    ))
    fig.update_layout(
        template="plotly_dark",
        height=440,
        xaxis=dict(range=[balance_min - balance_padding, balance_max + balance_padding]),
        xaxis_title="Fiscal balance (% GDP)",
        margin=dict(l=110, r=55, t=25, b=45),
        showlegend=False,
    )
    st.plotly_chart(fig, use_container_width=True)
    saudi_result = shock.loc[shock["Country"] == "Saudi Arabia"].iloc[0]
    st.metric("Saudi effective FBEP", f"${saudi_result['Effective FBEP']:.1f}/bbl")
    st.metric("Saudi fiscal balance", f"{saudi_result['Fiscal Balance % GDP']:+.1f}% GDP")

with tabs[2]:
    st.subheader("2027 Monte Carlo Fiscal Risk Lab")
    mean_brent = st.slider(
        "2027 average Brent mean", 65.0, 110.0,
        float(EIA_2027_BRENT_MEAN), 1.0, key="mc_brent_mean",
    )
    rho = st.slider(
        "Brent–disruption correlation", -0.5, 0.90,
        0.50, 0.05, key="mc_correlation",
    )
    summary, _, _ = run_monte_carlo(
        baseline,
        brent_mean=mean_brent,
        brent_vol=float(brent_summary.get("annualized_log_vol", 0.30)),
        correlation=rho,
        n_simulations=N_SIMULATIONS,
        seed=RANDOM_SEED,
    )
    summary_formats = {
        "Median FBEP ($/bbl)": "${:.1f}",
        "95th Percentile FBEP ($/bbl)": "${:.1f}",
        "Probability of Deficit (%)": "{:.1f}%",
        "Probability Severe Deficit >5% GDP (%)": "{:.1f}%",
        "Expected Fiscal Balance (% GDP)": "{:+.1f}%",
        "Expected Fiscal Balance ($Bn)": "${:+,.1f}",
        "Fiscal VaR95 ($Bn)": "${:,.1f}",
        "Fiscal VaR95 (% GDP)": "{:.1f}%",
        "Buffer Stress Probability (%)": "{:.1f}%",
    }
    st.dataframe(
        summary.style.format(summary_formats),
        use_container_width=True,
    )
    core = summary.loc[~summary["Sovereign"].str.contains("All-In")]
    fig = go.Figure(go.Bar(
        x=core["Sovereign"],
        y=core["Probability of Deficit (%)"],
        marker_color=AMBER,
        texttemplate="%{y:.1f}%",
        textposition="outside",
        cliponaxis=False,
        hovertemplate="%{x}<br>P(Deficit): %{y:.1f}%<extra></extra>",
    ))
    fig.update_layout(
        template="plotly_dark",
        height=380,
        yaxis=dict(title="Probability of deficit (%)", range=[0, 112]),
        margin=dict(t=25, b=55),
        showlegend=False,
    )
    st.plotly_chart(fig, use_container_width=True)

with tabs[3]:
    st.subheader("Sovereign Credit Scorecard & Debt")
    debt, scorecard = run_credit_scorecard(baseline, live_brent)

    positioning = {
        "Overweight": EMERALD,
        "Neutral / Selective": SKY,
        "Underweight": CORAL,
    }
    spread_fig = go.Figure()
    for display_label, color in positioning.items():
        subset = scorecard.loc[scorecard["Positioning Category"] == display_label]
        if subset.empty:
            continue
        spread_fig.add_trace(go.Scatter(
            x=subset["Resilience Score"],
            y=subset["Indicative USD Spread bps"],
            text=subset["Country"],
            mode="markers+text",
            textposition="top center",
            name=display_label,
            marker=dict(size=12, color=color, line=dict(color="#F8FAFC", width=1)),
            customdata=subset[["Fair-Value Spread bps", "Spread vs Fair bps"]],
            hovertemplate=(
                "%{text}<br>Resilience: %{x:.1f}<br>"
                "Indicative spread: %{y:.1f} bps<br>"
                "Fair value: %{customdata[0]:.1f} bps<br>"
                "Spread vs fair: %{customdata[1]:+.1f} bps<extra></extra>"
            ),
        ))
    score_x = np.linspace(0.0, 100.0, 101)
    spread_fig.add_trace(go.Scatter(
        x=score_x,
        y=scorecard.attrs["ols_intercept"] + scorecard.attrs["ols_slope"] * score_x,
        mode="lines",
        name="OLS fair value",
        line=dict(color=SLATE, dash="dash", width=2),
    ))
    spread_fig.update_layout(
        template="plotly_dark",
        title="Resilience Score vs. Indicative USD Credit Spreads (bps)",
        xaxis_title="Resilience score (0–100)",
        yaxis_title="Indicative USD spread (bps)",
        xaxis=dict(range=[0, 100]),
        height=420,
        margin=dict(t=65, b=45),
        legend_title="Positioning",
    )
    st.plotly_chart(spread_fig, use_container_width=True)

    country_colors = {
        "UAE": SKY,
        "Oman": EMERALD,
        "Qatar": AMBER,
        "Saudi Arabia": "#A78BFA",
        "Kuwait": CORAL,
        "Bahrain": "#14B8A6",
    }
    debt_fig = go.Figure()
    for _, row in debt.iterrows():
        country = row["Country"]
        debt_fig.add_trace(go.Scatter(
            x=[2025, 2026, 2027],
            y=[row["Debt/GDP 2025A"], row["Debt/GDP 2026E"], row["Debt/GDP 2027E Base"]],
            mode="lines+markers",
            name=country,
            line=dict(color=country_colors[country], width=2),
            marker=dict(size=8, color=country_colors[country]),
            hovertemplate="%{x}: %{y:.1f}% GDP<extra>" + country + "</extra>",
        ))
    debt_2027 = debt.sort_values("Debt/GDP 2027E Base")
    for index, (_, row) in enumerate(debt_2027.iterrows()):
        country = row["Country"]
        offset = (index - (len(debt_2027) - 1) / 2.0) * 2.5
        debt_fig.add_annotation(
            x=2027.1,
            y=float(row["Debt/GDP 2027E Base"]) + offset,
            text=country,
            showarrow=False,
            xanchor="left",
            font=dict(color=country_colors[country], size=11),
        )
    debt_fig.update_layout(
        template="plotly_dark",
        title="2025A–2027E Debt/GDP Trajectories",
        xaxis=dict(title="Year", tickmode="array", tickvals=[2025, 2026, 2027], range=[2024.8, 2029.0]),
        yaxis_title="Debt / GDP (%)",
        height=430,
        margin=dict(t=60, b=45, r=150),
        showlegend=False,
    )
    st.plotly_chart(debt_fig, use_container_width=True)

    scorecard_formats = {
        "Resilience Score": "{:.1f}",
        "Indicative USD Spread bps": "{:.1f} bps",
        "Fair-Value Spread bps": "{:.1f} bps",
        "Spread vs Fair bps": "{:+.1f} bps",
    }
    debt_formats = {
        "Debt/GDP 2025A": "{:.1f}%",
        "Debt/GDP 2026E": "{:.1f}%",
        "Debt/GDP 2027E Base": "{:.1f}%",
        "Debt/GDP 2027E Shock": "{:.1f}%",
        "Debt/GDP 2027E Retrenchment": "{:.1f}%",
        "SWF Drawdown Share": "{:.0%}",
    }
    st.dataframe(
        scorecard[[
            "Country",
            "Resilience Score",
            "Indicative USD Spread bps",
            "Fair-Value Spread bps",
            "Spread vs Fair bps",
            "Positioning",
        ]].style.format(scorecard_formats),
        use_container_width=True,
    )
    st.dataframe(
        debt.style.format(debt_formats),
        use_container_width=True,
    )
