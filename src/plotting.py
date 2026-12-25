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

from config import FIGURES_DIR, MATPLOTLIB_STYLE, PALETTE
from src.fbep_engine import uniform_curtailment_table

LOGGER = logging.getLogger(__name__)


def _style() -> None:
    plt.rcParams.update(MATPLOTLIB_STYLE)
    sns.set_theme(style="whitegrid", context="talk", font="DejaVu Sans")


def plot_gcc_fbep_curtailment(baseline: pd.DataFrame, brent_summary: dict, base_matrix: pd.DataFrame) -> Path:
    _style()
    live = float(brent_summary["latest_brent"])
    table = uniform_curtailment_table(baseline, live)
    fig, ax = plt.subplots(figsize=(12, 7), layout="constrained")
    cuts = ["FBEP 0%", "FBEP -15%", "FBEP -30%"]
    x = np.arange(len(table))
    width = 0.24
    for i, (column, color) in enumerate(zip(cuts, [PALETTE["blue"], PALETTE["gold"], PALETTE["red"]])):
        ax.bar(x + (i - 1) * width, table[column], width, label=column.replace("FBEP ", ""), color=color)
    ax.axhline(live, color=PALETTE["navy"], linestyle="--", linewidth=1.5, label=f"FRED Brent {brent_summary['latest_date']}: ${live:.2f}")
    ax.set_xticks(x, table["Country"], rotation=20, ha="right")
    ax.set_ylabel("Effective fiscal breakeven ($/bbl)")
    ax.set_title("GCC Effective Fiscal Breakeven: Uniform Export Curtailment", loc="left")
    ax.legend(ncol=4)
    fig.text(0.01, 0.01, "Source: Saudi MoF; UAE/Oman/Qatar/Kuwait/Bahrain public budget/IMF-style calibrations; FRED DCOILBRENTEU.", fontsize=8)
    path = FIGURES_DIR / "gcc_fbep_curtailment_sensitivity.png"
    fig.savefig(path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_saudi_heatmap(matrix_central: pd.DataFrame, matrix_all_in: pd.DataFrame) -> Path:
    _style()
    fig, axes = plt.subplots(1, 2, figsize=(14, 6), layout="constrained")
    for ax, frame, title in ((axes[0], matrix_central, "Central Budget"), (axes[1], matrix_all_in, "All-In PIF Capex")):
        pivot = frame.pivot(index="Export Drop", columns="Brent", values="Fiscal Balance $Bn")
        sns.heatmap(pivot, annot=True, fmt=".1f", cmap="RdYlGn", center=0, ax=ax, cbar=True, cbar_kws={"label": "$Bn"})
        ax.set_title(title, loc="left")
        ax.set_xlabel("Brent ($/bbl)")
        ax.set_ylabel("Export drop")
        ax.set_yticklabels([f"{value:.0%}" for value in pivot.index], rotation=0)
    fig.suptitle("Saudi Arabia 2026E Price × Volume Fiscal Balance", x=0.01, ha="left", weight="bold")
    fig.text(0.01, 0.01, "Central budget: 7.50M b/d × 0.8046 × 365. All-in PIF: $61B incremental financing view.", fontsize=8)
    path = FIGURES_DIR / "saudi_price_volume_heatmap.png"
    fig.savefig(path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_dual_chokepoint(severe_table: pd.DataFrame) -> Path:
    _style()
    frame = severe_table.sort_values("Fiscal Balance % GDP")
    fig, axes = plt.subplots(1, 2, figsize=(13, 7), layout="constrained")
    axes[0].barh(frame["Country"], frame["Effective Export Curtailment"] * 100.0, color=PALETTE["red"])
    axes[0].set_xlabel("Effective export curtailment (%)")
    axes[0].set_title("Severe dual-chokepoint export loss", loc="left")
    axes[1].barh(frame["Country"], frame["Fiscal Balance % GDP"], color=[PALETTE["red"] if x < 0 else PALETTE["green"] for x in frame["Fiscal Balance % GDP"]])
    axes[1].axvline(0, color=PALETTE["navy"], linewidth=1)
    axes[1].set_xlabel("Fiscal balance (% GDP)")
    axes[1].set_title("Fiscal balance under $110 Brent + shock", loc="left")
    fig.text(0.01, 0.01, "Scenario: 50% Hormuz, 45% Red Sea/Petroline, $6.50/bbl freight haircut, 6% non-oil revenue drag.", fontsize=8)
    path = FIGURES_DIR / "dual_chokepoint_shock_impact.png"
    fig.savefig(path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_monte_carlo(summary: pd.DataFrame, draws: pd.DataFrame) -> Path:
    _style()
    fig, axes = plt.subplots(1, 2, figsize=(15, 7), layout="constrained")
    core = summary.loc[~summary["Sovereign"].str.contains("All-In")].copy()
    core = core.sort_values("Probability of Deficit (%)")
    y = np.arange(len(core))
    axes[0].scatter(core["Probability of Deficit (%)"], y, s=80, color=PALETTE["navy"], label="P(Deficit)")
    ax2 = axes[0].twiny()
    ax2.scatter(core["Fiscal VaR95 (% GDP)"], y, s=80, color=PALETTE["red"], marker="s", label="95th percentile financing need")
    axes[0].set_yticks(y, core["Sovereign"])
    axes[0].set_xlabel("P(Deficit) (%)")
    ax2.set_xlabel("Fiscal VaR95 (% GDP)")
    axes[0].set_title("2027 fiscal risk summary", loc="left")

    saudi = draws.loc[draws["Sovereign"] == "Saudi Arabia"]
    bahrain = draws.loc[draws["Sovereign"] == "Bahrain"]
    axes[1].scatter(saudi["Brent Price"], saudi["Fiscal Balance % GDP"], s=12, alpha=0.25, c=saudi["Hormuz Disruption"], cmap="YlOrRd", label="Saudi Arabia")
    axes[1].scatter(bahrain["Brent Price"], bahrain["Fiscal Balance % GDP"], s=12, alpha=0.25, color=PALETTE["blue"], label="Bahrain")
    axes[1].axhline(0, color=PALETTE["navy"], linewidth=1)
    axes[1].set_xlabel("2027 average Brent ($/bbl)")
    axes[1].set_ylabel("Fiscal balance (% GDP)")
    axes[1].set_title("Price–volume paradox: 5,000 draws", loc="left")
    axes[1].legend()
    fig.text(0.01, 0.01, "Gaussian copula correlation rho=+0.50; high Brent coincides with higher disruptions and lower export volumes.", fontsize=8)
    path = FIGURES_DIR / "monte_carlo_2027_fiscal_risk.png"
    fig.savefig(path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_resilience(scorecard: pd.DataFrame, debt: pd.DataFrame) -> Path:
    _style()
    fig, axes = plt.subplots(1, 2, figsize=(15, 7), layout="constrained")
    axes[0].scatter(scorecard["Resilience Score"], scorecard["Indicative USD Spread bps"], s=90, color=PALETTE["blue"])
    for _, row in scorecard.iterrows():
        axes[0].annotate(row["Country"], (row["Resilience Score"], row["Indicative USD Spread bps"]), xytext=(4, 4), textcoords="offset points", fontsize=8)
    x = np.linspace(scorecard["Resilience Score"].min(), scorecard["Resilience Score"].max(), 100)
    slope = scorecard.attrs.get("ols_slope", 0.0)
    intercept = scorecard.attrs.get("ols_intercept", 0.0)
    axes[0].plot(x, intercept + slope * x, color=PALETTE["red"], linestyle="--", label="OLS fair value")
    axes[0].set_xlabel("Fiscal resilience score (0–100)")
    axes[0].set_ylabel("Indicative USD spread (bps)")
    axes[0].set_title("Resilience vs. sovereign credit spreads", loc="left")
    axes[0].legend()

    for _, row in debt.iterrows():
        country = row["Country"]
        values = [row["Debt/GDP 2025A"], row["Debt/GDP 2026E"], row["Debt/GDP 2027E Base"]]
        color = PALETTE["red"] if country == "Bahrain" else (PALETTE["teal"] if "Debt" not in country else PALETTE["blue"])
        axes[1].plot([2025, 2026, 2027], values, marker="o", linewidth=1.2, label=country, color=color)
    axes[1].set_xticks([2025, 2026, 2027])
    axes[1].set_ylabel("Debt / GDP (%)")
    axes[1].set_title("Debt/GDP: 2025A–2027E Base normalization", loc="left")
    axes[1].legend(fontsize=7, ncol=2)
    fig.text(0.01, 0.01, "Debt paths incorporate sovereign SWF drawdown ratios and low/high-buffer financing behavior.", fontsize=8)
    path = FIGURES_DIR / "sovereign_resilience_vs_spreads.png"
    fig.savefig(path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return path


def generate_all_charts(baseline: pd.DataFrame, brent_summary: dict, central_matrix: pd.DataFrame, all_in_matrix: pd.DataFrame, severe_table: pd.DataFrame, mc_summary: pd.DataFrame, mc_draws: pd.DataFrame, scorecard: pd.DataFrame, debt: pd.DataFrame) -> list[Path]:
    """Generate all five required public portfolio charts."""
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    return [
        plot_gcc_fbep_curtailment(baseline, brent_summary, central_matrix),
        plot_saudi_heatmap(central_matrix, all_in_matrix),
        plot_dual_chokepoint(severe_table),
        plot_monte_carlo(mc_summary, mc_draws),
        plot_resilience(scorecard, debt),
    ]
