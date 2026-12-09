import calendar
import pandas as pd
from pathlib import Path
from decimal import Decimal
from time import perf_counter

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "results" / "tables"

INPUT_FILE = OUTPUT_DIR / "focus_normalised_billing.csv"

start_time = perf_counter()

# Load normalised billing records
df = pd.read_csv(
    INPUT_FILE,
    dtype=str,
    keep_default_na=False
)

# Budget and early-warning calculation
def evaluate_budget(
    provider,
    currency,
    month,
    daily_costs,
    data_origin,
    scenario,
    cost_basis,
    expected_decision=None
):

    year, month_number = map(int, month.split("-"))

    days_in_month = calendar.monthrange(
        year, month_number
    )[1]

    required_dates = [
        f"{month}-{day:02d}"
        for day in range(1, 11)
    ]

    missing_dates = [
        date for date in required_dates
        if date not in daily_costs
    ]

    result = {
        "provider": provider,
        "currency": currency,
        "month": month,
        "scenario": scenario,
        "data_origin": data_origin,
        "cost_basis": cost_basis,
        "evaluation_day": 10,
        "days_in_month": days_in_month,
        "available_days": 10 - len(missing_dates),
        "missing_days": len(missing_dates),
        "missing_dates": ";".join(missing_dates),
        "first_7_days_cost": None,
        "first_10_days_cost": None,
        "monthly_budget": None,
        "projected_monthly_cost": None,
        "projected_overrun_pct": None,
        "decision": None,
        "reason": None,
        "expected_decision": expected_decision,
        "functional_test_pass": None
    }

    # Missing billing records must not be treated as zero
    if missing_dates:

        result["decision"] = "NOT_EVALUABLE"
        result["reason"] = "INSUFFICIENT_DATE_COVERAGE"

    else:

        spending_7 = sum(
            (daily_costs[date] for date in required_dates[:7]),
            Decimal("0")
        )

        spending_10 = sum(
            (daily_costs[date] for date in required_dates),
            Decimal("0")
        )

        budget = (
            spending_7 / Decimal("7")
            * days_in_month
            * Decimal("1.10")
        )

        projection = (
            spending_10 / Decimal("10")
            * days_in_month
        )

        result["first_7_days_cost"] = spending_7
        result["first_10_days_cost"] = spending_10
        result["monthly_budget"] = budget
        result["projected_monthly_cost"] = projection

        # A zero or negative baseline cannot provide
        # a meaningful positive budget
        if budget <= 0:

            result["decision"] = "NOT_EVALUABLE"
            result["reason"] = "NON_POSITIVE_BASELINE_BUDGET"

        else:

            overrun_pct = (
                (projection - budget)
                / budget
                * Decimal("100")
            )

            result["projected_overrun_pct"] = round(
                overrun_pct, 4
            )

            if projection > budget:

                result["decision"] = "ALERT"
                result["reason"] = "PROJECTED_BUDGET_EXCEEDED"

            else:

                result["decision"] = "NO_ALERT"
                result["reason"] = "WITHIN_PROJECTED_BUDGET"

    # Functional correctness for controlled tests only
    if expected_decision is not None:

        result["functional_test_pass"] = (
            result["decision"] == expected_decision
        )

    return result


# Evaluate genuine captured billing records
genuine_results = []

group_columns = [
    "ProviderName",
    "BillingCurrency",
    "x_AnalysisMonth",
    "x_AnalysisCostBasis"
]

for keys, group in df.groupby(group_columns):

    provider, currency, month, cost_basis = keys

    daily_costs = {
        row["ChargePeriodStart"]:
            Decimal(row["x_AnalysisCost"])
        for _, row in group.iterrows()
    }

    result = evaluate_budget(
        provider=provider,
        currency=currency,
        month=month,
        daily_costs=daily_costs,
        data_origin="GENUINE",
        scenario="RETROSPECTIVE_API_REPLAY",
        cost_basis=cost_basis
    )

    genuine_results.append(result)


# Controlled scenarios for alert verification
controlled_results = []

test_cases = [
    ("Budget overrun", 50, "ALERT"),
    ("Within budget", 30, "NO_ALERT"),
    ("Exact budget boundary", 40, "NO_ALERT")
]

for scenario, later_cost, expected in test_cases:

    # First seven days have a daily cost of 30
    # Days eight to ten vary by test scenario
    daily_costs = {
        f"2026-11-{day:02d}": Decimal(
            str(30 if day <= 7 else later_cost)
        )
        for day in range(1, 11)
    }

    result = evaluate_budget(
        provider="AWS",
        currency="USD",
        month="2026-11",
        daily_costs=daily_costs,
        data_origin="CONTROLLED",
        scenario=scenario,
        cost_basis="SYNTHETIC_TEST_COST",
        expected_decision=expected
    )

    controlled_results.append(result)


# Keep genuine and controlled results separate
genuine_df = pd.DataFrame(genuine_results)
controlled_df = pd.DataFrame(controlled_results)

genuine_df.to_csv(
    OUTPUT_DIR / "genuine_budget_evaluation.csv",
    index=False
)

controlled_df.to_csv(
    OUTPUT_DIR / "controlled_alert_evaluation.csv",
    index=False
)

# Display genuine billing evaluation
display_columns = [
    "provider",
    "currency",
    "available_days",
    "monthly_budget",
    "projected_monthly_cost",
    "decision",
    "reason"
]

print("\nGENUINE BILLING EVALUATION")
print("=" * 65)

print(
    genuine_df[display_columns].to_string(index=False)
)

# Display controlled alert evaluation
print("\nCONTROLLED ALERT EVALUATION")
print("=" * 65)

test_columns = [
    "scenario",
    "monthly_budget",
    "projected_monthly_cost",
    "decision",
    "expected_decision",
    "functional_test_pass"
]

print(
    controlled_df[test_columns].to_string(index=False)
)

passed = int(
    controlled_df["functional_test_pass"].sum()
)

total_tests = len(controlled_df)

correctness = passed / total_tests * 100

duration_ms = (perf_counter() - start_time) * 1000

print("\nFUNCTIONAL CORRECTNESS")
print("Controlled tests:", total_tests)
print("Passed:", passed)
print("Failed:", total_tests - passed)
print("Correctness (%):", correctness)

print("\nProcessing duration (ms):", round(duration_ms, 3))

print("\nResults saved successfully.")
print("Budget early-warning evaluation completed.")