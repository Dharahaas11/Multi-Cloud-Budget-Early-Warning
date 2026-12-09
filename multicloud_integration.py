import json
import pandas as pd
from pathlib import Path
from datetime import datetime
from decimal import Decimal
from time import perf_counter

# Project paths
BASE_DIR = Path(__file__).resolve().parent

AWS_FILE = BASE_DIR / "AWS_November_2026_API_Response.json"

AZURE_FILE = (
    BASE_DIR
    / "azure_cost_evidence_2026-11-24"
    / "azure_api_response_nov.json"
)

OUTPUT_DIR = BASE_DIR / "results" / "tables"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

start_time = perf_counter()

# Load original billing responses
with open(AWS_FILE, encoding="utf-8-sig") as file:
    aws_data = json.load(file, parse_float=Decimal)

with open(AZURE_FILE, encoding="utf-8-sig") as file:
    azure_data = json.load(file, parse_float=Decimal)

records = []

# Process AWS billing records
for row in aws_data["daily_costs"]:
    records.append({
        "provider": "AWS",
        "usage_date": row["date"],
        "currency": aws_data["currency"],
        "cost_metric": aws_data["metric"],
        "usage_cost": row["usage_cost_usd"],
        "credit": row["credit_usd"],
        "tax": row["tax_usd"],
        "other_cost": row["other_cost_usd"],
        "net_cost": row["net_cost_usd"],
        "reported_cost": row["net_cost_usd"],
        "estimated": row["estimated"],
        "data_status": row["data_status"],
        "data_source": "AWS_API_CAPTURE",
        "data_origin": "GENUINE"
    })

# Process Azure billing records
azure_columns = [
    column["name"]
    for column in azure_data["properties"]["columns"]
]

for row in azure_data["properties"]["rows"]:
    item = dict(zip(azure_columns, row))

    usage_date = datetime.strptime(
        str(item["UsageDate"]), "%Y%m%d"
    ).strftime("%Y-%m-%d")

    records.append({
        "provider": "Azure",
        "usage_date": usage_date,
        "currency": item["Currency"],
        "cost_metric": "PreTaxCost",
        "usage_cost": None,
        "credit": None,
        "tax": None,
        "other_cost": None,
        "net_cost": None,
        "reported_cost": item["PreTaxCost"],
        "estimated": None,
        "data_status": "REPORTED",
        "data_source": "AZURE_HISTORICAL_API",
        "data_origin": "GENUINE"
    })

# Create integrated dataset
df = pd.DataFrame(records)

df["usage_date"] = pd.to_datetime(df["usage_date"])

df = df.sort_values(
    ["provider", "usage_date"]
).reset_index(drop=True)

# Check for duplicate provider-day records
duplicates = df.duplicated(
    subset=["provider", "usage_date", "currency"]
).sum()

if duplicates > 0:
    raise ValueError("Duplicate billing records detected")

# Save integrated billing dataset
output_file = OUTPUT_DIR / "multicloud_billing_integrated.csv"

df.to_csv(output_file, index=False)

duration_ms = (perf_counter() - start_time) * 1000

# Display integration results
print("\nMULTI-CLOUD BILLING INTEGRATION")
print("=" * 55)

print("AWS input records:", len(aws_data["daily_costs"]))
print("Azure input records:",
      len(azure_data["properties"]["rows"]))

print("Integrated records:", len(df))
print("Duplicate records:", duplicates)

print("\nRecords by provider:")
print(df.groupby("provider").size())

print("\nCurrencies:")
print(df.groupby(["provider", "currency"]).size())

print("\nIntegrated dataset:")
print(df.to_string(index=False))

print("\nProcessing duration (ms):",
      round(duration_ms, 3))

print("\nOutput saved to:", output_file)
print("\nIntegration completed successfully.")