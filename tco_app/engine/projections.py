"""
engine/projections.py — chart-backing projections, as pure functions.

The chart builders in app.py recomputed several customer-facing series inline
rather than rendering engine output: the month-by-month cumulative-spend
amortization + payback crossover (CapEx and Consumption), the savings value-driver
decomposition, and per-model blended token pricing. Those numbers flow into the
on-screen charts and — via the exported chart PNGs — into every report.

This module holds that math as pure functions so it is tested and reusable. The
chart builders now call these and only render. Arithmetic mirrors the original
inline code exactly (characterization-tested).

Pure functions. No Streamlit, no Plotly, no I/O.
"""

from typing import List, Optional

from .models import (
    CumulativeSpendSeries,
    ConsumptionCumulativeSeries,
    ValueDriverBreakdown,
    WaterfallSegment,
    CostWaterfall,
)


def cumulative_spend_series(
    platform_3yr_total: float,
    platform_hardware_cost: float,
    cloud_3yr_total: float,
    diy_hardware_est: float,
    diy_engineering: float,
    diy_3yr_total: float,
    subscription_years: int = 3,
    cloud_price_growth_pct: float = 0.0,
) -> CumulativeSpendSeries:
    """
    Month-by-month cumulative spend for Platform vs Cloud vs DIY, plus payback crossover.

    - Platform: hardware capex at month 0, remaining subscription cost amortized monthly.
    - Cloud: no upfront capital; linear when flat, piecewise-annual under escalation.
    - DIY: hardware + engineering upfront, remaining costs amortized monthly.

    crossover_month is the first month (>0) where Platform cumulative <= Cloud cumulative,
    or None if Platform never catches up within the term.
    """
    total_months = subscription_years * 12
    months = list(range(total_months + 1))

    # Platform: hardware capex at month 0, remaining subscription costs amortized monthly
    platform_ongoing_monthly = (platform_3yr_total - platform_hardware_cost) / total_months
    platform_cumulative = [platform_hardware_cost + m * platform_ongoing_monthly for m in months]

    # Cloud: no upfront capital; linear if no escalation, piecewise-annual if growth set
    if cloud_price_growth_pct != 0.0:
        _g = 1.0 + cloud_price_growth_pct
        _yr0_annual = cloud_3yr_total / sum(_g**yr for yr in range(subscription_years))
        _monthly_by_year = [_yr0_annual / 12 * _g**yr for yr in range(subscription_years)]
        cloud_cumulative = [0.0]
        for _m in range(1, total_months + 1):
            cloud_cumulative.append(cloud_cumulative[-1] + _monthly_by_year[(_m - 1) // 12])
    else:
        cloud_monthly = cloud_3yr_total / total_months
        cloud_cumulative = [m * cloud_monthly for m in months]

    # DIY: hardware + engineering upfront, then amortized ongoing costs
    diy_upfront = diy_hardware_est + diy_engineering
    diy_ongoing_monthly = max(0, (diy_3yr_total - diy_upfront) / total_months)
    diy_cumulative = [diy_upfront + m * diy_ongoing_monthly for m in months]

    # Payback crossover: first month where Platform cumulative <= Cloud cumulative
    crossover_month = next(
        (m for m in months[1:] if platform_cumulative[m] <= cloud_cumulative[m]), None
    )

    return CumulativeSpendSeries(
        months=months,
        platform_cumulative=platform_cumulative,
        cloud_cumulative=cloud_cumulative,
        diy_cumulative=diy_cumulative,
        crossover_month=crossover_month,
    )


def consumption_cumulative_series(
    term_months: int,
    monthly_payment: float,
    colo_total: float,
    cloud_total: float,
    cloud_price_growth_pct: float = 0.0,
) -> ConsumptionCumulativeSeries:
    """
    Month-by-month cumulative spend for Consumption (OpEx) vs Cloud, plus crossover.

    Both curves start at zero (no capex spike). Consumption is linear (monthly
    payment + amortized colo); Cloud is linear when flat, piecewise-annual under
    escalation. crossover_month is the first month (>0) where Consumption cumulative
    <= Cloud cumulative, or None.
    """
    months = list(range(term_months + 1))

    colo_monthly = colo_total / term_months if term_months > 0 else 0
    gl_monthly_total = monthly_payment + colo_monthly
    consumption_cumulative = [m * gl_monthly_total for m in months]

    if cloud_price_growth_pct != 0.0:
        _term_years = term_months // 12
        _g = 1.0 + cloud_price_growth_pct
        _yr0_annual = cloud_total / sum(_g**yr for yr in range(_term_years)) if _term_years > 0 else cloud_total
        cloud_cumulative = [0.0]
        for _m in range(1, term_months + 1):
            cloud_cumulative.append(cloud_cumulative[-1] + _yr0_annual / 12 * _g**((_m - 1) // 12))
    else:
        cloud_monthly = cloud_total / term_months if term_months > 0 else 0
        cloud_cumulative = [m * cloud_monthly for m in months]

    crossover_month = next(
        (m for m in months[1:] if consumption_cumulative[m] <= cloud_cumulative[m]), None
    )

    return ConsumptionCumulativeSeries(
        months=months,
        consumption_cumulative=consumption_cumulative,
        cloud_cumulative=cloud_cumulative,
        crossover_month=crossover_month,
    )


def value_driver_breakdown(
    savings_vs_cloud_gross: float,
    cloud_egress_3yr: float,
    savings_vs_cloud_adjusted: float,
) -> ValueDriverBreakdown:
    """
    Decompose gross-to-net savings vs cloud into its drivers.

    compute_savings = gross - egress; mgmt_deduction is the (negative) IT-management
    add-back that takes gross down to the net adjusted figure.
    """
    egress_savings = cloud_egress_3yr
    compute_savings = savings_vs_cloud_gross - egress_savings
    mgmt_deduction = -(savings_vs_cloud_gross - savings_vs_cloud_adjusted)
    net_adjusted = savings_vs_cloud_adjusted
    return ValueDriverBreakdown(
        compute_savings=compute_savings,
        egress_savings=egress_savings,
        mgmt_deduction=mgmt_deduction,
        net_adjusted=net_adjusted,
    )


def blended_price_per_1m(input_price: float, output_price: float, output_token_pct: float) -> float:
    """Blended $/1M tokens for a given input/output price and output-token mix."""
    return input_price * (1 - output_token_pct) + output_price * output_token_pct


def cost_waterfall_buildup(
    platform_3yr_total: float,
    platform_expansion_cost: float,
    colo_3yr: float,
    platform_power_3yr: float,
    platform_residual_value: float,
    term_years: int = 3,
    platform_fte_3yr: float = 0.0,
) -> CostWaterfall:
    """
    Build up the Platform total cost of ownership as a reconciling waterfall.

        subscription (quote) + expansion + colocation + power + ops labor
        - residual = Platform TCO

    The subscription bar is the quoted price net of every other line already
    folded into the headline total (platform_3yr_total = quote + expansion + power
    + ops labor + colo), so no line is double-counted. Support is deliberately
    excluded: it is an illustrative slice already inside the quote, so adding it
    would double-count.

    ``total`` is exactly the sum of the segment amounts, so the bars reconcile to
    the labeled total by construction. It differs from the headline Platform total
    only by the residual credit; the total is labeled 'Platform {term}-yr TCO' to
    make that explicit.
    """
    base_subscription = (
        platform_3yr_total - platform_expansion_cost - colo_3yr - platform_power_3yr - platform_fte_3yr
    )

    raw = [
        ("Platform Subscription (estimated)", base_subscription, "cost"),
        ("Expansion", platform_expansion_cost, "cost"),
        (f"Colocation ({term_years}yr)", colo_3yr, "cost"),
        (f"Power ({term_years}yr)", platform_power_3yr, "cost"),
        (f"GPU Ops Labor ({term_years}yr)", platform_fte_3yr, "cost"),
        ("Residual (credit)", -platform_residual_value, "credit"),
    ]
    # Drop zero-amount lines (avoids empty waterfall connectors); the sum is unchanged.
    segments = [WaterfallSegment(label=l, amount=a, kind=k) for l, a, k in raw if a != 0]
    total = sum(s.amount for s in segments)

    return CostWaterfall(
        segments=segments,
        total_label=f"Platform {term_years}-yr TCO",
        total=total,
    )
