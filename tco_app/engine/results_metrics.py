"""
engine/results_metrics.py — Results-tab display metrics, as pure functions.

The Results tab computed several customer-facing metrics inline in app.py,
duplicated across the CapEx and Consumption branches and untested: the primary
cloud model's blended $/1M, Platform-vs-cloud savings and %, GPU-hour savings %,
time-to-next-token, and the estimated annual power cost. This module holds that
math so it is tested and shared by both branches.

Pure functions. No Streamlit, no I/O.
"""

from typing import Optional, Tuple

from .projections import blended_price_per_1m
from data.constants import BILLING_CONSTANTS


def primary_blended_per_1m(
    model_price: Optional[dict],
    output_token_pct: float,
    fallback: float,
) -> float:
    """Blended $/1M for the primary cloud model, or `fallback` when its price is unknown."""
    if not model_price:
        return fallback
    return blended_price_per_1m(model_price["input"], model_price["output"], output_token_pct)


def savings_and_pct(reference: float, ours: float) -> Tuple[float, float]:
    """Absolute savings (reference - ours) and savings as a percentage of reference.

    The percentage is 0.0 when reference <= 0 (no meaningful baseline to compare against).
    Absolute savings is always reference - ours (may be negative when we cost more).
    """
    savings = reference - ours
    pct = (savings / reference * 100) if reference > 0 else 0.0
    return savings, pct


def time_to_next_token_ms(tokens_per_user_per_sec: float) -> float:
    """Inter-token latency (ms) = 1000 / tokens-per-user-per-sec; 0.0 when throughput is 0."""
    return (1000.0 / tokens_per_user_per_sec) if tokens_per_user_per_sec > 0 else 0.0


def annual_power_cost(system_tdp_kw: float, pue: float, kwh_usd: float) -> float:
    """Estimated annual power cost = GPU TDP (kW) × PUE × hours/year × $/kWh."""
    return system_tdp_kw * pue * BILLING_CONSTANTS["hours_per_year"] * kwh_usd
