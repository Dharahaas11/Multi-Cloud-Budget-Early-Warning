
import json
import os
import calendar
import boto3
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal
from time import perf_counter
from botocore.exceptions import ClientError

ZERO = Decimal('0')
TOLERANCE = Decimal('0.00000001')


def log_result(result):
    print(json.dumps(result))
    return result


# Original research budget and projection methodology
def evaluate_budget(spending_7, spending_10, days_in_month):

    budget = (
        spending_7 / Decimal('7')
        * days_in_month
        * Decimal('1.10')
    )

    projected = (
        spending_10 / Decimal('10')
        * days_in_month
    )

    result = {
        'evaluation_day': 10,
        'days_in_month': days_in_month,
        'first_7_days_cost': float(spending_7),
        'first_10_days_cost': float(spending_10),
        'monthly_budget': float(budget),
        'projected_monthly_cost': float(projected),
        'projected_overrun_pct': None
    }

    if budget <= ZERO:
        result['alert_status'] = 'NOT_EVALUABLE'
        result['reason'] = 'NON_POSITIVE_BASELINE_BUDGET'
        return result

    overrun_pct = (
        (projected - budget)
        / budget
        * Decimal('100')
    )

    # Exact comparison avoids rounding at the budget boundary
    exceeded = spending_10 * 7 > spending_7 * 11

    result['alert_status'] = (
        'ALERT' if exceeded else 'NO_ALERT'
    )

    result['projected_overrun_pct'] = float(
        round(overrun_pct, 4)
    )

    result['reason'] = (
        'PROJECTED_BUDGET_EXCEEDED'
        if exceeded else
        'WITHIN_PROJECTED_BUDGET'
    )

    return result


# SNS notification functionality
def process_notification(result, enabled=False):

    result['notification_status'] = 'NOT_REQUESTED'
    result['notification_message_id'] = None

    if result.get('alert_status') != 'ALERT':
        result['notification_status'] = 'SKIPPED_NO_ALERT'
        return log_result(result)

    if not enabled:
        return log_result(result)

    controlled = result.get('data_source') == 'CONTROLLED_TEST'

    subject = (
        'CONTROLLED TEST - Cloud Budget Overrun Warning'
        if controlled else
        'Cloud Budget Overrun Early Warning'
    )

    budget = result['monthly_budget']
    projection = result['projected_monthly_cost']
    currency = result.get('currency', 'USD')

    disclaimer = (
        'This is a controlled research test. '
        'It does not represent actual cloud expenditure.'
        if controlled else
        'This warning uses reported AWS usage charges before '
        'credits. Billing records may be estimated and revised.'
    )

    message = (
        'MULTI-CLOUD BUDGET OVERRUN EARLY-WARNING SYSTEM\n\n'
        f'Data Origin: {"CONTROLLED TEST" if controlled else "GENUINE AWS API"}\n'
        f'Cloud Provider: {result.get("provider", "AWS")}\n'
        f'Currency: {currency}\n'
        f'Evaluation Day: {result.get("evaluation_day", 10)}\n'
        f'Monthly Budget: {budget:.10g} {currency}\n'
        f'Projected Monthly Expenditure: {projection:.10g} {currency}\n'
        f'Projected Budget Overrun: {projection - budget:.10g} {currency}\n'
        f'Alert Status: {result["alert_status"]}\n\n'
        'Warning: Projected monthly expenditure exceeds '
        'the defined budget.\n\n'
        f'{disclaimer}\n'
    )

    try:
        topic_arn = os.environ['SNS_TOPIC_ARN']

        sns = boto3.client(
            'sns',
            region_name='ap-southeast-2'
        )

        response = sns.publish(
            TopicArn=topic_arn,
            Subject=subject,
            Message=message
        )

        result['notification_status'] = 'PUBLISHED'
        result['notification_message_id'] = response['MessageId']

    except (ClientError, KeyError) as error:

        result['notification_status'] = 'FAILED'

        result['notification_error'] = (
            error.response['Error']['Code']
            if isinstance(error, ClientError)
            else 'MISSING_SNS_CONFIGURATION'
        )

        log_result(result)
        raise

    return log_result(result)


def lambda_handler(event, context):

    mode = event.get('mode', 'controlled_test')

    if 'notify' in event and not isinstance(event['notify'], bool):
        raise ValueError('notify must be a Boolean')

    # MODE 1: Existing controlled projection tests
    if mode == 'controlled_test':

        day = int(event['day'])
        days_in_month = int(event['days_in_month'])

        spending = Decimal(str(event['spending_to_date']))
        budget = Decimal(str(event['monthly_budget']))

        if not 1 <= day <= days_in_month:
            raise ValueError('Invalid day or month length')

        if not spending.is_finite() or not budget.is_finite():
            raise ValueError('Invalid spending or budget')

        if spending < 0 or budget <= 0:
            raise ValueError('Invalid spending or budget')

        projected = spending / day * days_in_month

        status = (
            'ALERT'
            if spending * days_in_month > budget * day
            else 'NO_ALERT'
        )

        result = {
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'data_source': 'CONTROLLED_TEST',
            'provider': event.get('provider', 'AWS'),
            'currency': event.get('currency', 'USD'),
            'evaluation_day': day,
            'days_in_month': days_in_month,
            'spending_to_date': float(spending),
            'monthly_budget': float(budget),
            'projected_monthly_cost': float(projected),
            'alert_status': status,
            'message': (
                'Projected spending exceeds the budget'
                if status == 'ALERT' else
                'Projected spending is within the budget'
            )
        }

        return process_notification(
            result,
            enabled=event.get('notify', False)
        )

    # MODE 2: Controlled test of the original research rule
    if mode == 'controlled_rule':

        month = date.fromisoformat(event['month'] + '-01')

        days_in_month = calendar.monthrange(
            month.year, month.month
        )[1]

        spending_7 = Decimal(str(event['first_7_days_cost']))
        spending_10 = Decimal(str(event['first_10_days_cost']))

        if not spending_7.is_finite() or not spending_10.is_finite():
            raise ValueError('Invalid controlled spending')

        if spending_7 < ZERO or spending_10 < spending_7:
            raise ValueError('Invalid controlled spending')

        result = {
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'data_source': 'CONTROLLED_TEST',
            'provider': event.get('provider', 'AWS'),
            'currency': event.get('currency', 'USD'),
            'month': event['month'],
            'cost_basis': 'SYNTHETIC_TEST_COST'
        }

        result.update(
            evaluate_budget(
                spending_7,
                spending_10,
                days_in_month
            )
        )

        return process_notification(
            result,
            enabled=event.get('notify', False)
        )

    # MODE 3: Actual AWS billing retrieval
    if mode != 'aws_live':
        raise ValueError('Unsupported execution mode')

    today = datetime.now(timezone.utc).date()

    historical_query = (
        'start_date' in event or
        'end_date_exclusive' in event
    )

    if historical_query:

        start = date.fromisoformat(event['start_date'])
        end = date.fromisoformat(event['end_date_exclusive'])

    else:

        start, end = today.replace(day=1), today

        if start == end:

            return log_result({
                'data_source': 'AWS_COST_EXPLORER',
                'status': 'PENDING',
                'alert_status': 'NOT_EVALUABLE',
                'notification_status': 'SKIPPED_NO_ALERT',
                'message': 'No completed days in the current month'
            })

    if not start < end <= today:
        raise ValueError('Invalid historical date range')

    ce = boto3.client('ce', region_name='us-east-1')

    request = {
        'TimePeriod': {
            'Start': start.isoformat(),
            'End': end.isoformat()
        },
        'Granularity': 'DAILY',
        'Metrics': ['UnblendedCost'],
        'GroupBy': [
            {'Type': 'DIMENSION', 'Key': 'RECORD_TYPE'}
        ]
    }

    by_date = {}
    started = perf_counter()

    try:

        while True:

            response = ce.get_cost_and_usage(**request)

            for item in response.get('ResultsByTime', []):

                day = item['TimePeriod']['Start']

                row = by_date.setdefault(day, {
                    'estimated': False,
                    'charges': {}
                })

                row['estimated'] |= item['Estimated']

                for group in item.get('Groups', []):

                    charge_type = group['Keys'][0]

                    metric = group['Metrics']['UnblendedCost']

                    if metric['Unit'] != 'USD':
                        raise ValueError(
                            'Unexpected AWS billing currency'
                        )

                    amount = Decimal(metric['Amount'])

                    if not amount.is_finite():
                        raise ValueError('Invalid billing amount')

                    charges = row['charges']

                    charges[charge_type] = (
                        charges.get(charge_type, ZERO) + amount
                    )

            token = response.get('NextPageToken')

            if not token:
                break

            request['NextPageToken'] = token

    except ClientError as error:

        log_result({
            'data_source': 'AWS_COST_EXPLORER',
            'status': 'ERROR',
            'error_code': error.response['Error']['Code']
        })

        raise

    retrieval_ms = round(
        (perf_counter() - started) * 1000, 2
    )

    daily_costs = []
    daily_usage = {}

    totals = {
        key: ZERO
        for key in ('usage', 'credit', 'tax', 'other', 'net')
    }

    missing_dates = []
    empty_dates = []

    usage_days = 0
    net_days = 0

    expected_days = (end - start).days

    for offset in range(expected_days):

        day = (start + timedelta(days=offset)).isoformat()

        if day not in by_date:
            missing_dates.append(day)
            continue

        row = by_date[day]
        charges = row['charges']

        if not charges:

            empty_dates.append(day)

            daily_costs.append({
                'date': day,
                'estimated': row['estimated'],
                'data_status': 'NO_CHARGE_GROUPS_RETURNED',
                'usage_cost_usd': None,
                'credit_usd': None,
                'tax_usd': None,
                'other_cost_usd': None,
                'net_cost_usd': None,
                'cost_usd': None,
                'charge_types_usd': {}
            })

            continue

        usage = charges.get('Usage', ZERO)
        credit = charges.get('Credit', ZERO)
        tax = charges.get('Tax', ZERO)

        net = sum(charges.values(), ZERO)
        other = net - usage - credit - tax

        daily_usage[day] = usage

        for key, value in zip(
            totals, (usage, credit, tax, other, net)
        ):
            totals[key] += value

        usage_days += int(abs(usage) > TOLERANCE)
        net_days += int(abs(net) > TOLERANCE)

        daily_costs.append({
            'date': day,
            'estimated': row['estimated'],
            'data_status': 'REPORTED',
            'usage_cost_usd': float(usage),
            'credit_usd': float(credit),
            'tax_usd': float(tax),
            'other_cost_usd': float(other),
            'net_cost_usd': float(net),
            'cost_usd': float(net),
            'charge_types_usd': {
                k: float(v) for k, v in charges.items()
            }
        })

    usable_days = len(daily_costs) - len(empty_dates)

    status = (
        'NO_DATA' if not usable_days else
        'PARTIAL' if usable_days < expected_days else
        'OK'
    )

    result = {
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'data_source': 'AWS_COST_EXPLORER',
        'provider': 'AWS',
        'metric': 'UnblendedCost',
        'currency': 'USD',
        'start_date': start.isoformat(),
        'end_date_exclusive': end.isoformat(),
        'status': status,
        'expected_days': expected_days,
        'days_returned': len(daily_costs),
        'usable_days': usable_days,
        'missing_dates': missing_dates,
        'empty_dates': empty_dates,
        'date_coverage_pct': round(
            len(daily_costs) / expected_days * 100, 2
        ),
        'nonzero_usage_days': usage_days,
        'nonzero_days': net_days,
        'total_usage_cost_usd': (
            float(totals['usage']) if usable_days else None
        ),
        'total_credit_usd': (
            float(totals['credit']) if usable_days else None
        ),
        'total_tax_usd': (
            float(totals['tax']) if usable_days else None
        ),
        'total_other_cost_usd': (
            float(totals['other']) if usable_days else None
        ),
        'total_net_cost_usd': (
            float(totals['net']) if usable_days else None
        ),
        'total_cost_usd': (
            float(totals['net']) if usable_days else None
        ),
        'data_status': (
            'NONZERO_USAGE_REPORTED' if usage_days else
            'NO_NONZERO_USAGE_REPORTED' if usable_days else
            'NO_DATA'
        ),
        'retrieval_duration_ms': retrieval_ms,
        'nonzero_tolerance_usd': float(TOLERANCE),
        'daily_costs': daily_costs
    }

    # Evaluate the original day-10 research budget rule
    month = start.strftime('%Y-%m')

    required_dates = [
        f'{month}-{day:02d}'
        for day in range(1, 11)
    ]

    missing_evaluation_dates = [
        day for day in required_dates
        if day not in daily_usage
    ]

    days_in_month = calendar.monthrange(
        start.year, start.month
    )[1]

    result.update({
        'month': month,
        'cost_basis': 'AWS_USAGE_BEFORE_CREDITS',
        'evaluation_day': 10,
        'days_in_month': days_in_month,
        'evaluation_missing_dates': missing_evaluation_dates,
        'evaluation_estimated': any(
            by_date[day]['estimated']
            for day in required_dates
            if day in daily_usage
        ),
        'monthly_budget': None,
        'projected_monthly_cost': None,
        'projected_overrun_pct': None
    })

    if (end - timedelta(days=1)).strftime('%Y-%m') != month:

        result['alert_status'] = 'NOT_EVALUABLE'
        result['reason'] = 'MULTIPLE_MONTHS_IN_QUERY'

    elif missing_evaluation_dates:

        result['alert_status'] = 'NOT_EVALUABLE'
        result['reason'] = 'INSUFFICIENT_DATE_COVERAGE'

    else:

        spending_7 = sum(
            (daily_usage[day] for day in required_dates[:7]),
            ZERO
        )

        spending_10 = sum(
            (daily_usage[day] for day in required_dates),
            ZERO
        )

        result.update(
            evaluate_budget(
                spending_7,
                spending_10,
                days_in_month
            )
        )

    # Automatic alerts for current-month execution only.
    # Historical queries never publish notifications.
    notification_enabled = (
        not historical_query
        and event.get('notify', True)
    )

    return process_notification(
        result,
        enabled=notification_enabled
    )
