import json
import math
import sys
import subprocess
import pandas as pd
from pathlib import Path
from time import perf_counter

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "results" / "tables"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

measurements = []

# 1. Genuine AWS API retrieval latency
aws_files = [
    "AWS_November_2026_API_Response.json",
    "AWS_November_2026_Verification_Response.json",
    "AWS_November_2026_Latency_Test_03.json",
    "AWS_November_2026_Latency_Test_04.json",
    "AWS_November_2026_Latency_Test_05.json"
]

seen_timestamps = set()

for run, filename in enumerate(aws_files, start=1):
    with open(BASE_DIR / filename, encoding="utf-8-sig") as file:
        response = json.load(file)

    if (
        response["status"] != "OK"
        or response["data_source"] != "AWS_COST_EXPLORER"
        or response["start_date"] != "2026-11-01"
        or response["end_date_exclusive"] != "2026-12-01"
        or response["metric"] != "UnblendedCost"
    ):
        raise ValueError(f"Unexpected AWS response: {filename}")

    timestamp = pd.to_datetime(response["timestamp"], utc=True)
    duration = float(response["retrieval_duration_ms"])

    if pd.isna(timestamp) or timestamp in seen_timestamps:
        raise ValueError(f"Missing or duplicate capture: {filename}")
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError(f"Invalid retrieval duration: {filename}")

    seen_timestamps.add(timestamp)

    measurements.append({
        "component": "AWS API retrieval",
        "run": run,
        "data_origin": "GENUINE",
        "measurement_scope": "LIVE_API_CAPTURE",
        "duration_ms": duration,
        "capture_timestamp": response["timestamp"],
        "source_file": filename
    })

# 2. Historical scheduled Lambda execution latency
scheduled_file = (
    BASE_DIR / "evidence" / "AWS_Scheduled_Lambda_Latency_23_26_Nov.csv"
)

scheduled = pd.read_csv(scheduled_file, encoding="utf-8-sig")
scheduled["@timestamp"] = pd.to_datetime(scheduled["@timestamp"], utc=True)
scheduled["@duration"] = pd.to_numeric(scheduled["@duration"], errors="raise")
scheduled = scheduled.sort_values("@timestamp")

expected_dates = [
    "2026-11-23", "2026-11-24", "2026-11-25", "2026-11-26"
]

if (
    len(scheduled) != 4
    or scheduled["@requestId"].isna().any()
    or scheduled["@requestId"].duplicated().any()
    or scheduled["@timestamp"].dt.strftime("%Y-%m-%d").tolist() != expected_dates
    or not scheduled["@duration"].map(
        lambda value: math.isfinite(value) and value > 0
    ).all()
):
    raise ValueError("Unexpected scheduled Lambda log records")

for run, (_, row) in enumerate(scheduled.iterrows(), start=1):
    measurements.append({
        "component": "Scheduled Lambda execution",
        "run": run,
        "data_origin": "GENUINE",
        "measurement_scope": "HISTORICAL_SCHEDULED_EXECUTION",
        "duration_ms": row["@duration"],
        "capture_timestamp": row["@timestamp"].isoformat(),
        "source_file": scheduled_file.name
    })

# 3. Local billing processing pipeline
scripts = [
    "multicloud_integration.py",
    "focus_normalisation.py",
    "budget_early_warning.py"
]

number_of_runs = 5

for run in range(1, number_of_runs + 1):
    print(f"Running local pipeline test {run}/{number_of_runs}")
    pipeline_start = perf_counter()

    for script in scripts:
        start = perf_counter()

        subprocess.run(
            [sys.executable, str(BASE_DIR / script)],
            cwd=BASE_DIR,
            capture_output=True,
            text=True,
            check=True
        )

        duration = (perf_counter() - start) * 1000

        measurements.append({
            "component": script.replace(".py", ""),
            "run": run,
            "data_origin": "MIXED",
            "measurement_scope": "LOCAL_SCRIPT_EXECUTION",
            "duration_ms": round(duration, 3),
            "capture_timestamp": "",
            "source_file": script
        })

    pipeline_duration = (perf_counter() - pipeline_start) * 1000

    measurements.append({
        "component": "Complete local processing pipeline",
        "run": run,
        "data_origin": "MIXED",
        "measurement_scope": "LOCAL_PIPELINE_EXECUTION",
        "duration_ms": round(pipeline_duration, 3),
        "capture_timestamp": "",
        "source_file": "; ".join(scripts)
    })

# 4. Save detailed measurements
latency_df = pd.DataFrame(measurements)
latency_df.to_csv(
    OUTPUT_DIR / "operational_latency_measurements.csv",
    index=False
)

# 5. Calculate latency statistics (sample standard deviation)
summary = latency_df.groupby(
    ["component", "measurement_scope"]
)["duration_ms"].agg(
    runs="count",
    mean_ms="mean",
    median_ms="median",
    minimum_ms="min",
    maximum_ms="max",
    std_ms="std"
).reset_index().round(3)

summary.to_csv(
    OUTPUT_DIR / "operational_latency_summary.csv",
    index=False
)

print("\nOPERATIONAL LATENCY EVALUATION")
print("=" * 90)
print(summary.to_string(index=False))

print("\nEvaluation limitations:")
print("AWS API latency uses five genuine captures of November billing data.")
print("Scheduled Lambda duration uses four historical CloudWatch REPORT records.")
print("Lambda duration is not API-only latency or full end-to-end latency.")
print("Azure API latency was not recorded.")
print("Local latency includes Python startup and file I/O.")
print("Local execution is not live multi-cloud API latency.")
print("The scheduled latency logs do not establish normalisation completeness.")

print("\nAll latency results saved successfully.")
print("Operational latency evaluation completed.")
