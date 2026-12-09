import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
TABLE_DIR = BASE_DIR / "results" / "tables"
FIGURE_DIR = BASE_DIR / "results" / "figures"

FIGURE_DIR.mkdir(parents=True, exist_ok=True)

# Load evaluation results
completeness = pd.read_csv(
    TABLE_DIR / "normalisation_completeness.csv"
)

genuine = pd.read_csv(
    TABLE_DIR / "genuine_budget_evaluation.csv"
)

alerts = pd.read_csv(
    TABLE_DIR / "controlled_alert_evaluation.csv"
)

revision = pd.read_csv(
    TABLE_DIR / "genuine_aws_revision_summary.csv"
)

latency = pd.read_csv(
    TABLE_DIR / "operational_latency_summary.csv"
)


# Figure 05: Completeness and date coverage
coverage = completeness.merge(
    genuine[["provider", "available_days"]],
    on="provider"
)

coverage["day10_coverage_pct"] = (
    coverage["available_days"] / 10 * 100
)

ax = coverage.set_index("provider")[
    ["completeness_pct", "day10_coverage_pct"]
].plot(
    kind="bar",
    figsize=(9, 5),
    rot=0
)

ax.set_title("Billing Completeness and Day-10 Coverage")
ax.set_xlabel("Cloud Provider")
ax.set_ylabel("Percentage (%)")
ax.set_ylim(0, 115)

ax.legend([
    "Normalisation completeness",
    "Day-10 date coverage"
])

for container in ax.containers:
    ax.bar_label(container, fmt="%.0f%%")

plt.tight_layout()
plt.savefig(
    FIGURE_DIR / "05_billing_completeness.png",
    dpi=300
)
plt.close()


# Figure 06: Controlled budget alert evaluation
ax = alerts.set_index("scenario")[
    ["monthly_budget", "projected_monthly_cost"]
].plot(
    kind="bar",
    figsize=(10, 6),
    rot=0
)

ax.set_title("Controlled Budget Early-Warning Evaluation")
ax.set_xlabel("Controlled Test Scenario")
ax.set_ylabel("Cost (USD)")
ax.set_ylim(0, 1250)

ax.legend([
    "Defined monthly budget",
    "Projected monthly cost"
])

for container in ax.containers:
    ax.bar_label(container, fmt="%.0f")

plt.tight_layout()
plt.savefig(
    FIGURE_DIR / "06_controlled_budget_evaluation.png",
    dpi=300
)
plt.close()


# Figure 07: Genuine AWS billing revision
row = revision.iloc[0]

capture_dates = [
    pd.to_datetime(row["original_capture"]).strftime("%d %B"),
    pd.to_datetime(row["latest_capture"]).strftime("%d %B")
]

usage_costs = [
    row["original_usage_cost_usd"],
    row["latest_usage_cost_usd"]
]

fig, ax = plt.subplots(figsize=(8, 5))

bars = ax.bar(capture_dates, usage_costs)

ax.set_title("Genuine AWS Billing Revision")
ax.set_xlabel("API Capture Date")
ax.set_ylabel("Usage Cost Before Credits (USD)")
ax.set_ylim(0, max(usage_costs) * 1.2)

ax.bar_label(bars, fmt="%.4f")

plt.tight_layout()
plt.savefig(
    FIGURE_DIR / "07_aws_billing_revision.png",
    dpi=300
)
plt.close()


# Figure 08: Operational latency (mean and sample standard deviation)
# Keep the measurement scopes separate; these durations are not additive.
labels = {
    "AWS API retrieval": "AWS API retrieval (live)",
    "Scheduled Lambda execution": "Scheduled Lambda (historical)",
    "multicloud_integration": "Integration (local)",
    "focus_normalisation": "Normalisation (local)",
    "budget_early_warning": "Early-warning (local)",
    "Complete local processing pipeline": "Complete pipeline (local)"
}

expected_runs = {
    "AWS API retrieval": 5,
    "Scheduled Lambda execution": 4,
    "multicloud_integration": 5,
    "focus_normalisation": 5,
    "budget_early_warning": 5,
    "Complete local processing pipeline": 5
}

if (latency["component"].duplicated().any()
        or set(latency["component"]) != set(expected_runs)
        or latency.set_index("component")["runs"].to_dict() != expected_runs):
    raise ValueError(
        "Expected six latency categories with the updated sample sizes. "
        "Run operational_evaluation.py first."
    )

latency["mean_seconds"] = latency["mean_ms"] / 1000
latency["std_seconds"] = latency["std_ms"] / 1000

if (latency[["mean_seconds", "std_seconds"]].isna().any().any()
        or (latency["mean_seconds"] <= 0).any()
        or (latency["std_seconds"] < 0).any()):
    raise ValueError("Invalid latency summary statistics")

latency["display_name"] = (
    latency["component"].map(labels)
    + ", n=" + latency["runs"].astype(str)
)
latency = latency.set_index("component").loc[list(labels)].reset_index()

fig, ax = plt.subplots(figsize=(11, 6))
bars = ax.barh(
    latency["display_name"],
    latency["mean_seconds"],
    xerr=latency["std_seconds"],
    capsize=4
)
ax.invert_yaxis()
ax.set_title("Operational Processing and Retrieval Latency")
ax.set_xlabel("Mean duration (seconds); error bars: ±1 sample SD")
upper = latency["mean_seconds"] + latency["std_seconds"]
lower = latency["mean_seconds"] - latency["std_seconds"]
ax.set_xlim(min(0, lower.min() * 1.1), upper.max() * 1.25)

for bar, mean, right in zip(bars, latency["mean_seconds"], upper):
    ax.annotate(
        f"{mean:.3f}",
        (right, bar.get_y() + bar.get_height() / 2),
        xytext=(5, 0), textcoords="offset points", va="center"
    )

plt.tight_layout()
plt.savefig(
    FIGURE_DIR / "08_operational_latency.png",
    dpi=300
)
plt.close()


# Display generated figures
print("\nFINAL OPERATIONAL VISUALISATIONS")
print("=" * 55)

for file in sorted(FIGURE_DIR.glob("*.png")):
    print(file.name)

print("\nAll visualisations generated successfully.")