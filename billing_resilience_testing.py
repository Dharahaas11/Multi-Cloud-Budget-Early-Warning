
import json
import shutil
import sys
import tempfile
import subprocess
import pandas as pd

from pathlib import Path
from decimal import Decimal
from time import perf_counter

# Reuse the existing budget evaluation function
from budget_early_warning import evaluate_budget

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "results" / "tables"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

start_time = perf_counter()

ZERO = Decimal("0")
MONTH = "2026-11"

results = []


# =====================================================
# PART 1: CONTROLLED BILLING RESILIENCE TESTS
# =====================================================

def run_test(
    scenario,
    daily_costs,
    expected_decision,
    expected_days,
    expected_projection=None
):

    started = perf_counter()

    result = evaluate_budget(
        provider="AWS",
        currency="USD",
        month=MONTH,
        daily_costs=daily_costs,
        data_origin="CONTROLLED",
        scenario=scenario,
        cost_basis="SYNTHETIC_TEST_COST",
        expected_decision=expected_decision
    )

    result["expected_available_days"] = expected_days

    result["expected_projection"] = expected_projection

    result["functional_test_pass"] = (
        result["decision"] == expected_decision
        and result["available_days"] == expected_days
        and result["projected_monthly_cost"]
        == expected_projection
    )

    result["processing_duration_ms"] = round(
        (perf_counter() - started) * 1000, 3
    )

    results.append(result)

    return result


# Complete controlled dataset
complete_records = {
    f"{MONTH}-{day:02d}": Decimal(
        "30" if day <= 7 else "50"
    )
    for day in range(1, 11)
}


# Test 1: Complete billing records
run_test(
    "Complete billing records",
    complete_records,
    "ALERT",
    10,
    Decimal("1080")
)


# Test 2: Missing baseline record
missing_baseline = complete_records.copy()

del missing_baseline[f"{MONTH}-05"]

run_test(
    "Missing baseline day",
    missing_baseline,
    "NOT_EVALUABLE",
    9
)


# Test 3: Missing projection record
missing_projection = complete_records.copy()

del missing_projection[f"{MONTH}-09"]

run_test(
    "Missing projection day",
    missing_projection,
    "NOT_EVALUABLE",
    9
)


# Test 4: Late-arriving record recovery
recovered_records = missing_projection.copy()

recovered_records.update({
    f"{MONTH}-09": Decimal("50")
})

run_test(
    "Late record recovery",
    recovered_records,
    "ALERT",
    10,
    Decimal("1080")
)


# Test 5: Repeated record replay
# The test harness uses the date as a unique key
# within a single provider and currency.

duplicate_replay = recovered_records.copy()

duplicate_replay.update({
    f"{MONTH}-09": Decimal("50")
})

run_test(
    "Duplicate replay without double counting",
    duplicate_replay,
    "ALERT",
    10,
    Decimal("1080")
)


# Test 6: Complete within-budget records
within_budget = {
    f"{MONTH}-{day:02d}": Decimal("30")
    for day in range(1, 11)
}

run_test(
    "Before billing revision",
    within_budget,
    "NO_ALERT",
    10,
    Decimal("900")
)


# Test 7: Revised record replaces previous value
revised_records = within_budget.copy()

revised_records.update({
    f"{MONTH}-10": Decimal("70")
})

run_test(
    "After billing revision",
    revised_records,
    "ALERT",
    10,
    Decimal("1020")
)


# Test 8: Reported zero is not a missing record
zero_records = within_budget.copy()

zero_records[f"{MONTH}-10"] = ZERO

run_test(
    "Explicit zero-cost record",
    zero_records,
    "NO_ALERT",
    10,
    Decimal("810")
)


resilience_df = pd.DataFrame(results)

resilience_df.to_csv(
    OUTPUT_DIR / "controlled_resilience_tests.csv",
    index=False
)

print("\nCONTROLLED BILLING RESILIENCE TESTS")
print("=" * 75)

print(
    resilience_df[
        [
            "scenario",
            "available_days",
            "decision",
            "expected_decision",
            "functional_test_pass"
        ]
    ].to_string(index=False)
)

passed = int(
    resilience_df["functional_test_pass"].sum()
)

total = len(resilience_df)

print("\nTotal controlled tests:", total)
print("Passed:", passed)
print("Failed:", total - passed)
print("Functional correctness (%):", passed / total * 100)


# =====================================================
# PART 2: ACTUAL NORMALISATION DUPLICATE REJECTION
# =====================================================

# Use an isolated temporary directory to avoid
# modifying the genuine project data.

with tempfile.TemporaryDirectory() as temp:

    test_dir = Path(temp)

    test_output = test_dir / "results" / "tables"

    test_output.mkdir(parents=True)

    shutil.copy2(
        BASE_DIR / "focus_normalisation.py",
        test_dir / "focus_normalisation.py"
    )

    shutil.copy2(
        BASE_DIR / "AWS_November_2026_API_Response.json",
        test_dir / "AWS_November_2026_API_Response.json"
    )

    shutil.copytree(
        BASE_DIR / "azure_cost_evidence_2026-11-24",
        test_dir / "azure_cost_evidence_2026-11-24"
    )

    integrated = pd.read_csv(
        OUTPUT_DIR / "multicloud_billing_integrated.csv",
        dtype=str,
        keep_default_na=False
    )

    duplicate_input = pd.concat(
        [integrated, integrated.iloc[[0]]],
        ignore_index=True
    )

    duplicate_input.to_csv(
        test_output / "multicloud_billing_integrated.csv",
        index=False
    )

    execution = subprocess.run(
        [
            sys.executable,
            str(test_dir / "focus_normalisation.py")
        ],
        capture_output=True,
        text=True
    )

    duplicate_pass = (
        execution.returncode != 0
        and "Duplicate normalised records detected"
        in execution.stderr
    )

    duplicate_result = {
        "scenario": "Injected duplicate normalised record",
        "data_origin": "CONTROLLED",
        "original_records": len(integrated),
        "injected_records": len(duplicate_input),
        "expected_result": "DUPLICATE_REJECTED",
        "actual_result": (
            "DUPLICATE_REJECTED"
            if duplicate_pass else "UNEXPECTED_RESULT"
        ),
        "functional_test_pass": duplicate_pass
    }

    if not duplicate_pass:
        print(execution.stderr)

pd.DataFrame([duplicate_result]).to_csv(
    OUTPUT_DIR / "normalisation_duplicate_test.csv",
    index=False
)

print("\nNORMALISATION DUPLICATE REJECTION")
print("=" * 75)

print("Original records:", duplicate_result["original_records"])
print("Injected records:", duplicate_result["injected_records"])
print("Duplicate rejection passed:", duplicate_pass)


# =====================================================
# PART 3: GENUINE AWS BILLING REVISION ANALYSIS
# =====================================================

def load_response(filename):

    with open(
        BASE_DIR / filename,
        encoding="utf-8-sig"
    ) as file:

        return json.load(
            file,
            parse_float=Decimal
        )


original = load_response(
    "AWS_November_2026_API_Response.json"
)

latest = load_response(
    "AWS_November_2026_Verification_Response.json"
)


def index_records(response):

    records = {}

    for row in response["daily_costs"]:

        day = row["date"]

        if day in records:
            raise ValueError(
                f"Duplicate source date: {day}"
            )

        records[day] = row

    return records


old_records = index_records(original)
new_records = index_records(latest)

revision_results = []

all_dates = sorted(
    set(old_records) | set(new_records)
)

for day in all_dates:

    old = old_records.get(day, {})
    new = new_records.get(day, {})

    old_usage = old.get("usage_cost_usd")
    new_usage = new.get("usage_cost_usd")

    old_credit = old.get("credit_usd")
    new_credit = new.get("credit_usd")

    old_net = old.get("net_cost_usd")
    new_net = new.get("net_cost_usd")

    usage_change = (
        new_usage - old_usage
        if old_usage is not None
        and new_usage is not None
        else None
    )

    if not old:
        revision_status = "NEW_DATE"

    elif not new:
        revision_status = "DATE_NOT_RETURNED"

    elif (
        old_usage != new_usage
        or old_credit != new_credit
        or old_net != new_net
        or old.get("tax_usd") != new.get("tax_usd")
        or old.get("other_cost_usd") != new.get("other_cost_usd")
    ):
        revision_status = "COST_REVISED"

    elif old.get("estimated") != new.get("estimated"):
        revision_status = "ESTIMATE_STATUS_CHANGED"

    else:
        revision_status = "UNCHANGED"

    revision_results.append({
        "provider": "AWS",
        "currency": "USD",
        "data_origin": "GENUINE",
        "usage_date": day,
        "original_capture": original["timestamp"],
        "latest_capture": latest["timestamp"],
        "original_usage_cost": old_usage,
        "latest_usage_cost": new_usage,
        "usage_cost_change": usage_change,
        "original_credit": old_credit,
        "latest_credit": new_credit,
        "original_net_cost": old_net,
        "latest_net_cost": new_net,
        "original_estimated": old.get("estimated"),
        "latest_estimated": new.get("estimated"),
        "revision_status": revision_status
    })


revision_df = pd.DataFrame(revision_results)

revision_df.to_csv(
    OUTPUT_DIR / "genuine_aws_billing_revisions.csv",
    index=False
)

old_total = Decimal(
    str(original["total_usage_cost_usd"])
)

new_total = Decimal(
    str(latest["total_usage_cost_usd"])
)

total_change = new_total - old_total

percentage_change = (
    total_change / old_total * 100
    if old_total != ZERO else None
)

summary = {
    "provider": "AWS",
    "currency": "USD",
    "data_origin": "GENUINE",
    "original_capture": original["timestamp"],
    "latest_capture": latest["timestamp"],
    "original_records": len(old_records),
    "latest_records": len(new_records),
    "original_estimated_records": sum(
        row.get("estimated") is True
        for row in old_records.values()
    ),
    "latest_estimated_records": sum(
        row.get("estimated") is True
        for row in new_records.values()
    ),
    "cost_revised_dates": int(
        (revision_df["revision_status"]
         == "COST_REVISED").sum()
    ),
    "new_dates": len(
        set(new_records) - set(old_records)
    ),
    "dates_not_returned": len(
        set(old_records) - set(new_records)
    ),
    "original_usage_cost_usd": old_total,
    "latest_usage_cost_usd": new_total,
    "usage_cost_change_usd": total_change,
    "usage_cost_change_pct": percentage_change,
    "original_net_cost_usd": original["total_net_cost_usd"],
    "latest_net_cost_usd": latest["total_net_cost_usd"]
}

pd.DataFrame([summary]).to_csv(
    OUTPUT_DIR / "genuine_aws_revision_summary.csv",
    index=False
)

print("\nGENUINE AWS BILLING REVISION ANALYSIS")
print("=" * 75)

for key, value in summary.items():
    print(f"{key}: {value}")

print("\nREVISED BILLING RECORDS")

print(
    revision_df.loc[
        revision_df["revision_status"] == "COST_REVISED",
        [
            "usage_date",
            "original_usage_cost",
            "latest_usage_cost",
            "usage_cost_change"
        ]
    ].to_string(index=False)
)


# =====================================================
# PART 4: FINAL RESILIENCE TEST SUMMARY
# =====================================================

combined_total = total + 1
combined_passed = passed + int(duplicate_pass)

duration_ms = round(
    (perf_counter() - start_time) * 1000,
    3
)

test_summary = {
    "data_origin": "CONTROLLED",
    "total_tests": combined_total,
    "passed_tests": combined_passed,
    "failed_tests": combined_total - combined_passed,
    "functional_correctness_pct": (
        combined_passed / combined_total * 100
    ),
    "evaluation_duration_ms": duration_ms
}

pd.DataFrame([test_summary]).to_csv(
    OUTPUT_DIR / "resilience_test_summary.csv",
    index=False
)

print("\nFINAL RESILIENCE TEST SUMMARY")
print("=" * 75)

for key, value in test_summary.items():
    print(f"{key}: {value}")

print("\nAll evaluation results saved successfully.")

if combined_passed != combined_total:
    raise SystemExit("One or more resilience tests failed.")

print("Billing resilience testing completed.")
