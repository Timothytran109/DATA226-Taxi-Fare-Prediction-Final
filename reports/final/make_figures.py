"""Draw the two report figures from figures recorded in docs/FINAL_RESULTS.md.

Run: python reports/final/make_figures.py  (needs matplotlib)
Writes reports/final/figures/system_architecture.png and zone_volume_mae.png.
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

OUT = Path(__file__).resolve().parent / "figures"
OUT.mkdir(exist_ok=True)
plt.rcParams["font.family"] = "Liberation Serif"

TEXT = "#191919"
MUTED = "#666666"
DATA_FILL, DATA_EDGE = "#e8f1f2", "#0f6b7a"
MODEL_FILL, MODEL_EDGE = "#fdf1dc", "#c78a1f"
SERVE_FILL, SERVE_EDGE = "#0f6b7a", "#0b4f5a"
FUTURE_EDGE = "#7e57c2"


def box(ax, x, y, w, h, title, body, kind):
    fill, edge, color = {
        "data": (DATA_FILL, DATA_EDGE, TEXT),
        "model": (MODEL_FILL, MODEL_EDGE, TEXT),
        "serve": (SERVE_FILL, SERVE_EDGE, "#ffffff"),
        "future": ("#ffffff", FUTURE_EDGE, MUTED),
    }[kind]
    ax.add_patch(
        FancyBboxPatch(
            (x, y), w, h,
            boxstyle="round,pad=0.02,rounding_size=0.08",
            facecolor=fill, edgecolor=edge, linewidth=1.2,
            linestyle="--" if kind == "future" else "-",
        )
    )
    ax.text(x + w / 2, y + h - 0.16, title, ha="center", va="top", fontsize=10.5, weight="bold", color=color)
    ax.text(x + w / 2, y + h - 0.48, body, ha="center", va="top", fontsize=8.6, color=color, linespacing=1.25)
    return (x, y, w, h)


def arrow(ax, start, end, dashed=False, color="#4d4d4d"):
    ax.add_patch(
        FancyArrowPatch(
            start, end, arrowstyle="-|>", mutation_scale=11, linewidth=1.1,
            color=color, linestyle="--" if dashed else "-", shrinkA=2, shrinkB=2,
        )
    )


def right(b):
    return (b[0] + b[2], b[1] + b[3] / 2)


def left(b):
    return (b[0], b[1] + b[3] / 2)


def top(b):
    return (b[0] + b[2] / 2, b[1] + b[3])


def bottom(b):
    return (b[0] + b[2] / 2, b[1])


def system_architecture():
    fig, ax = plt.subplots(figsize=(11, 6.2))
    ax.set_xlim(0, 16)
    ax.set_ylim(0, 9)
    ax.axis("off")

    w, h = 2.9, 1.75
    src = box(ax, 0.2, 6.6, w, h, "NYC TLC source",
              "14 monthly Yellow Taxi\nParquet files, 2023-01 to\n2024-02, plus zone lookup", "data")
    ing = box(ax, 0.2, 4.0, w, h, "Ingestion",
              "Source manifests,\nSHA-256 receipts,\nraw files kept unchanged", "data")
    clean = box(ax, 4.0, 4.0, w, h, "Spark cleaning",
                "Eligibility rules; every row\nkept as accepted or\nquarantined with a reason", "data")
    store = box(ax, 4.0, 6.6, w, h, "clean_trips (Parquet)",
                "Partitioned by source_month\n43,871,310 accepted\n411,066 quarantined", "data")
    fare_rows = box(ax, 7.8, 6.6, w, h, "Fare rows",
                    "Geographic drop-off,\nfinite fare > 0\nzone IDs + calendar", "data")
    grid = box(ax, 7.8, 4.0, w, h, "Zone-hour grid",
               "263 zones x every hour\nlags 1h / 24h / 168h\n2023 zone-hour mean", "data")
    train = box(ax, 7.8, 1.2, w, h, "Spark MLlib training",
                "Train 2023, validate Jan 2024,\ntest Feb 2024; baselines,\nlinear regression, GBT", "model")
    art = box(ax, 11.6, 1.2, w, h, "Model artifacts",
              "Saved pipelines, route\nmedians, predictions,\nreport.json", "model")
    mlf = box(ax, 4.0, 1.2, w, h, "MLflow tracking",
              "Fare run: 49 params, 8 metrics\nDemand run: 61 params,\n16 metrics", "model")
    api = box(ax, 11.6, 4.0, w, h, "FastAPI service",
              "Demand forecasts, live\nrecompute, fare estimate,\nsummary (port 8010)", "serve")
    ui = box(ax, 11.6, 6.6, w, h, "Streamlit dashboard",
             "Demand forecast, Live\nprediction, Fare estimate,\nModel scorecard", "serve")

    arrow(ax, bottom(src), top(ing))
    arrow(ax, right(ing), left(clean))
    arrow(ax, top(clean), bottom(store))
    arrow(ax, right(store), left(fare_rows))
    arrow(ax, right(clean), left(grid))
    xr, ym = fare_rows[0] + w, fare_rows[1] + h / 2
    ty = train[1] + h
    ax.plot([xr, xr + 0.3, xr + 0.3, xr - 0.4], [ym, ym, ty + 0.3, ty + 0.3], color="#4d4d4d", lw=1.1)
    arrow(ax, (xr - 0.4, ty + 0.3), (xr - 0.4, ty))
    arrow(ax, bottom(grid), top(train))
    arrow(ax, right(train), left(art))
    arrow(ax, left(train), right(mlf))
    arrow(ax, top(art), bottom(api))
    arrow(ax, top(api), bottom(ui))

    fut = box(ax, 0.2, 1.2, w, h, "Future work",
              "Kafka replay + Structured\nStreaming for final models;\nscheduled retraining", "future")
    arrow(ax, right(fut), left(mlf), dashed=True, color=FUTURE_EDGE)

    ax.text(0.2, 0.55, "Docker image and hash-locked requirements wrap every Spark step; "
            "GitHub Actions runs the unit tests.", fontsize=8.8, color=MUTED, style="italic")
    legend = [("Data and processing", DATA_FILL, DATA_EDGE), ("Modeling and tracking", MODEL_FILL, MODEL_EDGE),
              ("Serving", SERVE_FILL, SERVE_EDGE), ("Not implemented", "#ffffff", FUTURE_EDGE)]
    for i, (label, fill, edge) in enumerate(legend):
        x = 0.2 + i * 3.4
        ax.add_patch(FancyBboxPatch((x, 8.62), 0.32, 0.22, boxstyle="round,pad=0.01", facecolor=fill,
                                    edgecolor=edge, linestyle="--" if label == "Not implemented" else "-"))
        ax.text(x + 0.45, 8.73, label, va="center", fontsize=9, color=TEXT)
    fig.savefig(OUT / "system_architecture.png", dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def zone_volume_mae():
    # Test MAE by zone volume, February 2024 (docs/FINAL_RESULTS.md section 6).
    buckets = ["< 1\n(178 zones,\n1.1% of pickups)", "1 to 10\n(34 zones,\n2.3%)", "10 to 50\n(18 zones,\n11.8%)",
               "50 to 100\n(15 zones,\n25.7%)", "100 or more\n(18 zones,\n59.1%)"]
    weekly = [0.336, 1.928, 7.916, 15.718, 25.793]
    linear = [0.612, 1.753, 6.564, 13.663, 23.817]
    gbt = [0.300, 1.623, 6.788, 13.506, 30.974]
    lin_ratio = [l / w for l, w in zip(linear, weekly)]
    gbt_ratio = [g / w for g, w in zip(gbt, weekly)]

    fig, ax = plt.subplots(figsize=(8.2, 4.4))
    x = range(len(buckets))
    bw = 0.36
    series = [("Linear regression (served)", lin_ratio, "#257de0", -bw / 2 - 0.01),
              ("Gradient-boosted trees", gbt_ratio, "#f47230", bw / 2 + 0.01)]
    for label, vals, color, off in series:
        bars = ax.bar([i + off for i in x], vals, bw, color=color, label=label, zorder=3)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v + 0.03 if abs(v - 1) > 0.12 else max(v, 1) + 0.04, f"{v:.2f}", ha="center", va="bottom",
                    fontsize=8.5, color=TEXT)
    ax.axhline(1.0, color=TEXT, lw=1.2, ls="--", zorder=4, label="Weekly baseline (= 1.00)")
    ax.set_xticks(list(x))
    ax.set_xticklabels(buckets, fontsize=8.6, color=TEXT)
    ax.set_xlabel("Zone volume: mean pickups per hour in February 2024", fontsize=9.5, color=TEXT)
    ax.set_ylabel("Test MAE relative to weekly baseline\n(lower is better)", fontsize=9.5, color=TEXT)
    ax.set_ylim(0, 2.0)
    ax.grid(axis="y", color="#e6e6e6", zorder=0)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#999999")
    ax.tick_params(colors=MUTED)
    ax.legend(frameon=False, fontsize=9, loc="upper right")
    fig.savefig(OUT / "zone_volume_mae.png", dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    system_architecture()
    zone_volume_mae()
    print("wrote", sorted(p.name for p in OUT.glob("*.png")))
