# Multi-Cloud Budget Overrun Early-Warning System

## Project Information

- Dissertation: Design and Operational Evaluation of a Multi-Cloud Budget Overrun Early-Warning System
- Student: Dharahaas Saai Suddala
- Student ID: 25168959
- Programme: MSc Cloud Computing
- Institution: National College of Ireland
- Supervisor: Professor Rashid Mijumbi

## Project Overview

This project implements and evaluates a multi-cloud budget overrun early-warning prototype using AWS and Azure billing data, FOCUS-informed normalisation, budget projection, automated notifications and operational monitoring.

The research evaluates processing latency, data completeness, billing record resilience and functional alert correctness. Genuine billing captures establish observed billing behaviour, while controlled tests establish functional correctness under defined scenarios. The prototype combines live AWS retrieval and historical Azure captures with a reproducible local processing pipeline; it is not a continuously automated live multi-cloud service.

A key genuine finding is that AWS revised its November usage expenditure from USD 4.4630958877 on 1 December 2026 to USD 4.5553575593 on 3 December 2026, an increase of approximately 2.07%. The revision affected one record dated 30 November, with no dates added or removed. This demonstrates that reported costs can change after month end and supports repeated verification of provisional budget projections.

## Datasets

The project uses three main data sources:

1. Historical FOCUS 1.0 sample containing 100,000 records and 44 columns.
2. Genuine AWS Cost Explorer billing records for November 2026, captured on 1 and 3 December 2026, with three additional API retrieval measurements captured on 7 December 2026 (UTC).
3. Genuine historical Azure Cost Management API data captured on 24 November 2026, containing one non-zero record for 17 November 2026.

Original billing captures are retained without modification. AWS costs are maintained in USD and Azure costs in INR. Different currencies are not aggregated. AWS analysis uses usage expenditure before credits, while Azure analysis uses reported PreTaxCost. AWS usage expenditure is not equivalent to the net amount payable: credits offset the reported usage costs in the two principal November captures.

Historical CloudWatch REPORT records for 23–26 November 2026 provide a separate source of scheduled Lambda execution-duration measurements.

## Technologies Used

- Python
- Pandas and NumPy
- Matplotlib and Seaborn
- Jupyter Notebook
- AWS Cost Explorer
- Azure Cost Management API
- AWS Lambda
- Amazon EventBridge Scheduler
- Amazon SNS
- Amazon CloudWatch
- Boto3

## Project Structure

| File or directory | Purpose |
| --- | --- |
| `data/` | Historical FOCUS datasets. |
| `azure_cost_evidence_2026-11-24/` | Original Azure API query, response and daily cost CSV. |
| `AWS_November_2026_API_Response.json` | Original November AWS billing capture (1 December). |
| `AWS_November_2026_Verification_Response.json` | November AWS verification capture (3 December). |
| `AWS_November_2026_Daily_Charge_Type.csv` | AWS daily charge-type evidence. |
| `AWS_November_2026_Latency_Test_03.json` | Additional genuine AWS API retrieval measurement. |
| `AWS_November_2026_Latency_Test_04.json` | Additional genuine AWS API retrieval measurement. |
| `AWS_November_2026_Latency_Test_05.json` | Additional genuine AWS API retrieval measurement. |
| `evidence/` | Cloud configuration screenshots, notification evidence and historical CloudWatch latency export. |
| `evidence/AWS_Scheduled_Lambda_Latency_23_26_Nov.csv` | Four historical scheduled Lambda REPORT records. |
| `Cloud_Budget_Analysis.ipynb` | Historical data analysis. |
| `Option_A_Experiment.ipynb` | Budget prediction feasibility analysis. |
| `multicloud_integration.py` | Billing data integration. |
| `focus_normalisation.py` | FOCUS-informed normalisation and completeness checks. |
| `budget_early_warning.py` | Budget projection and alert logic. |
| `billing_resilience_testing.py` | Missing, late and duplicate record testing and genuine billing revision analysis. |
| `operational_evaluation.py` | AWS API, historical scheduled Lambda and repeated local latency evaluation. |
| `operational_visualisations.py` | Final evaluation figures. |
| `lambda_function.py` | AWS Lambda implementation. |
| `requirements.txt` | Python dependencies. |
| `results/tables/` | Generated evaluation tables. |
| `results/figures/` | Generated visualisations. |

## Installation

Python 3.9 or newer is required. From the project directory, install the dependencies:

```powershell
python -m pip install -r requirements.txt
```

## Execution Instructions

Run the following commands from the project directory:

```powershell
python multicloud_integration.py
python focus_normalisation.py
python budget_early_warning.py
python billing_resilience_testing.py
python operational_evaluation.py
python operational_visualisations.py
```

The local pipeline uses saved genuine API responses and does not require active cloud credentials. Keep the original JSON files and the CloudWatch CSV in their existing locations.

The operational evaluation script reads the five AWS API retrieval measurements and four historical scheduled Lambda durations. It also repeats the local integration, normalisation and early-warning pipeline five times and regenerates its processing results. Local timings may vary between executions and computers. The visualisation script should be run after the evaluation script so that its latency figure reflects the latest results.

The historical analysis notebooks can be opened separately using Jupyter Notebook or VS Code. They provide historical analysis and prediction feasibility evidence rather than an independently validated supervised prediction model.

## Budget Calculation Method

The researcher-defined monthly budget is calculated using expenditure from the first seven days with a 10% allowance:

```text
Monthly Budget = (First 7 Days Cost / 7) x Days in Month x 1.10
```

Projected monthly expenditure is calculated on day 10:

```text
Projected Monthly Cost = (First 10 Days Cost / 10) x Days in Month
```

An ALERT is generated when projected expenditure exceeds the calculated budget. A projection equal to or below the budget produces NO_ALERT. Missing required billing dates and non-positive baseline budgets produce NOT_EVALUABLE.

The experimental budget is derived from early-month expenditure, which also contributes to the projection. Consequently, the budget and prediction inputs are related. The experimental budget is not an independent organisational spending target, and this relationship must be considered when interpreting alert correctness.

## Operational Evaluation Results

### Genuine Billing Integration and Completeness

| Measure | Result |
| --- | ---: |
| AWS records returned and normalised | 30/30 |
| Azure records returned and normalised | 1/1 |
| Total integrated and normalised records | 31/31 |
| Normalisation completeness of returned records | 100% |
| AWS November calendar-date coverage | 30/30 days |
| Genuine Azure cost | INR 0.0011808365 |

Completeness measures the proportion of returned source records successfully normalised in the evaluated local dataset. It does not imply complete calendar-date coverage for Azure or establish normalisation completeness for each historical scheduled Lambda execution. Azure demonstrates successful ingestion and local normalisation at the integration level rather than meaningful cost volume or operational scale.

### Genuine AWS Billing Revision

| Measure | Result |
| --- | ---: |
| Original AWS November usage cost (1 December) | USD 4.4630958877 |
| Revised AWS November usage cost (3 December) | USD 4.5553575593 |
| Increase | USD 0.0922616716 |
| Percentage increase | 2.07% |
| Revised billing dates | 1 (30 November 2026) |
| New or omitted dates | 0 |

The two timestamped API captures demonstrate a genuine post-month-end billing revision. This finding supports repeated verification rather than relying on a single early-warning decision. It does not establish the exact arrival time of the revised charge or imply that the same percentage change occurs in every billing period.

### Processing and Retrieval Latency

The following results were obtained from the latest operational evaluation run. All durations are in milliseconds (ms); SD denotes sample standard deviation.

| Component | Runs | Mean | Median | Minimum | Maximum | SD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| AWS API retrieval (live captures) | 5 | 1153.700 | 1094.200 | 1063.250 | 1312.200 | 103.886 |
| Scheduled Lambda execution (historical) | 4 | 3063.532 | 3130.860 | 2824.690 | 3167.720 | 160.965 |
| Multi-cloud integration (local) | 5 | 727.157 | 707.276 | 688.840 | 821.445 | 55.111 |
| FOCUS normalisation (local) | 5 | 701.898 | 687.083 | 671.558 | 750.778 | 31.474 |
| Budget early warning (local) | 5 | 753.319 | 719.116 | 669.359 | 952.138 | 113.486 |
| Complete processing pipeline (local) | 5 | 2182.413 | 2123.445 | 2030.784 | 2524.404 | 195.668 |

AWS API retrieval, historical Lambda duration and local processing are distinct measurement scopes. They must not be added together or interpreted as measured live end-to-end multi-cloud latency. Local measurements include Python process startup and file I/O. Azure API retrieval latency was not recorded.

Detailed measurements and summary statistics are saved in `results/tables/operational_latency_measurements.csv` and `results/tables/operational_latency_summary.csv`.

### Controlled Alert Correctness and Billing Resilience

- Controlled alert decision tests: 3/3 passed (100%).
- Controlled billing resilience checks: 9/9 passed (100%), including duplicate rejection during normalisation.
- Controlled scenarios cover budget overrun, within-budget spending, the exact budget boundary, missing records, late-record recovery, duplicate handling, billing revisions and explicit zero-cost records.

The alert and resilience test groups are reported separately because their scenarios may overlap. The controlled tests establish functional behaviour rather than genuine month-end prediction accuracy.

### Genuine Day-10 Budget Evaluation

The AWS and Azure test resources were provisioned after the first ten days of November. AWS returned zero usage expenditure for the first seven days, resulting in a non-positive experimental budget. Azure returned no billing records for days 1–10. Both genuine day-10 evaluations therefore produced NOT_EVALUABLE. Genuine prediction accuracy cannot be calculated from these captures.

### Cloud Automation and Monitoring

The AWS Lambda function `cloud-budget-early-warning` was configured to retrieve AWS billing data. The EventBridge schedule `cloud-budget-daily-cost-check` was configured for daily execution at 04:30 UTC, with historical execution evidence for 23–26 November 2026. Its original configured execution period has expired.

Automatic SNS email notification delivery and notification suppression were successfully tested using controlled inputs. CloudWatch monitoring includes Lambda invocations, execution duration, errors and SNS message publication. The controlled SNS demonstration verifies the notification mechanism, not a genuine predicted budget overrun.

## Generated Visualisations

The results directory contains eight figures:

1. `01_daily_expenditure.png`
2. `02_provider_expenditure.png`
3. `03_highest_cost_services.png`
4. `04_aws_azure_daily.png`
5. `05_billing_completeness.png`
6. `06_controlled_budget_evaluation.png`
7. `07_aws_billing_revision.png`
8. `08_operational_latency.png`

Figure 08 presents mean duration in seconds, with error bars of plus or minus one sample standard deviation and sample sizes for each measurement scope.

## Research Limitations

- The historical FOCUS sample contains insufficient independent budget periods for reliable supervised model evaluation.
- Genuine day-10 prediction accuracy could not be established because the AWS baseline budget was zero and Azure had no records for the required early-month window.
- The researcher-defined budget and projection share early-month expenditure inputs, limiting the independence of the experimental budget target.
- The 100% controlled correctness results demonstrate functional behaviour rather than real-world predictive accuracy.
- Azure data is integrated through historical API captures. Continuous automated Azure ingestion was not established, and the single Azure billing record demonstrates integration rather than meaningful cost volume or scale.
- Azure API retrieval latency was not recorded. AWS retrieval latency uses five genuine captures, historical scheduled Lambda duration uses four REPORT records, and local processing latency uses five repeated executions. These are small samples and distinct measurement scopes.
- Per-scheduled-run normalisation completeness was not established. The 100% completeness result applies only to the evaluated returned records in the local integration dataset.
- Controlled late-record recovery is evaluated using a local testing harness rather than a persistent live ingestion service.
- The AWS billing comparison demonstrates genuine revisions but does not establish exact charge arrival times or guarantee that reported billing data is final.
- EventBridge scheduling was previously tested, but the original configured execution period has expired.
- The normalisation is FOCUS-informed; full FOCUS compliance is not claimed.

## Security and Reproducibility

Cloud credentials, access keys, tokens and client secrets must not be included in the submitted project. Review configuration files, notebooks, raw exports and screenshots before distribution and redact sensitive identifiers where necessary. Do not include local virtual environments, caches or previous ZIP archives in the final project archive.

Genuine billing captures and controlled test results are maintained separately. Missing records are not interpreted as zero expenditure. Original currencies and cost metrics are preserved. The saved evaluation tables and figures support research verification and reproducibility. Repeated local executions can regenerate outputs, with timing differences expected across runs.
