"""Project constants and institutional visualization style."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
DATA_RAW_DIR = PROJECT_ROOT / "data" / "raw"
DATA_PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
FIGURES_DIR = PROJECT_ROOT / "outputs" / "figures"
REPORTS_DIR = PROJECT_ROOT / "outputs" / "reports"

N_SIMULATIONS = 5_000
RANDOM_SEED = 42
EIA_2027_BRENT_MEAN = 86.0
END_YEAR = 2027

FRED_SERIES = {
    "BRENT": "DCOILBRENTEU",
}
FRED_BRENT_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DCOILBRENTEU"

for directory in (DATA_RAW_DIR, DATA_PROCESSED_DIR, FIGURES_DIR, REPORTS_DIR):
    directory.mkdir(parents=True, exist_ok=True)

PALETTE = {
    "navy": "#12324A",
    "blue": "#2F75B5",
    "teal": "#3AAFA9",
    "gold": "#D6A84B",
    "red": "#C44E52",
    "green": "#4F8A65",
    "gray": "#687780",
    "light": "#EAF0F3",
}

MATPLOTLIB_STYLE = {
    "figure.dpi": 300,
    "savefig.dpi": 300,
    "font.family": "DejaVu Sans",
    "axes.titleweight": "bold",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.alpha": 0.25,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
}
