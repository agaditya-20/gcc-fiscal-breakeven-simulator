"""Publication-grade GCC fiscal and sovereign credit charts."""

from __future__ import annotations

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from matplotlib.colors import TwoSlopeNorm
from matplotlib.lines import Line2D

from config import FIGURES_DIR, MATPLOTLIB_STYLE, PALETTE
from src.fbep_engine import uniform_curtailment_table

LOGGER = logging.getLogger(__name__)

CHART_BLUE = "#2563EB"
CHART_TEAL = "#0F766E"
CHART_GREEN = "#15803D"
CHART_RED = "#DC2626"
CHART_AMBER = "#D97706"
CHART_PURPLE = "#7C3AED"
CHART_CYAN = "#0891B2"
CHART_GRAY = "#475569"


def _style() -> None:
    sns.set_theme(style="whitegrid", context="notebook", font="DejaVu Sans")
    plt.rcParams.update(MATPLOTLIB_STYLE)
    plt.rcParams.update({"font.size": 9, "axes.labelsize": 10, "axes.titlesize": 12})


def plot_gcc_fbep_curtailment(baseline: pd.DataFrame, brent_summary: dict, base_matrix: pd.DataFrame) -> Path:
    _style()
    live = float(brent_summary["latest_brent"])
    table = uniform_curtailment_table(baseline, live).sort_values("FBEP 0%").reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(12, 7))
    cuts = ["FBEP 0%", "FBEP -15%", "FBEP -30%"]
    colors = [PALETTE["blue"], PALETTE["gold"], PALETTE["red"]]
    x = np.arange(len(table))
    width = 0.24
    for index, (column, color) in enumerate(zip(cuts, colors)):
        positions = x + (index - 1) * width
        bars = ax.bar(positions, table[column], width, label=column.replace("FBEP ", ""), color=color)
        ax.bar_label(
            bars,
            labels=[f"${value:.0f}" for value in table[column]],
            padding=3,
            fontsize=8,
        )
    ax.axhline(live, color=PALETTE["navy"], linestyle="--", linewidth=1.5)
    ax.annotate(
        f"FRED Brent\n${live:.2f}/bbl",
        xy=(1.0, live),
        xycoords=("axes fraction", "data"),
        xytext=(8, 0),
        textcoords="offset points",
        va="center",
        fontsize=8,
        color=PALETTE["navy"],
        bbox=dict(boxstyle="round,pad=0.35", fc="white", ec=PALETTE["navy"], alpha=0.95),
    )
    ax.set_xticks(x, table["Country"], rotation=16, ha="right")
    ax.set_ylabel("Effective fiscal breakeven ($/bbl)")
    ax.set_title("GCC Effective Fiscal Breakeven: Uniform Export Curtailment", loc="left")
    ax.set_ylim(0, float(table[cuts].to_numpy().max()) * 1.15)
    ax.legend(ncol=3, loc="upper left", frameon=False)
    fig.subplots_adjust(left=0.09, right=0.83, bottom=0.23, top=0.88)
    fig.text(
        0.01,
        0.015,
        "Source: Saudi MoF; GCC public budget / IMF-style calibrations; FRED DCOILBRENTEU.",
        fontsize=8,
    )
    path = FIGURES_DIR / "gcc_fbep_curtailment_sensitivity.png"
    fig.savefig(path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_saudi_heatmap(matrix_central: pd.DataFrame, matrix_all_in: pd.DataFrame) -> Path:
    _style()
    fig, axes = plt.subplots(1, 2, figsize=(15, 7.5))
    for ax, frame, title in (
        (axes[0], matrix_central, "Central Budget"),
        (axes[1], matrix_all_in, "All-In PIF Capex"),
    ):
        pivot = frame.pivot(index="Export Drop", columns="Brent", values="Fiscal Balance $Bn")
        gdp = frame.pivot(index="Export Drop", columns="Brent", values="Fiscal Balance % GDP")
        labels = pivot.copy().astype(object)
        for drop in pivot.index:
            for brent in pivot.columns:
                amount = float(pivot.loc[drop, brent])
                percent = float(gdp.loc[drop, brent])
                sign = "+" if amount >= 0 else "-"
                labels.loc[drop, brent] = f"{sign}${abs(amount):.1f}B\n({percent:+.1f}% GDP)"
        norm = TwoSlopeNorm(
            vmin=min(0.0, float(pivot.to_numpy().min())),
            vcenter=0.0,
            vmax=max(0.0, float(pivot.to_numpy().max())),
        )
        sns.heatmap(
            pivot,
            annot=labels,
            fmt="",
            cmap="RdYlGn",
            norm=norm,
            ax=ax,
            cbar=True,
            linewidths=0.35,
            linecolor="white",
            annot_kws={"fontsize": 8},
            cbar_kws={"label": "Fiscal balance ($Bn)"},
        )
        ax.set_title(title, loc="left")
        ax.set_xlabel("Brent ($/bbl)")
        ax.set_ylabel("Export drop")
        ax.set_yticklabels([f"{value:.0%}" for value in pivot.index], rotation=0)
    fig.suptitle("Saudi Arabia 2026E Price × Volume Fiscal Balance", x=0.04, ha="left", weight="bold")
    fig.subplots_adjust(left=0.07, right=0.97, bottom=0.20, top=0.87, wspace=0.30)
    fig.text(
        0.01,
        0.015,
        "7.50M b/d × 365 = 2.74B bbl/yr net fiscal-equivalent barrels; All-In PIF adds $61B off-budget capex.",
        fontsize=8,
    )
    path = FIGURES_DIR / "saudi_price_volume_heatmap.png"
    fig.savefig(path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_dual_chokepoint(severe_table: pd.DataFrame) -> Path:
    _style()
    frame = severe_table.sort_values("Fiscal Balance % GDP").reset_index(drop=True)
    fig, axes = plt.subplots(1, 2, figsize=(13, 7))
    curtailment = frame["Effective Export Curtailment"] * 100.0
    bars = axes[0].barh(frame["Country"], curtailment, color=PALETTE["red"])
    axes[0].bar_label(
        bars,
        labels=[f"{value:.1f}%" for value in curtailment],
        padding=4,
        fontsize=8,
    )
    axes[0].set_xlim(0, max(float(curtailment.max()) * 1.18, 1.0))
    axes[0].set_xlabel("Effective export curtailment (%)")
    axes[0].set_title("Severe dual-chokepoint export loss", loc="left")

    balances = frame["Fiscal Balance % GDP"]
    balance_colors = [PALETTE["red"] if value < 0 else PALETTE["green"] for value in balances]
    balance_bars = axes[1].barh(frame["Country"], balances, color=balance_colors)
    axes[1].bar_label(
        balance_bars,
        labels=[f"{value:+.1f}%" for value in balances],
        padding=4,
        fontsize=8,
    )
    span = max(float(balances.max() - balances.min()), 1.0)
    axes[1].set_xlim(float(balances.min()) - span * 0.14, float(balances.max()) + span * 0.18)
    axes[1].axvline(0, color=PALETTE["navy"], linewidth=1)
    axes[1].set_xlabel("Fiscal balance (% GDP)")
    axes[1].set_title("Fiscal balance under $110 Brent + shock", loc="left")

    fig.subplots_adjust(left=0.16, right=0.98, bottom=0.20, top=0.88, wspace=0.30)
    fig.text(
        0.01,
        0.015,
        "Scenario: 50% Hormuz, 45% Red Sea/Petroline, $6.50/bbl freight haircut, 6% non-oil revenue drag.",
        fontsize=8,
    )
    path = FIGURES_DIR / "dual_chokepoint_shock_impact.png"
    fig.savefig(path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_monte_carlo(summary: pd.DataFrame, draws: pd.DataFrame) -> Path:
    _style()
    fig, axes = plt.subplots(1, 2, figsize=(15, 7))
    core = summary.loc[~summary["Sovereign"].str.contains("All-In")].copy()
    core = core.sort_values("Probability of Deficit (%)")
    y = np.arange(len(core))
    probability = core["Probability of Deficit (%)"].to_numpy()
    var_gdp = core["Fiscal VaR95 (% GDP)"].to_numpy()
    axes[0].scatter(probability, y, s=60, color=PALETTE["navy"], zorder=3)
    ax2 = axes[0].twiny()
    ax2.scatter(var_gdp, y, s=58, color=PALETTE["red"], marker="s", zorder=3)
    for index, (deficit, var) in enumerate(zip(probability, var_gdp)):
        axes[0].annotate(f"{deficit:.1f}", (deficit, index), xytext=(0, -13), textcoords="offset points", ha="center", fontsize=7, color=PALETTE["navy"])
        ax2.annotate(f"{var:.1f}", (var, index), xytext=(0, 7), textcoords="offset points", ha="center", fontsize=7, color=PALETTE["red"])
    axes[0].set_yticks(y, core["Sovereign"])
    axes[0].set_xlim(0, max(float(probability.max()) * 1.13, 10.0))
    axes[0].set_xlabel("P(Deficit) (%) — Bottom Axis")
    ax2.set_xlim(0, max(float(var_gdp.max()) * 1.16, 5.0))
    ax2.set_xlabel("Fiscal VaR95 (% GDP) — Top Axis")
    axes[0].set_title("2027 fiscal risk summary", loc="left")
    axes[0].legend(
        handles=[
            Line2D([], [], marker="o", linestyle="None", color=PALETTE["navy"], label="P(Deficit) (%) — Bottom Axis"),
            Line2D([], [], marker="s", linestyle="None", color=PALETTE["red"], label="Fiscal VaR95 (% GDP) — Top Axis"),
        ],
        loc="lower right",
        frameon=False,
        fontsize=7,
    )

    saudi = draws.loc[draws["Sovereign"] == "Saudi Arabia"]
    bahrain = draws.loc[draws["Sovereign"] == "Bahrain"]
    scatter = axes[1].scatter(
        saudi["Brent Price"],
        saudi["Fiscal Balance % GDP"],
        s=14,
        alpha=0.55,
        c=saudi["Disruption Intensity"] * 100.0,
        cmap="YlOrRd",
        vmin=0,
        vmax=70,
        edgecolors="none",
    )
    axes[1].scatter(
        bahrain["Brent Price"],
        bahrain["Fiscal Balance % GDP"],
        s=18,
        alpha=0.75,
        color=CHART_CYAN,
        marker="D",
        edgecolors="white",
        linewidths=0.25,
    )
    colorbar = fig.colorbar(scatter, ax=axes[1], pad=0.02)
    colorbar.set_label("Chokepoint Disruption Intensity (%)")
    axes[1].axhline(0, color=PALETTE["navy"], linewidth=1)
    axes[1].set_xlabel("2027 average Brent ($/bbl)")
    axes[1].set_ylabel("Fiscal balance (% GDP)")
    axes[1].set_title("Price–volume paradox: 5,000 draws", loc="left")
    axes[1].legend(
        handles=[
            Line2D([], [], marker="o", linestyle="None", markerfacecolor=CHART_RED, markeredgecolor=CHART_RED, label="Saudi Arabia (color = disruption)"),
            Line2D([], [], marker="D", linestyle="None", markerfacecolor=CHART_CYAN, markeredgecolor="white", label="Bahrain"),
        ],
        loc="lower right",
        frameon=True,
        fontsize=8,
    )
    fig.subplots_adjust(left=0.12, right=0.92, bottom=0.21, top=0.87, wspace=0.42)
    fig.text(
        0.01,
        0.015,
        "Gaussian-copula rho=+0.50 links Brent to the elevated-risk regime; disruption severity reduces realized export volumes.",
        fontsize=8,
    )
    path = FIGURES_DIR / "monte_carlo_2027_fiscal_risk.png"
    fig.savefig(path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_resilience(scorecard: pd.DataFrame, debt: pd.DataFrame) -> Path:
    _style()
    fig, axes = plt.subplots(1, 2, figsize=(15, 7))
    tier_labels = {
        "Overweight": CHART_GREEN,
        "Neutral / Selective": CHART_BLUE,
        "Underweight": CHART_RED,
    }
    for display_label, color in tier_labels.items():
        subset = scorecard.loc[scorecard["Positioning Category"] == display_label]
        if subset.empty:
            continue
        axes[0].scatter(
            subset["Resilience Score"],
            subset["Indicative USD Spread bps"],
            s=75,
            color=color,
            edgecolors="white",
            linewidths=0.6,
            label=display_label,
            zorder=3,
        )
    label_offsets = {
        "UAE": (6, 8, "left"),
        "Oman": (-8, 9, "right"),
        "Qatar": (6, -14, "left"),
        "Saudi Arabia": (6, 9, "left"),
        "Kuwait": (6, -14, "left"),
        "Bahrain": (6, 8, "left"),
    }
    for _, row in scorecard.iterrows():
        dx, dy, align = label_offsets.get(row["Country"], (6, 6, "left"))
        axes[0].annotate(
            row["Country"],
            (row["Resilience Score"], row["Indicative USD Spread bps"]),
            xytext=(dx, dy),
            textcoords="offset points",
            ha=align,
            fontsize=10,
        )
    x = np.linspace(12, 98, 100)
    slope = scorecard.attrs.get("ols_slope", 0.0)
    intercept = scorecard.attrs.get("ols_intercept", 0.0)
    axes[0].plot(x, intercept + slope * x, color=CHART_GRAY, linestyle="--", linewidth=1.5, label="OLS fair value")
    axes[0].set_xlim(12, 98)
    axes[0].set_xlabel("Fiscal resilience score (0–100)")
    axes[0].set_ylabel("Indicative USD spread (bps)")
    axes[0].set_title("Resilience vs. sovereign credit spreads", loc="left")
    axes[0].legend(fontsize=8, frameon=False)

    country_colors = {
        "UAE": CHART_BLUE,
        "Oman": CHART_GREEN,
        "Qatar": CHART_AMBER,
        "Saudi Arabia": CHART_PURPLE,
        "Kuwait": CHART_RED,
        "Bahrain": CHART_CYAN,
    }
    for _, row in debt.iterrows():
        country = row["Country"]
        values = [row["Debt/GDP 2025A"], row["Debt/GDP 2026E"], row["Debt/GDP 2027E Base"]]
        axes[1].plot(
            [2025, 2026, 2027],
            values,
            marker="o",
            linewidth=1.7,
            markersize=5,
            label=country,
            color=country_colors[country],
        )
    endpoint_offsets = {
        "Oman": -18,
        "Kuwait": -7,
        "UAE": 5,
        "Saudi Arabia": 16,
        "Qatar": 27,
        "Bahrain": 0,
    }
    ordered_endpoints = debt.sort_values("Debt/GDP 2027E Base")
    for _, row in ordered_endpoints.iterrows():
        country = row["Country"]
        offset = endpoint_offsets[country]
        axes[1].annotate(
            country,
            (2027, row["Debt/GDP 2027E Base"]),
            xytext=(8, offset),
            textcoords="offset points",
            va="center",
            ha="left",
            fontsize=8,
            color=country_colors[country],
            arrowprops={
                "arrowstyle": "-",
                "color": country_colors[country],
                "linewidth": 0.8,
                "shrinkA": 0,
                "shrinkB": 2,
            },
        )
    axes[1].set_xlim(2024.8, 2028.0)
    axes[1].set_xticks([2025, 2026, 2027])
    axes[1].set_ylabel("Debt / GDP (%)")
    axes[1].set_title("Debt/GDP: 2025A–2027E Base normalization", loc="left")
    axes[1].legend(fontsize=7, ncol=2, frameon=False, loc="upper left")
    fig.subplots_adjust(left=0.09, right=0.96, bottom=0.20, top=0.88, wspace=0.30)
    fig.text(
        0.01,
        0.015,
        "Debt paths incorporate sovereign SWF drawdown ratios and low/high-buffer financing behavior.",
        fontsize=8,
    )
    path = FIGURES_DIR / "sovereign_resilience_vs_spreads.png"
    fig.savefig(path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return path


def generate_all_charts(
    baseline: pd.DataFrame,
    brent_summary: dict,
    central_matrix: pd.DataFrame,
    all_in_matrix: pd.DataFrame,
    severe_table: pd.DataFrame,
    mc_summary: pd.DataFrame,
    mc_draws: pd.DataFrame,
    scorecard: pd.DataFrame,
    debt: pd.DataFrame,
) -> list[Path]:
    """Generate all five required public portfolio charts."""
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    return [
        plot_gcc_fbep_curtailment(baseline, brent_summary, central_matrix),
        plot_saudi_heatmap(central_matrix, all_in_matrix),
        plot_dual_chokepoint(severe_table),
        plot_monte_carlo(mc_summary, mc_draws),
        plot_resilience(scorecard, debt),
    ]
