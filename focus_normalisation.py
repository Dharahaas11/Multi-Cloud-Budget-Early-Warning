import json
import pandas as pd
from pathlib import Path
from decimal import Decimal
from time import perf_counter

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "results" / "tables"

INPUT_FILE = OUTPUT_DIR / "multicloud_billing_integrated.csv"

start_time = perf_counter()

# Load integrated billing data
df = pd.read_csv(
    INPUT_FILE,
    dtype=str,
    keep_default_na=False
)

# Load original source responses for completeness checks
with open(
    BASE_DIR / "AWS_November_2026_API_Response.json",
    encoding="utf-8-sig"
) as file:
    aws_source = json.load(file)

with open(
    BASE_DIR / "azure_cost_evidence_2026-11-24"
    / "azure_api_response_nov.json",
    encoding="utf-8-sig"
) as file:
    azure_source = json.load(file)

source_counts = {
    "AWS": len(aws_source["daily_costs"]),
    "Azure": len(azure_source["properties"]["rows"])
}

normalised_records = []
rejected_records = []

# Normalise each provider-day observation
for _, row in df.iterrows():

    try:
        provider = row["provider"]
        currency = row["currency"]

        if provider not in ["AWS", "Azure"]:
            raise ValueError("Unknown provider")

        if row["data_status"] != "REPORTED":
            raise ValueError("Billing record unavailable")

        if not currency:
            raise ValueError("Missing currency")

        charge_date = pd.to_datetime(
            row["usage_date"],
            format="%Y-%m-%d",
            errors="raise"
        )

        reported_cost = Decimal(row["reported_cost"])

        if not reported_cost.is_finite():
            raise ValueError("Invalid reported cost")

        # Select the provider-specific analysis cost
        if provider == "AWS":

            analysis_cost = Decimal(row["usage_cost"])
            cost_basis = "AWS_USAGE_BEFORE_CREDITS"

            # Check AWS cost reconciliation
            calculated_net = (
                Decimal(row["usage_cost"])
                + Decimal(row["credit"])
                + Decimal(row["tax"])
                + Decimal(row["other_cost"])
            )

            if abs(
                calculated_net - reported_cost
            ) > Decimal("0.00000001"):
                raise ValueError("AWS cost reconciliation failed")

        else:
            analysis_cost = reported_cost
            cost_basis = "AZURE_REPORTED_PRETAX_COST"

        if not analysis_cost.is_finite():
            raise ValueError("Invalid analysis cost")

        normalised_records.append({
            "ProviderName": provider,
            "BillingCurrency": currency,

            "ChargePeriodStart":
                charge_date.strftime("%Y-%m-%d"),

            "ChargePeriodEnd":
                (charge_date + pd.Timedelta(days=1))
                .strftime("%Y-%m-%d"),

            "x_AnalysisMonth":
                charge_date.strftime("%Y-%m"),

            "x_OriginalCostMetric": row["cost_metric"],
            "x_UsageCost": row["usage_cost"],
            "x_Credit": row["credit"],
            "x_Tax": row["tax"],
            "x_OtherCost": row["other_cost"],
            "x_NetCost": row["net_cost"],
            "x_ReportedCost": str(reported_cost),
            "x_AnalysisCost": str(analysis_cost),
            "x_AnalysisCostBasis": cost_basis,
            "x_Estimated": row["estimated"],
            "x_DataStatus": row["data_status"],
            "x_DataSource": row["data_source"],
            "x_DataOrigin": row["data_origin"]
        })

    except (ValueError, ArithmeticError) as error:

        rejected_records.append({
            "provider": row["provider"],
            "usage_date": row["usage_date"],
            "reason": str(error)
        })

# Create normalised dataset
normalised_df = pd.DataFrame(normalised_records)

if normalised_df.empty:
    raise ValueError("No valid billing records")

# Check duplicate records
duplicates = normalised_df.duplicated(
    subset=[
        "ProviderName",
        "BillingCurrency",
        "ChargePeriodStart"
    ]
).sum()

if duplicates > 0:
    raise ValueError("Duplicate normalised records detected")

# Save normalised billing records
normalised_file = (
    OUTPUT_DIR / "focus_normalised_billing.csv"
)

normalised_df.to_csv(normalised_file, index=False)

# Calculate completeness by provider
audit_records = []

for provider, source_count in source_counts.items():

    valid_count = int(
        (normalised_df["ProviderName"] == provider).sum()
    )

    completeness = (
        valid_count / source_count * 100
        if source_count > 0 else None
    )

    audit_records.append({
        "provider": provider,
        "source_records": source_count,
        "valid_normalised_records": valid_count,
        "unprocessed_records": source_count - valid_count,
        "completeness_pct": completeness
    })

audit_df = pd.DataFrame(audit_records)

audit_df.to_csv(
    OUTPUT_DIR / "normalisation_completeness.csv",
    index=False
)

# Save rejected-record audit
pd.DataFrame(
    rejected_records,
    columns=["provider", "usage_date", "reason"]
).to_csv(
    OUTPUT_DIR / "normalisation_rejected_records.csv",
    index=False
)

duration_ms = (perf_counter() - start_time) * 1000

# Display results
print("\nFOCUS-INFORMED BILLING NORMALISATION")
print("=" * 55)

print("Original source records:", sum(source_counts.values()))
print("Integrated input records:", len(df))
print("Normalised records:", len(normalised_df))
print("Rejected records:", len(rejected_records))
print("Duplicate records:", duplicates)

print("\nCOMPLETENESS EVALUATION")
print(audit_df.to_string(index=False))

print("\nCOST SUMMARY BY PROVIDER AND CURRENCY")

for (provider, currency), group in normalised_df.groupby(
    ["ProviderName", "BillingCurrency"]
):

    total = sum(
        (Decimal(value) for value in group["x_AnalysisCost"]),
        Decimal("0")
    )

    print(provider, currency, ":", total)

print("\nProcessing duration (ms):", round(duration_ms, 3))

print("\nOutput saved to:", normalised_file)
print("\nNormalisation completed successfully.")